"""Shared structural and guide-version preflight for human reviewer files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .data_quality import validate_dataset
from .guide import annotation_guide_evidence
from .splitting import _load_jsonl, _record_id


def _review_report(path: str | Path, guide_path: str | Path) -> dict[str, Any]:
    report = validate_dataset(path)
    guide_version = annotation_guide_evidence(guide_path)["version"]
    for record in _load_jsonl(path):
        record_id = _record_id(record)
        record_version = record.get("annotation_guide_version")
        if record_version != guide_version:
            code = "annotation_guide_version_missing" if not record_version else "annotation_guide_version_mismatch"
            report["issues"].append({
                "severity": "error",
                "code": code,
                "record_id": record_id,
                "message": f"Reviewer record guide version {record_version!r} does not match {guide_version!r}.",
            })
            report["error_count"] += 1
    return report


def inspect_review_file(
    path: str | Path,
    *,
    guide_path: str | Path = "annotation_guide.md",
) -> dict[str, Any]:
    """Return all structural issues so pilot status can list affected word IDs."""
    return _review_report(path, guide_path)


def validate_review_file(
    path: str | Path,
    *,
    guide_path: str | Path = "annotation_guide.md",
) -> dict[str, Any]:
    """Reject structural errors or reviewer rows tagged with a different guide."""
    report = _review_report(path, guide_path)
    if report["error_count"]:
        details = [
            f"{issue.get('record_id') or '<file>'} [{issue['code']}]: {issue['message']}"
            for issue in report["issues"]
            if issue["severity"] == "error"
        ]
        preview = "; ".join(details[:8])
        remaining = max(0, len(details) - 8)
        suffix = f"; and {remaining} more" if remaining else ""
        raise ValueError(
            f"Reviewer file {path} has {report['error_count']} structural error(s): {preview}{suffix}"
        )
    return report
