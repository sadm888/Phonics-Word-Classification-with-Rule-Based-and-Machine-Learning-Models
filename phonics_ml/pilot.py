"""Status reporting for the independent ten-category pilot review files."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .review_validation import inspect_review_file
from .splitting import _load_jsonl, _record_id


COMPLETE_STATES = {"reviewed", "human_reviewed", "adjudicated", "gold"}


def _index(path: str | Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in _load_jsonl(path):
        record_id = _record_id(row)
        if record_id in result:
            raise ValueError(f"{path}: duplicate word ID {record_id!r}.")
        result[record_id] = row
    return result


def _word_state(record: dict[str, Any]) -> str:
    declared_statuses = {
        str(record.get(field)).strip().casefold()
        for field in ("review_status", "word_review_status", "verification_status")
        if record.get(field) is not None and str(record.get(field)).strip()
    }
    if len(declared_statuses) > 1:
        return "invalid_or_conflicting"
    status = str(
        record.get("review_status")
        or record.get("word_review_status")
        or record.get("verification_status")
        or "missing"
    ).casefold()
    annotations = record.get("annotations")
    annotation_states = [
        str(item.get("verification_status", "missing")).casefold()
        for item in annotations
        if isinstance(item, dict)
    ] if isinstance(annotations, list) else []

    if status == "needs_review" or any(state == "needs_review" for state in annotation_states):
        return "needs_review"
    if annotations is None and status in {"missing", "unreviewed"}:
        return "unreviewed"
    if status in COMPLETE_STATES and isinstance(annotations, list):
        if all(state in COMPLETE_STATES for state in annotation_states) and len(annotation_states) == len(annotations):
            return "reviewed"
        if any(state == "candidate" for state in annotation_states):
            return "in_progress"
    if status == "candidate" or any(state == "candidate" for state in annotation_states):
        return "in_progress"
    return "invalid_or_conflicting"


def _reviewer_summary(path: str | Path, records: dict[str, dict[str, Any]], total: int) -> dict[str, Any]:
    from collections import Counter

    counts = Counter(_word_state(record) for record in records.values())
    reviewed = counts["reviewed"]
    needs_review = counts["needs_review"]
    if reviewed == 0 and needs_review == 0 and counts["in_progress"] == 0 and counts["invalid_or_conflicting"] == 0:
        status = "not_started"
    elif reviewed + needs_review == total and counts["in_progress"] == 0 and counts["invalid_or_conflicting"] == 0:
        status = "complete_with_unresolved" if needs_review else "complete"
    else:
        status = "in_progress"
    return {
        "file": str(path),
        "status": status,
        "word_count": total,
        "reviewed_words": reviewed,
        "needs_review_words": needs_review,
        "in_progress_words": counts["in_progress"],
        "unreviewed_words": counts["unreviewed"],
        "invalid_or_conflicting_words": counts["invalid_or_conflicting"],
    }


def summarize_pilot(
    candidate_path: str | Path,
    reviewer_a_path: str | Path,
    reviewer_b_path: str | Path,
    *,
    guide_path: str | Path = "annotation_guide.md",
) -> dict[str, Any]:
    """Check candidate/reviewer alignment and summarize review progress."""
    candidate = _index(candidate_path)
    reviewer_a = _index(reviewer_a_path)
    reviewer_b = _index(reviewer_b_path)
    reviewer_validation = {
        "reviewer_a": inspect_review_file(reviewer_a_path, guide_path=guide_path),
        "reviewer_b": inspect_review_file(reviewer_b_path, guide_path=guide_path),
    }
    candidate_ids = set(candidate)
    alignment_errors: list[str] = []
    for reviewer_name, reviewed in (("reviewer_a", reviewer_a), ("reviewer_b", reviewer_b)):
        if set(reviewed) != candidate_ids:
            alignment_errors.append(
                f"{reviewer_name} IDs differ from candidate pool "
                f"(missing={sorted(candidate_ids - set(reviewed))}, extra={sorted(set(reviewed) - candidate_ids)})."
            )
            continue
        mismatched = sorted(
            record_id for record_id in candidate_ids
            if candidate[record_id].get("word") != reviewed[record_id].get("word")
        )
        if mismatched:
            alignment_errors.append(f"{reviewer_name} spellings differ for IDs: {mismatched}.")

    candidate_hash = hashlib.sha256(Path(candidate_path).read_bytes()).hexdigest()
    reviewer_a_summary = _reviewer_summary(reviewer_a_path, reviewer_a, len(candidate))
    reviewer_b_summary = _reviewer_summary(reviewer_b_path, reviewer_b, len(candidate))
    for reviewer_name, records in (("reviewer_a", reviewer_a), ("reviewer_b", reviewer_b)):
        invalid_ids = {
            issue["record_id"]
            for issue in reviewer_validation[reviewer_name]["issues"]
            if issue["severity"] == "error" and issue.get("record_id")
        }
        summary = reviewer_a_summary if reviewer_name == "reviewer_a" else reviewer_b_summary
        if invalid_ids:
            for record_id in invalid_ids:
                state = _word_state(records[record_id])
                counter_key = {
                    "reviewed": "reviewed_words",
                    "needs_review": "needs_review_words",
                    "in_progress": "in_progress_words",
                    "unreviewed": "unreviewed_words",
                    "invalid_or_conflicting": "invalid_or_conflicting_words",
                }.get(state)
                if counter_key and summary[counter_key] > 0:
                    summary[counter_key] -= 1
            summary["invalid_or_conflicting_words"] += len(invalid_ids)
            summary["status"] = "in_progress"
        if reviewer_validation[reviewer_name]["error_count"] and not invalid_ids:
            summary["status"] = "in_progress"
        summary["structural_error_count"] = reviewer_validation[reviewer_name]["error_count"]
        issue_codes: dict[str, set[str]] = {}
        for issue in reviewer_validation[reviewer_name]["issues"]:
            if issue["severity"] == "error" and issue.get("record_id"):
                issue_codes.setdefault(issue["record_id"], set()).add(issue["code"])
        summary["structural_issues"] = [
            {"word_id": record_id, "issue_codes": sorted(codes)}
            for record_id, codes in sorted(issue_codes.items())
        ]
    both_reviewed = (
        reviewer_a_summary["status"] == "complete"
        and reviewer_b_summary["status"] == "complete"
        and not alignment_errors
    )
    return {
        "schema_version": 1,
        "pilot": "ten_category_pilot",
        "word_count": len(candidate),
        "candidate_file": str(candidate_path),
        "candidate_sha256": candidate_hash,
        "alignment_ok": not alignment_errors,
        "alignment_errors": alignment_errors,
        "reviewers": {
            "reviewer_a": reviewer_a_summary,
            "reviewer_b": reviewer_b_summary,
        },
        "agreement_status": "ready_to_calculate" if both_reviewed else "waiting_for_both_complete_reviews",
        "notes": [
            "This report tracks process status; it does not assess annotation correctness.",
            "Words marked needs_review are not counted as agreement-eligible completed words.",
            "Source-derived frequency and learner-level review is tracked separately.",
        ],
    }


def markdown_pilot_status(report: dict[str, Any]) -> str:
    lines = [
        "# Ten-category pilot status",
        "",
        f"- Candidate words: {report['word_count']}",
        f"- Candidate/reviewer IDs and spellings aligned: {'yes' if report['alignment_ok'] else 'no'}",
        f"- Agreement report: {report['agreement_status']}",
        "",
        "| Reviewer | Status | Reviewed | Needs review | In progress | Unreviewed | Invalid/conflicting |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for reviewer_name, reviewer in report["reviewers"].items():
        lines.append(
            f"| {reviewer_name} | {reviewer['status']} | {reviewer['reviewed_words']} | "
            f"{reviewer['needs_review_words']} | {reviewer['in_progress_words']} | "
            f"{reviewer['unreviewed_words']} | {reviewer['invalid_or_conflicting_words']} |"
        )
    for reviewer_name, reviewer in report["reviewers"].items():
        if reviewer.get("structural_issues"):
            lines.extend(["", f"### {reviewer_name} structural issues", ""])
            lines.extend(
                f"- `{item['word_id']}`: {', '.join(f'`{code}`' for code in item['issue_codes'])}"
                for item in reviewer["structural_issues"]
            )
    lines.extend(["", "## Alignment issues", ""])
    lines.extend(f"- {issue}" for issue in report["alignment_errors"])
    if not report["alignment_errors"]:
        lines.append("None.")
    lines.extend(["", "## Notes", ""])
    lines.extend(f"- {note}" for note in report["notes"])
    lines.append("")
    return "\n".join(lines)
