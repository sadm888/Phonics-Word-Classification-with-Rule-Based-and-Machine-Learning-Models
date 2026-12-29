"""Export a fully completed one-reviewer pilot with an explicit limitation."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
import hashlib
from pathlib import Path
import re
from typing import Any

from .guide import annotation_guide_evidence
from .review_validation import validate_review_file
from .splitting import _load_jsonl, _record_id


def export_single_review_records(
    candidate_path: str | Path,
    reviewer_path: str | Path,
    *,
    reviewer_id: str,
    limitation_note: str,
    review_date: str | None = None,
    guide_path: str | Path = "annotation_guide.md",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Create human-reviewed records without claiming independent agreement."""
    reviewer_id = reviewer_id.strip()
    limitation_note = limitation_note.strip()
    if not reviewer_id:
        raise ValueError("A reviewer name or stable project ID is required.")
    if not limitation_note:
        raise ValueError("A written single-reviewer limitation is required.")
    review_date = review_date or date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", review_date):
        raise ValueError("review_date must use ISO format YYYY-MM-DD.")
    try:
        date.fromisoformat(review_date)
    except ValueError as exc:
        raise ValueError("review_date must use ISO format YYYY-MM-DD.") from exc

    guide = annotation_guide_evidence(guide_path)
    validate_review_file(reviewer_path, guide_path=guide_path)
    candidates = _load_jsonl(candidate_path)
    reviews = _load_jsonl(reviewer_path)
    candidate_ids = [_record_id(record) for record in candidates]
    review_ids = [_record_id(record) for record in reviews]
    if candidate_ids != review_ids:
        raise ValueError("Candidate and single-review files must have identical IDs in identical order.")

    output: list[dict[str, Any]] = []
    for candidate, review in zip(candidates, reviews):
        record_id = _record_id(candidate)
        if candidate.get("word") != review.get("word"):
            raise ValueError(f"{record_id}: reviewer spelling differs from the candidate pool.")
        declared_reviewer = str(review.get("reviewer_id") or "").strip()
        if declared_reviewer and declared_reviewer != reviewer_id:
            raise ValueError(f"{record_id}: reviewer_id {declared_reviewer!r} does not match {reviewer_id!r}.")
        if str(review.get("review_status", "")).casefold() != "reviewed":
            raise ValueError(f"{record_id}: single-review export requires review_status 'reviewed' on every word.")
        annotations = review.get("annotations")
        if not isinstance(annotations, list):
            raise ValueError(f"{record_id}: reviewed annotations must be a list (use [] for a reviewed negative).")

        record = deepcopy(candidate)
        record["annotations"] = deepcopy(annotations)
        for annotation in record["annotations"]:
            annotation["annotation_method"] = "manual"
            annotation["verification_status"] = "reviewed"
        pronunciations = review.get("pronunciations", [])
        record["pronunciations"] = deepcopy(pronunciations)
        record["review_status"] = "reviewed"
        record["review_notes"] = deepcopy(review.get("review_notes", []))
        record["single_reviewer_review"] = {
            "reviewer_id": reviewer_id,
            "date": review_date,
            "limitation_note": limitation_note,
            "annotation_guide_version": guide["version"],
        }
        output.append(record)

    manifest = {
        "schema_version": 1,
        "review_mode": "single_reviewer_with_documented_limitation",
        "candidate_file": str(candidate_path),
        "candidate_sha256": hashlib.sha256(Path(candidate_path).read_bytes()).hexdigest(),
        "reviewer_file": str(reviewer_path),
        "reviewer_sha256": hashlib.sha256(Path(reviewer_path).read_bytes()).hexdigest(),
        "reviewer_id": reviewer_id,
        "review_date": review_date,
        "limitation_note": limitation_note,
        "annotation_guide_file": guide["path"],
        "annotation_guide_version": guide["version"],
        "annotation_guide_sha256": guide["sha256"],
        "word_count": len(output),
    }
    return output, manifest
