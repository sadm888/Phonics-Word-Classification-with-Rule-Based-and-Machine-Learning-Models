"""Create a human-editable worksheet from two independent pilot reviews."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import re
from typing import Any

from .rule_based import CATEGORY_IDS
from .review_validation import validate_review_file
from .splitting import _load_jsonl, _record_id


COMPLETE_STATES = {"reviewed", "human_reviewed", "adjudicated", "gold"}


def _index(path: str | Path) -> tuple[list[str], dict[str, dict[str, Any]]]:
    order: list[str] = []
    indexed: dict[str, dict[str, Any]] = {}
    for record in _load_jsonl(path):
        record_id = _record_id(record)
        if record_id in indexed:
            raise ValueError(f"{path}: duplicate word ID {record_id!r}.")
        order.append(record_id)
        indexed[record_id] = record
    return order, indexed


def _review_state(record: dict[str, Any]) -> str:
    declared_statuses = {
        str(record.get(field)).strip().casefold()
        for field in ("review_status", "word_review_status", "verification_status")
        if record.get(field) is not None and str(record.get(field)).strip()
    }
    if len(declared_statuses) > 1:
        return "conflicting_word_status"
    status = str(
        record.get("review_status")
        or record.get("word_review_status")
        or record.get("verification_status")
        or "missing"
    ).casefold()
    if status not in COMPLETE_STATES:
        return status
    annotations = record.get("annotations")
    if not isinstance(annotations, list):
        return "annotations_missing"
    for annotation in annotations:
        if not isinstance(annotation, dict):
            return "annotation_malformed"
        if str(annotation.get("verification_status", "")).casefold() not in COMPLETE_STATES:
            return "annotation_unreviewed"
    return status


def _signature(annotation: dict[str, Any]) -> tuple[Any, ...]:
    segments = annotation.get("segments")
    if not isinstance(segments, list):
        normalized_segments: tuple[Any, ...] = ("invalid_segments", repr(segments))
    else:
        normalized_segments = tuple(
            (segment.get("start"), segment.get("end"), segment.get("text"))
            if isinstance(segment, dict) else ("invalid_segment", repr(segment))
            for segment in segments
        )
    return (
        annotation.get("category"),
        normalized_segments,
        str(annotation.get("pronunciation_variant_id") or ""),
    )


def _annotations_for_category(record: dict[str, Any], category: str) -> list[dict[str, Any]]:
    annotations = record.get("annotations")
    if not isinstance(annotations, list):
        return []
    return [
        annotation for annotation in annotations
        if isinstance(annotation, dict) and annotation.get("category") == category
    ]


def _pronunciation_signature(record: dict[str, Any]) -> tuple[str, ...]:
    pronunciations = record.get("pronunciations", [])
    if not isinstance(pronunciations, list):
        raise ValueError(f"{_record_id(record)}: pronunciations must be a list.")
    if any(not isinstance(item, dict) for item in pronunciations):
        raise ValueError(f"{_record_id(record)}: pronunciation records must be objects.")
    return tuple(sorted(
        json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for item in pronunciations
    ))


def _pronunciation_list_signature(pronunciations: Any, record_id: str) -> tuple[str, ...]:
    if not isinstance(pronunciations, list):
        raise ValueError(f"{record_id}: pronunciations must be a list.")
    if any(not isinstance(item, dict) for item in pronunciations):
        raise ValueError(f"{record_id}: pronunciation records must be objects.")
    return tuple(sorted(
        json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for item in pronunciations
    ))


def create_adjudication_worksheet(
    reviewer_a_path: str | Path,
    reviewer_b_path: str | Path,
    *,
    guide_path: str | Path = "annotation_guide.md",
) -> list[dict[str, Any]]:
    """Preserve both passes and expose exact category/span differences for adjudication."""
    validate_review_file(reviewer_a_path, guide_path=guide_path)
    validate_review_file(reviewer_b_path, guide_path=guide_path)
    order_a, a_records = _index(reviewer_a_path)
    _, b_records = _index(reviewer_b_path)
    if set(a_records) != set(b_records):
        missing_a = sorted(set(b_records) - set(a_records))
        missing_b = sorted(set(a_records) - set(b_records))
        raise ValueError(f"Reviewer files must have identical word IDs (missing from A={missing_a}, missing from B={missing_b}).")

    worksheet: list[dict[str, Any]] = []
    for record_id in order_a:
        a, b = a_records[record_id], b_records[record_id]
        if a.get("word") != b.get("word"):
            raise ValueError(f"Word spelling differs for shared ID {record_id!r}.")
        status_a, status_b = _review_state(a), _review_state(b)
        pronunciations_a = a.get("pronunciations", [])
        pronunciations_b = b.get("pronunciations", [])
        pronunciations_match = _pronunciation_signature(a) == _pronunciation_signature(b)
        category_comparisons: list[dict[str, Any]] = []
        for category in CATEGORY_IDS:
            a_annotations = _annotations_for_category(a, category)
            b_annotations = _annotations_for_category(b, category)
            a_signatures = sorted((_signature(item) for item in a_annotations), key=repr)
            b_signatures = sorted((_signature(item) for item in b_annotations), key=repr)
            if a_signatures != b_signatures:
                category_comparisons.append({
                    "category": category,
                    "reviewer_a_present": bool(a_annotations),
                    "reviewer_b_present": bool(b_annotations),
                    "exact_annotations_match": False,
                    "reviewer_a_annotations": a_annotations,
                    "reviewer_b_annotations": b_annotations,
                })

        both_complete = status_a in COMPLETE_STATES and status_b in COMPLETE_STATES
        if not both_complete:
            adjudication_status = "blocked_review_incomplete"
        elif category_comparisons or not pronunciations_match:
            adjudication_status = "resolve_disagreements"
        else:
            adjudication_status = "confirm_agreement"

        annotations_match = not category_comparisons

        worksheet.append({
            "word_id": record_id,
            "word": a.get("word"),
            "reviewer_a_status": status_a,
            "reviewer_b_status": status_b,
            "adjudication_status": adjudication_status,
            "reviewer_a_annotations": a.get("annotations"),
            "reviewer_b_annotations": b.get("annotations"),
            "reviewer_a_pronunciations": pronunciations_a,
            "reviewer_b_pronunciations": pronunciations_b,
            "pronunciations_match": pronunciations_match,
            "pronunciation_disagreement": None if pronunciations_match else {
                "reviewer_a": pronunciations_a,
                "reviewer_b": pronunciations_b,
            },
            # A matching pair is a concrete proposal the adjudicator can confirm.
            # Disagreements remain empty so they cannot be silently exported.
            "adjudicated_pronunciations": deepcopy(pronunciations_a) if pronunciations_match else None,
            "category_differences": category_comparisons,
            "adjudicated_annotations": (
                deepcopy(a.get("annotations"))
                if annotations_match and status_a in COMPLETE_STATES and status_b in COMPLETE_STATES
                else None
            ),
            "adjudication_notes": [],
        })
    return worksheet


def worksheet_summary(worksheet: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"word_count": len(worksheet), "confirm_agreement": 0, "resolve_disagreements": 0, "blocked_review_incomplete": 0}
    for record in worksheet:
        status = record.get("adjudication_status")
        if status in counts:
            counts[status] += 1
    return counts


def export_adjudicated_records(
    candidate_path: str | Path,
    worksheet_path: str | Path,
    *,
    adjudicator: str,
    adjudication_date: str | None = None,
    annotation_guide_version: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Export a reviewed worksheet to canonical adjudicated JSONL records.

    Worksheet rows must be explicitly marked ``confirm_agreement``, ``resolved``,
    or ``needs_review``. The latter remain excluded by the default splitter.
    """
    adjudicator = adjudicator.strip()
    if not adjudicator:
        raise ValueError("An adjudicator name or project ID is required.")
    adjudication_date = adjudication_date or date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", adjudication_date):
        raise ValueError("adjudication_date must use ISO format YYYY-MM-DD.")
    try:
        date.fromisoformat(adjudication_date)
    except ValueError as exc:
        raise ValueError("adjudication_date must use ISO format YYYY-MM-DD.") from exc

    candidate_order, candidates = _index(candidate_path)
    worksheet_order, worksheet_records = _index(worksheet_path)
    if set(candidates) != set(worksheet_records):
        raise ValueError("Candidate pool and adjudication worksheet must have identical word IDs.")
    if candidate_order != worksheet_order:
        raise ValueError("Candidate pool and adjudication worksheet must preserve identical word order.")

    output: list[dict[str, Any]] = []
    counts = {"word_count": len(candidate_order), "adjudicated_words": 0, "needs_review_words": 0}
    for record_id in candidate_order:
        candidate = candidates[record_id]
        worksheet = worksheet_records[record_id]
        if candidate.get("word") != worksheet.get("word"):
            raise ValueError(f"Word spelling differs for shared ID {record_id!r}.")
        status = worksheet.get("adjudication_status")
        if status not in {"resolved", "needs_review", "confirm_agreement"}:
            raise ValueError(
                f"{record_id}: set adjudication_status to 'confirm_agreement', 'resolved', or 'needs_review' before export."
            )
        if status in {"resolved", "confirm_agreement"}:
            reviewer_statuses = {
                str(worksheet.get("reviewer_a_status", "")).casefold(),
                str(worksheet.get("reviewer_b_status", "")).casefold(),
            }
            if reviewer_statuses != {"reviewed"}:
                raise ValueError(
                    f"{record_id}: confirmed/resolved export requires both reviewer passes to be reviewed; "
                    f"found {sorted(reviewer_statuses)}. Use needs_review until both reviews are complete."
                )
        if status == "confirm_agreement":
            if worksheet.get("category_differences"):
                raise ValueError(f"{record_id}: cannot confirm agreement while category differences remain.")
            reviewer_a_annotations = worksheet.get("reviewer_a_annotations")
            reviewer_b_annotations = worksheet.get("reviewer_b_annotations")
            reviewer_a_signatures = sorted(
                (_signature(item) for item in reviewer_a_annotations if isinstance(item, dict)), key=repr
            ) if isinstance(reviewer_a_annotations, list) else None
            reviewer_b_signatures = sorted(
                (_signature(item) for item in reviewer_b_annotations if isinstance(item, dict)), key=repr
            ) if isinstance(reviewer_b_annotations, list) else None
            if reviewer_a_signatures is None or reviewer_a_signatures != reviewer_b_signatures:
                raise ValueError(f"{record_id}: reviewer annotations do not support confirmed agreement.")
            final_annotations = worksheet.get("adjudicated_annotations")
            final_signatures = sorted(
                (_signature(item) for item in final_annotations if isinstance(item, dict)), key=repr
            ) if isinstance(final_annotations, list) else None
            if final_signatures is None or final_signatures != reviewer_a_signatures:
                raise ValueError(f"{record_id}: confirmed annotations must exactly match both reviewer passes.")
            reviewer_a_pronunciations = _pronunciation_list_signature(
                worksheet.get("reviewer_a_pronunciations"), record_id
            )
            reviewer_b_pronunciations = _pronunciation_list_signature(
                worksheet.get("reviewer_b_pronunciations"), record_id
            )
            final_pronunciations = _pronunciation_list_signature(
                worksheet.get("adjudicated_pronunciations"), record_id
            )
            if not worksheet.get("pronunciations_match") or reviewer_a_pronunciations != reviewer_b_pronunciations:
                raise ValueError(f"{record_id}: pronunciation disagreement requires explicit resolution.")
            if final_pronunciations != reviewer_a_pronunciations:
                raise ValueError(f"{record_id}: confirmed pronunciations must exactly match both reviewer passes.")
        notes = worksheet.get("adjudication_notes", [])
        if not isinstance(notes, list) or any(not isinstance(note, str) or not note.strip() for note in notes):
            raise ValueError(f"{record_id}: adjudication_notes must be a list of non-empty strings.")
        if status == "needs_review" and not notes:
            raise ValueError(f"{record_id}: needs_review requires an explanatory adjudication note.")

        annotations = worksheet.get("adjudicated_annotations")
        if status in {"resolved", "confirm_agreement"} and not isinstance(annotations, list):
            raise ValueError(f"{record_id}: resolved records need adjudicated_annotations as a list (use [] for a reviewed negative).")
        if status == "needs_review" and annotations is not None and not isinstance(annotations, list):
            raise ValueError(f"{record_id}: adjudicated_annotations must be a list or null.")

        pronunciations = worksheet.get("adjudicated_pronunciations")
        if not isinstance(pronunciations, list):
            raise ValueError(f"{record_id}: choose adjudicated_pronunciations as a list, including [] when none apply.")

        record = deepcopy(candidate)
        resolved = status in {"resolved", "confirm_agreement"}
        record["review_status"] = "adjudicated" if resolved else "needs_review"
        record["annotations"] = deepcopy(annotations)
        if isinstance(record["annotations"], list):
            for annotation in record["annotations"]:
                if not isinstance(annotation, dict):
                    raise ValueError(f"{record_id}: every adjudicated annotation must be an object.")
                annotation["annotation_method"] = "manual"
                annotation["verification_status"] = "adjudicated" if resolved else "needs_review"
        record["pronunciations"] = deepcopy(pronunciations)
        record["review_notes"] = notes
        record["adjudication"] = {
            "adjudicator": adjudicator,
            "date": adjudication_date,
            "status": "resolved" if resolved else "needs_review",
        }
        if annotation_guide_version:
            record["adjudication"]["annotation_guide_version"] = annotation_guide_version
        output.append(record)
        counts["adjudicated_words" if resolved else "needs_review_words"] += 1
    return output, counts
