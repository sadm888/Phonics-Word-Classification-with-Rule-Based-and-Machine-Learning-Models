"""Aggregate Phase 1 review, agreement, and adjudicated-data gates."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from .agreement import compare_reviewers
from .data_quality import validate_dataset
from .guide import annotation_guide_evidence
from .pilot import summarize_pilot
from .splitting import _load_jsonl, _record_id


FINISHED_REVIEW_STATES = {"complete", "complete_with_unresolved"}


def _file_evidence(path: str | Path) -> dict[str, str]:
    raw = Path(path).read_bytes()
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}


def create_phase1_closeout_report(
    candidate_path: str | Path,
    reviewer_a_path: str | Path,
    reviewer_b_path: str | Path,
    *,
    adjudicated_path: str | Path | None = None,
    registry_path: str | Path | None = None,
    guide_path: str | Path = "annotation_guide.md",
    single_reviewer_id: str | None = None,
    limitation_note: str | None = None,
) -> dict[str, Any]:
    """Summarize Phase 1 gates without treating candidate or fixture labels as gold."""
    guide_evidence = annotation_guide_evidence(guide_path)
    guide_version = guide_evidence["version"]
    pilot = summarize_pilot(
        candidate_path, reviewer_a_path, reviewer_b_path, guide_path=guide_path
    )
    reviewer_statuses = {
        name: reviewer["status"]
        for name, reviewer in pilot["reviewers"].items()
    }
    reviews_finished = all(status in FINISHED_REVIEW_STATES for status in reviewer_statuses.values())
    both_fully_reviewed = all(status == "complete" for status in reviewer_statuses.values())

    single_reviewer_id = single_reviewer_id.strip() if single_reviewer_id else None
    limitation_note = limitation_note.strip() if limitation_note else None
    if single_reviewer_id and single_reviewer_id not in {"reviewer_a", "reviewer_b"}:
        raise ValueError("single_reviewer_id must be 'reviewer_a' or 'reviewer_b'.")
    if bool(single_reviewer_id) != bool(limitation_note):
        raise ValueError("single_reviewer_id and a non-empty limitation_note must be provided together.")
    selected_single_reviewer_complete = (
        single_reviewer_id is not None
        and reviewer_statuses.get(single_reviewer_id) == "complete"
    )
    single_protocol_satisfied = selected_single_reviewer_complete and bool(limitation_note)
    review_protocol_satisfied = both_fully_reviewed or single_protocol_satisfied

    agreement = None
    if reviews_finished and not single_reviewer_id:
        agreement = compare_reviewers(reviewer_a_path, reviewer_b_path, guide_path=guide_path)

    quality = None
    fully_adjudicated = False
    adjudicated_lineage: dict[str, Any] | None = None
    if adjudicated_path is not None:
        quality = validate_dataset(adjudicated_path, source_registry_path=registry_path)
        states = quality["review_state_distribution"]
        candidate_records = _load_jsonl(candidate_path)
        adjudicated_records = _load_jsonl(adjudicated_path)
        candidate_pairs = [(_record_id(row), row.get("word")) for row in candidate_records]
        adjudicated_pairs = [(_record_id(row), row.get("word")) for row in adjudicated_records]
        same_pilot_records = candidate_pairs == adjudicated_pairs

        manifest_path = Path(adjudicated_path).with_suffix(".manifest.json")
        manifest: dict[str, Any] | None = None
        if manifest_path.is_file():
            try:
                parsed = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError):
                parsed = None
            if isinstance(parsed, dict):
                manifest = parsed
        candidate_hash = _file_evidence(candidate_path)["sha256"]
        output_hash = _file_evidence(adjudicated_path)["sha256"]
        try:
            manifest_paths_and_hashes_match = bool(
                manifest
                and manifest.get("candidate_sha256") == candidate_hash
                and manifest.get("output_sha256") == output_hash
                and manifest.get("candidate_file")
                and manifest.get("output_file")
                and Path(manifest["candidate_file"]).resolve() == Path(candidate_path).resolve()
                and Path(manifest["output_file"]).resolve() == Path(adjudicated_path).resolve()
            )
        except (OSError, TypeError, ValueError):
            manifest_paths_and_hashes_match = False
        try:
            guide_manifest_matches = bool(
                manifest
                and manifest.get("annotation_guide_version") == guide_version
                and manifest.get("annotation_guide_sha256") == guide_evidence["sha256"]
                and manifest.get("annotation_guide_file")
                and Path(manifest["annotation_guide_file"]).resolve() == Path(guide_path).resolve()
            )
        except (OSError, TypeError, ValueError):
            guide_manifest_matches = False
        if single_reviewer_id:
            selected_reviewer_path = reviewer_a_path if single_reviewer_id == "reviewer_a" else reviewer_b_path if single_reviewer_id == "reviewer_b" else None
            selected_reviewer = _file_evidence(selected_reviewer_path) if selected_reviewer_path else None
            manifest_review_date = manifest.get("review_date") if manifest else None
            try:
                manifest_valid = bool(
                    manifest_paths_and_hashes_match
                    and manifest.get("review_mode") == "single_reviewer_with_documented_limitation"
                    and selected_reviewer
                    and manifest.get("reviewer_sha256") == selected_reviewer["sha256"]
                    and manifest.get("reviewer_file")
                    and Path(manifest["reviewer_file"]).resolve() == Path(selected_reviewer_path).resolve()
                    and manifest.get("reviewer_id") == single_reviewer_id
                    and manifest.get("limitation_note") == limitation_note
                    and guide_manifest_matches
                    and isinstance(manifest_review_date, str)
                    and len(manifest_review_date) == 10
                    and date.fromisoformat(manifest_review_date)
                )
            except (OSError, TypeError, ValueError):
                manifest_valid = False
            expected_review_state = "reviewed"
            record_provenance_valid = bool(
                manifest_review_date
                and all(
                    isinstance(row.get("single_reviewer_review"), dict)
                    and row["single_reviewer_review"].get("reviewer_id") == single_reviewer_id
                    and row["single_reviewer_review"].get("limitation_note") == limitation_note
                    and row["single_reviewer_review"].get("date") == manifest_review_date
                    and row["single_reviewer_review"].get("annotation_guide_version") == guide_version
                    for row in adjudicated_records
                )
            )
        else:
            manifest_valid = manifest_paths_and_hashes_match and guide_manifest_matches
            expected_review_state = "adjudicated"
            record_provenance_valid = True
        adjudicated_lineage = {
            "manifest_file": str(manifest_path),
            "manifest_present": manifest is not None,
            "manifest_matches_candidate_and_output": manifest_valid,
            "manifest_matches_annotation_guide": guide_manifest_matches,
            "same_candidate_ids_and_spellings_in_same_order": same_pilot_records,
            "record_level_review_provenance_matches_manifest": record_provenance_valid,
        }
        fully_adjudicated = (
            quality["word_count"] == pilot["word_count"]
            and same_pilot_records
            and manifest_valid
            and record_provenance_valid
            and states.get(expected_review_state, 0) == pilot["word_count"]
            and quality["error_count"] == 0
            and quality["warning_count"] == 0
        )

    input_files = {
        "candidate": _file_evidence(candidate_path),
        "reviewer_a": _file_evidence(reviewer_a_path),
        "reviewer_b": _file_evidence(reviewer_b_path),
        "annotation_guide": {"path": guide_evidence["path"], "sha256": guide_evidence["sha256"]},
    }
    if adjudicated_path is not None:
        input_files["adjudicated"] = _file_evidence(adjudicated_path)
        manifest_path = Path(adjudicated_path).with_suffix(".manifest.json")
        if manifest_path.is_file():
            input_files["adjudication_manifest"] = _file_evidence(manifest_path)
    if registry_path is not None:
        input_files["source_registry"] = _file_evidence(registry_path)

    gates = {
        "candidate_reviewer_alignment": {
            "passed": pilot["alignment_ok"],
            "detail": "Candidate and both reviewer files have matching IDs and spellings." if pilot["alignment_ok"] else "Candidate/reviewer ID or spelling alignment needs repair.",
        },
        "review_protocol_satisfied": {
            "passed": review_protocol_satisfied,
            "detail": "Both reviewers completed every word without unresolved status." if both_fully_reviewed else f"Single-reviewer limitation recorded for {single_reviewer_id!r}; selected reviewer completed every word." if single_protocol_satisfied else f"Reviewer states: {reviewer_statuses}; a complete two-reviewer protocol or completed documented single-reviewer protocol is required.",
        },
        "agreement_report_available": {
            "passed": agreement is not None or single_protocol_satisfied,
            "detail": "Agreement was calculated on eligible completed review pairs." if agreement is not None else "Not applicable; the report records the single-reviewer limitation." if single_protocol_satisfied else "Agreement is unavailable until both review files are complete.",
        },
        "adjudicated_dataset_validated": {
            "passed": fully_adjudicated,
            "detail": (
                "Single-review data matches candidate IDs/spellings/order, its export manifest matches candidate/output hashes, all records are reviewed, and validation has zero issues."
                if fully_adjudicated and single_reviewer_id
                else "Adjudicated data matches candidate IDs/spellings/order, its export manifest matches candidate/output hashes, all records are adjudicated, and validation has zero issues."
                if fully_adjudicated
                else "A complete reviewed dataset with exact pilot alignment, a matching export manifest, and zero validation issues has not been supplied."
            ),
        },
    }
    closeout_ready = all(gate["passed"] for gate in gates.values())
    return {
        "schema_version": 1,
        "phase": "phase_1",
        "status": "complete" if closeout_ready else "in_progress",
        "closeout_ready": closeout_ready,
        "candidate_file": str(candidate_path),
        "annotation_guide_version": guide_version,
        "input_files": input_files,
        "pilot_status": pilot,
        "agreement": agreement,
        "adjudicated_quality": quality,
        "adjudicated_lineage": adjudicated_lineage,
        "review_protocol": {
            "mode": "single_reviewer_with_documented_limitation" if single_reviewer_id else "two_independent_reviewers",
            "single_reviewer_id": single_reviewer_id,
            "limitation_note": limitation_note,
        },
        "gates": gates,
        "note": "A passed structural quality report does not establish linguistic correctness. Review protocol and any documented limitation are reported separately; single-reviewer mode never implies independent agreement.",
    }


def markdown_phase1_closeout_report(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 1 closeout report", "",
        f"- Status: **{report['status']}**",
        f"- Closeout ready: **{'yes' if report['closeout_ready'] else 'no'}**",
        f"- Candidate words: {report['pilot_status']['word_count']}", "",
        f"- Annotation guide: `{report.get('annotation_guide_version', 'unknown')}`", "",
        "## Input file evidence", "",
        "| Input | Path | SHA-256 |", "|---|---|---|",
    ]
    for name, evidence in report["input_files"].items():
        lines.append(f"| `{name}` | `{evidence['path']}` | `{evidence['sha256']}` |")
    lines.extend([
        "",
        "## Completion gates", "",
        "| Gate | Result | Detail |", "|---|---|---|",
    ])
    for name, gate in report["gates"].items():
        lines.append(f"| `{name}` | {'passed' if gate['passed'] else 'open'} | {gate['detail']} |")
    lines.extend(["", "## Reviewer progress", "", "| Reviewer | Status | Reviewed | Needs review | Unreviewed |", "|---|---|---:|---:|---:|"])
    for name, reviewer in report["pilot_status"]["reviewers"].items():
        lines.append(f"| {name} | {reviewer['status']} | {reviewer['reviewed_words']} | {reviewer['needs_review_words']} | {reviewer['unreviewed_words']} |")
    agreement = report.get("agreement")
    lines.extend(["", "## Agreement", ""])
    if agreement is None:
        lines.append("Not calculated because both reviewer files are not complete.")
    else:
        lines.extend([
            f"- Eligible word pairs: {agreement['eligible_word_count']}",
            f"- Excluded word pairs: {agreement['excluded_unreviewed_count']}",
            f"- Category presence agreement: {agreement['category_presence_agreement']}",
        ])
    quality = report.get("adjudicated_quality")
    protocol = report.get("review_protocol", {})
    lines.extend(["", "## Review protocol", "", f"- Mode: `{protocol.get('mode', 'unknown')}`"])
    if protocol.get("limitation_note"):
        lines.append(f"- Single-reviewer limitation: {protocol['limitation_note']}")
    lines.extend(["", "## Final reviewed-data quality", ""])
    if quality is None:
        lines.append("Not available; no adjudicated dataset was supplied.")
    else:
        lines.extend([
            f"- Words: {quality['word_count']}",
            f"- Errors: {quality['error_count']}",
            f"- Warnings: {quality['warning_count']}",
            f"- Review states: `{quality['review_state_distribution']}`",
        ])
        lineage = report.get("adjudicated_lineage") or {}
        lines.extend([
            "",
            f"- Export manifest present and hash-matched: {'yes' if lineage.get('manifest_matches_candidate_and_output') else 'no'}",
            f"- Export manifest matches annotation guide: {'yes' if lineage.get('manifest_matches_annotation_guide') else 'no'}",
            f"- Candidate IDs/spellings/order match: {'yes' if lineage.get('same_candidate_ids_and_spellings_in_same_order') else 'no'}",
            f"- Record-level reviewer/date/limitation matches manifest: {'yes' if lineage.get('record_level_review_provenance_matches_manifest') else 'no'}",
        ])
    lines.extend(["", f"> {report['note']}", ""])
    return "\n".join(lines)
