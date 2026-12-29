"""Inter-annotator agreement for two independent phonics JSONL reviews."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from .rule_based import CATEGORY_IDS
from .review_validation import validate_review_file
from .splitting import _load_jsonl, _record_id


COMPLETE_WORD_STATES = {"reviewed", "human_reviewed", "adjudicated", "gold"}


def _review_status(record: dict[str, Any]) -> str:
    declared = {
        str(record.get(key)).strip().casefold()
        for key in ("review_status", "word_review_status", "verification_status")
        if record.get(key) is not None and str(record.get(key)).strip()
    }
    if len(declared) > 1:
        return "conflicting_word_status"
    for key in ("review_status", "word_review_status", "verification_status"):
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).casefold()
    return "missing"


def _complete_status(record: dict[str, Any]) -> str:
    status = _review_status(record)
    if status not in COMPLETE_WORD_STATES:
        return status
    annotations = record.get("annotations")
    if not isinstance(annotations, list):
        return "annotations_missing"
    for annotation in annotations:
        if not isinstance(annotation, dict):
            return "annotation_malformed"
        annotation_status = str(annotation.get("verification_status", "")).casefold()
        if annotation_status not in COMPLETE_WORD_STATES:
            return "annotation_unreviewed"
    pronunciations = record.get("pronunciations", [])
    if not isinstance(pronunciations, list) or any(not isinstance(item, dict) for item in pronunciations):
        return "pronunciation_malformed"
    return status


def _pronunciation_signature(record: dict[str, Any]) -> tuple[str, ...]:
    """Compare complete pronunciation records independent of list order."""
    pronunciations = record.get("pronunciations", [])
    if not isinstance(pronunciations, list):
        raise ValueError(f"{_record_id(record)}: pronunciations must be a list.")
    if any(not isinstance(item, dict) for item in pronunciations):
        raise ValueError(f"{_record_id(record)}: pronunciation records must be objects.")
    return tuple(sorted(
        json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for item in pronunciations
    ))


def _index_records(path: str | Path) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for record in _load_jsonl(path):
        record_id = _record_id(record)
        if record_id in indexed:
            raise ValueError(f"{path}: duplicate word ID {record_id!r}.")
        indexed[record_id] = record
    return indexed


def _annotation_signatures(record: dict[str, Any]) -> Counter[tuple[Any, ...]]:
    annotations = record.get("annotations")
    if not isinstance(annotations, list):
        raise ValueError(f"{_record_id(record)}: completed review needs annotations as a list.")
    signatures: Counter[tuple[Any, ...]] = Counter()
    for index, annotation in enumerate(annotations):
        if not isinstance(annotation, dict):
            raise ValueError(f"{_record_id(record)}: annotation {index} is not an object.")
        category = annotation.get("category")
        if category not in CATEGORY_IDS:
            raise ValueError(f"{_record_id(record)}: annotation {index} has unknown category {category!r}.")
        segments = annotation.get("segments")
        if not isinstance(segments, list) or not segments:
            raise ValueError(f"{_record_id(record)}: annotation {index} has no segments.")
        segment_signature: list[tuple[int, int, str]] = []
        word = str(record.get("word", ""))
        for segment in segments:
            if not isinstance(segment, dict):
                raise ValueError(f"{_record_id(record)}: annotation {index} has a malformed segment.")
            start, end, text = segment.get("start"), segment.get("end"), segment.get("text")
            if not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool) or not isinstance(text, str):
                raise ValueError(f"{_record_id(record)}: annotation {index} has invalid segment fields.")
            if start < 0 or end <= start or end > len(word) or word[start:end] != text:
                raise ValueError(f"{_record_id(record)}: annotation {index} has a segment that does not match its word offsets.")
            segment_signature.append((start, end, text))
        signatures[(category, tuple(segment_signature), str(annotation.get("pronunciation_variant_id") or ""))] += 1
    return signatures


def _cohen_kappa(both_yes: int, a_only: int, b_only: int, both_no: int) -> float | None:
    total = both_yes + a_only + b_only + both_no
    if not total:
        return None
    observed = (both_yes + both_no) / total
    a_yes, a_no = both_yes + a_only, b_only + both_no
    b_yes, b_no = both_yes + b_only, a_only + both_no
    expected = ((a_yes * b_yes) + (a_no * b_no)) / (total * total)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def compare_reviewers(
    reviewer_a_path: str | Path,
    reviewer_b_path: str | Path,
    *,
    guide_path: str | Path = "annotation_guide.md",
) -> dict[str, Any]:
    """Compare files with identical word IDs; exclude any pair not fully reviewed."""
    validate_review_file(reviewer_a_path, guide_path=guide_path)
    validate_review_file(reviewer_b_path, guide_path=guide_path)
    a_records = _index_records(reviewer_a_path)
    b_records = _index_records(reviewer_b_path)
    if set(a_records) != set(b_records):
        missing_a = sorted(set(b_records) - set(a_records))
        missing_b = sorted(set(a_records) - set(b_records))
        raise ValueError(f"Reviewer files must have identical word IDs (missing from A={missing_a}, missing from B={missing_b}).")

    eligible: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    excluded: list[dict[str, str]] = []
    for record_id in sorted(a_records):
        a, b = a_records[record_id], b_records[record_id]
        if a.get("word") != b.get("word"):
            raise ValueError(f"Word spelling differs for shared ID {record_id!r}.")
        status_a, status_b = _complete_status(a), _complete_status(b)
        if status_a not in COMPLETE_WORD_STATES or status_b not in COMPLETE_WORD_STATES:
            excluded.append({"word_id": record_id, "word": str(a.get("word", "")), "reviewer_a_status": status_a, "reviewer_b_status": status_b})
            continue
        eligible.append((record_id, a, b))

    per_category: dict[str, dict[str, Any]] = {}
    presence_matches = 0
    presence_pairs = len(eligible) * len(CATEGORY_IDS)
    exact_word_matches = 0
    exact_a_total = exact_b_total = exact_shared_total = 0
    disagreements: list[dict[str, Any]] = []
    pronunciation_disagreements: list[dict[str, Any]] = []
    pronunciation_matches = 0
    for record_id, a, b in eligible:
        if _pronunciation_signature(a) == _pronunciation_signature(b):
            pronunciation_matches += 1
        else:
            pronunciation_disagreements.append({
                "word_id": record_id,
                "word": a.get("word"),
                "reviewer_a": a.get("pronunciations", []),
                "reviewer_b": b.get("pronunciations", []),
            })

    for category in CATEGORY_IDS:
        both_yes = a_only = b_only = both_no = 0
        span_set_positive_matches = span_set_positive_comparable = 0
        span_set_mismatches = 0
        for record_id, a, b in eligible:
            a_signatures = _annotation_signatures(a)
            b_signatures = _annotation_signatures(b)
            a_category = Counter({signature: count for signature, count in a_signatures.items() if signature[0] == category})
            b_category = Counter({signature: count for signature, count in b_signatures.items() if signature[0] == category})
            a_present, b_present = bool(a_category), bool(b_category)
            if a_present == b_present:
                presence_matches += 1
            if a_present and b_present:
                both_yes += 1
            elif a_present:
                a_only += 1
            elif b_present:
                b_only += 1
            else:
                both_no += 1

            a_spans = Counter({(sig[1], sig[2]): count for sig, count in a_category.items()})
            b_spans = Counter({(sig[1], sig[2]): count for sig, count in b_category.items()})
            if a_spans or b_spans:
                span_set_positive_comparable += 1
                if a_spans == b_spans:
                    span_set_positive_matches += 1
                else:
                    span_set_mismatches += 1
                    disagreements.append({
                        "word_id": record_id,
                        "word": a.get("word"),
                        "category": category,
                        "reviewer_a": [{"segments": list(sig[0]), "pronunciation_variant_id": sig[1], "count": count} for sig, count in sorted(a_spans.items(), key=str)],
                        "reviewer_b": [{"segments": list(sig[0]), "pronunciation_variant_id": sig[1], "count": count} for sig, count in sorted(b_spans.items(), key=str)],
                    })

        category_n = len(eligible)
        per_category[category] = {
            "word_count": category_n,
            "both_positive": both_yes,
            "reviewer_a_only_positive": a_only,
            "reviewer_b_only_positive": b_only,
            "both_negative": both_no,
            "presence_agreement": ((both_yes + both_no) / category_n) if category_n else None,
            "cohen_kappa": _cohen_kappa(both_yes, a_only, b_only, both_no),
            "positive_span_set_matches": span_set_positive_matches,
            "positive_span_set_comparable_words": span_set_positive_comparable,
            "exact_span_set_agreement": (span_set_positive_matches / span_set_positive_comparable) if span_set_positive_comparable else None,
            "exact_span_set_mismatches": span_set_mismatches,
        }

    for _, a, b in eligible:
        a_signatures = _annotation_signatures(a)
        b_signatures = _annotation_signatures(b)
        if a_signatures == b_signatures:
            exact_word_matches += 1
        a_total, b_total = sum(a_signatures.values()), sum(b_signatures.values())
        shared = sum((a_signatures & b_signatures).values())
        exact_a_total += a_total
        exact_b_total += b_total
        exact_shared_total += shared
    precision = (exact_shared_total / exact_a_total) if exact_a_total else None
    recall = (exact_shared_total / exact_b_total) if exact_b_total else None
    if exact_shared_total:
        span_f1 = (2 * precision * recall / (precision + recall)) if precision is not None and recall is not None and precision + recall else None
    else:
        span_f1 = 0.0 if exact_a_total + exact_b_total else None
    kappas = [row["cohen_kappa"] for row in per_category.values() if row["cohen_kappa"] is not None]
    return {
        "reviewer_a_file": str(reviewer_a_path),
        "reviewer_b_file": str(reviewer_b_path),
        "reviewer_pair_count": len(a_records),
        "eligible_word_count": len(eligible),
        "excluded_unreviewed_count": len(excluded),
        "excluded_word_pairs": excluded,
        "category_presence_agreement": (presence_matches / presence_pairs) if presence_pairs else None,
        "macro_cohen_kappa": (sum(kappas) / len(kappas)) if kappas else None,
        "exact_word_annotation_set_agreement": (exact_word_matches / len(eligible)) if eligible else None,
        "exact_word_annotation_set_matches": exact_word_matches,
        "pronunciation_record_agreement": {
            "matching_word_count": pronunciation_matches,
            "comparable_word_count": len(eligible),
            "agreement": pronunciation_matches / len(eligible) if eligible else None,
            "disagreement_count": len(pronunciation_disagreements),
            "disagreements": pronunciation_disagreements,
        },
        "exact_span_micro": {
            "reviewer_a_annotation_count": exact_a_total,
            "reviewer_b_annotation_count": exact_b_total,
            "exact_shared_annotation_count": exact_shared_total,
            "precision": precision,
            "recall": recall,
            "f1": span_f1,
        },
        "per_category": per_category,
        "disagreements": disagreements,
        "notes": [
            "Only word pairs marked reviewed, human_reviewed, adjudicated, or gold by both reviewers are included.",
            "Cohen's kappa is reported per category and can be undefined for constant marginals.",
            "Exact span comparison includes segment boundaries and pronunciation variant ID; rationales are not compared.",
            "Agreement statistics describe reviewer consistency, not linguistic correctness.",
        ],
    }


def markdown_agreement_report(report: dict[str, Any]) -> str:
    lines = [
        "# Pilot inter-annotator agreement",
        "",
        f"- Reviewer A file: `{report['reviewer_a_file']}`",
        f"- Reviewer B file: `{report['reviewer_b_file']}`",
        f"- Matched word IDs: {report['reviewer_pair_count']}",
        f"- Eligible reviewed pairs: {report['eligible_word_count']}",
        f"- Excluded unresolved/unreviewed pairs: {report['excluded_unreviewed_count']}",
        f"- Category presence agreement: {_fmt(report['category_presence_agreement'])}",
        f"- Macro Cohen's kappa: {_fmt(report['macro_cohen_kappa'])}",
        f"- Exact full annotation-set agreement: {_fmt(report['exact_word_annotation_set_agreement'])}",
        "",
        "## Per-category agreement",
        "",
        "| Category | Both + | A only | B only | Both − | Presence agreement | Cohen's κ | Exact span-set agreement |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for category, row in report["per_category"].items():
        lines.append(
            f"| `{category}` | {row['both_positive']} | {row['reviewer_a_only_positive']} | {row['reviewer_b_only_positive']} | {row['both_negative']} | {_fmt(row['presence_agreement'])} | {_fmt(row['cohen_kappa'])} | {_fmt(row['exact_span_set_agreement'])} |"
        )
    span = report["exact_span_micro"]
    lines.extend([
        "",
        "## Exact span agreement",
        "",
        f"- Exact shared annotations: {span['exact_shared_annotation_count']}",
        f"- Reviewer A annotations: {span['reviewer_a_annotation_count']}",
        f"- Reviewer B annotations: {span['reviewer_b_annotation_count']}",
        f"- Precision: {_fmt(span['precision'])}",
        f"- Recall: {_fmt(span['recall'])}",
        f"- F1: {_fmt(span['f1'])}",
        "",
        "## Pronunciation record agreement",
        "",
        f"- Matching word records: {report['pronunciation_record_agreement']['matching_word_count']} / {report['pronunciation_record_agreement']['comparable_word_count']}",
        f"- Agreement: {_fmt(report['pronunciation_record_agreement']['agreement'])}",
        f"- Words with pronunciation disagreements: {report['pronunciation_record_agreement']['disagreement_count']}",
        "",
    ])
    pronunciation_differences = report["pronunciation_record_agreement"]["disagreements"]
    if pronunciation_differences:
        lines.extend(["| Word ID | Word | Reviewer A pronunciations | Reviewer B pronunciations |", "|---|---|---|---|"])
        for item in pronunciation_differences:
            a_records = json.dumps(item["reviewer_a"], ensure_ascii=False, sort_keys=True)
            b_records = json.dumps(item["reviewer_b"], ensure_ascii=False, sort_keys=True)
            lines.append(f"| `{item['word_id']}` | `{item['word']}` | `{a_records}` | `{b_records}` |")
    else:
        lines.append("No pronunciation-record disagreements among eligible word pairs.")
    lines.extend([
        "",
        "## Disagreements",
        "",
    ])
    if report["disagreements"]:
        lines.extend(["| Word ID | Word | Category | Reviewer A segments | Reviewer B segments |", "|---|---|---|---|---|"])
        for item in report["disagreements"]:
            a_segments = "; ".join(str(entry["segments"]) for entry in item["reviewer_a"])
            b_segments = "; ".join(str(entry["segments"]) for entry in item["reviewer_b"])
            lines.append(f"| `{item['word_id']}` | `{item['word']}` | `{item['category']}` | {a_segments or '—'} | {b_segments or '—'} |")
    else:
        lines.append("No category-span disagreements among eligible word pairs.")
    lines.extend(["", "## Interpretation", ""])
    lines.extend(f"- {note}" for note in report["notes"])
    lines.append("")
    return "\n".join(lines)


def _fmt(value: Any) -> str:
    return "—" if value is None else f"{float(value):.3f}"
