"""Phase 3 independent evaluation readiness and evidence report."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .agreement import compare_reviewers
from .data_quality import validate_dataset
from .guide import annotation_guide_evidence
from .pilot import summarize_pilot
from .splitting import _load_jsonl, _record_id, validate_split_manifest


def _evidence(path: str | Path) -> dict[str, str]:
    file_path = Path(path)
    return {"path": str(path), "sha256": hashlib.sha256(file_path.read_bytes()).hexdigest()}


def create_phase3_readiness_report(
    candidate_path: str | Path,
    reviewer_a_path: str | Path,
    reviewer_b_path: str | Path,
    *,
    adjudicated_path: str | Path | None = None,
    split_manifest_path: str | Path | None = None,
    guide_path: str | Path = "annotation_guide.md",
    registry_path: str | Path | None = None,
) -> dict[str, Any]:
    """Assess Phase 3 review, adjudication, and split gates; never create labels."""
    guide = annotation_guide_evidence(guide_path)
    pilot = summarize_pilot(candidate_path, reviewer_a_path, reviewer_b_path, guide_path=guide_path)
    statuses = {name: row["status"] for name, row in pilot["reviewers"].items()}
    reviews_complete = all(statuses[name] == "complete" for name in statuses)
    reviewer_records = {
        name: _load_jsonl(reviewer_path)
        for name, reviewer_path in (("reviewer_a", reviewer_a_path), ("reviewer_b", reviewer_b_path))
    }
    same_ai_agent_two_pass = all(
        records and all(
            row.get("review_mode") == "ai_assisted_same_agent_two_pass"
            and isinstance(row.get("review_provenance"), dict)
            and row["review_provenance"].get("independent_reviewers") is False
            for row in records
        )
        for records in reviewer_records.values()
    )
    ai_passes_valid = False
    if same_ai_agent_two_pass:
        ai_passes_valid = all(
            validate_dataset(path, source_registry_path=registry_path)["error_count"] == 0
            and validate_dataset(path, source_registry_path=registry_path)["warning_count"] == 0
            for path in (reviewer_a_path, reviewer_b_path)
        )
    agreement = None
    agreement_error = None
    if reviews_complete and not same_ai_agent_two_pass:
        try:
            agreement = compare_reviewers(reviewer_a_path, reviewer_b_path, guide_path=guide_path)
        except Exception as exc:  # report blockers rather than masking readiness status
            agreement_error = str(exc)

    adjudication_quality = None
    adjudication_aligned = False
    if adjudicated_path is not None and Path(adjudicated_path).is_file():
        adjudication_quality = validate_dataset(adjudicated_path, source_registry_path=registry_path)
        candidates = _load_jsonl(candidate_path)
        final = _load_jsonl(adjudicated_path)
        adjudication_aligned = [(_record_id(r), r.get("word")) for r in candidates] == [
            (_record_id(r), r.get("word")) for r in final
        ]

    split_validation = None
    if split_manifest_path is not None and Path(split_manifest_path).is_file() and adjudicated_path:
        split_validation = validate_split_manifest(adjudicated_path, split_manifest_path)

    gates = {
        "reviewer_alignment": {
            "passed": bool(pilot["alignment_ok"]),
            "detail": "Both reviewer files must match the candidate IDs, spellings, and order.",
        },
        "two_independent_reviews_complete": {
            "passed": reviews_complete and not same_ai_agent_two_pass,
            "detail": "The two files are passes from the same AI agent, not independent reviewers." if same_ai_agent_two_pass else f"Reviewer states: {statuses}.",
        },
        "ai_two_pass_review_complete": {
            "passed": ai_passes_valid,
            "detail": "Both same-agent AI passes have 300 structurally valid reviewed records." if ai_passes_valid else "No complete, structurally valid same-agent AI pass pair detected.",
        },
        "agreement_calculated": {
            "passed": agreement is not None and not same_ai_agent_two_pass,
            "detail": "Independent agreement is not calculated for two passes from the same AI agent." if same_ai_agent_two_pass else ("Agreement requires both complete, structurally valid reviewer files." if agreement is None else "Agreement report calculated; agreement is a consistency measure, not correctness proof."),
        },
        "adjudicated_data_validated": {
            "passed": bool(
                adjudication_quality
                and adjudication_quality["error_count"] == 0
                and adjudication_quality["warning_count"] == 0
                and adjudication_aligned
            ),
            "detail": (
                "Supply a validated adjudicated export aligned to the candidate pool."
                if adjudication_quality is None
                else f"Aligned={adjudication_aligned}; errors={adjudication_quality['error_count']}; warnings={adjudication_quality['warning_count']}."
            ),
        },
        "grouped_split_validated": {
            "passed": bool(split_validation and split_validation["valid"]),
            "detail": "A split manifest for the adjudicated dataset must pass leakage and hash validation." if not split_validation else f"Valid={split_validation['valid']}; errors={split_validation['error_count']}.",
        },
    }
    inputs = {"candidate": _evidence(candidate_path), "reviewer_a": _evidence(reviewer_a_path), "reviewer_b": _evidence(reviewer_b_path), "guide": _evidence(guide_path)}
    if adjudicated_path and Path(adjudicated_path).is_file():
        inputs["adjudicated"] = _evidence(adjudicated_path)
    if split_manifest_path and Path(split_manifest_path).is_file():
        inputs["split_manifest"] = _evidence(split_manifest_path)
    ready = all(gate["passed"] for gate in gates.values())
    return {
        "schema_version": 1,
        "phase": "phase_3_independent_evaluation",
        "status": "ready_for_prediction_and_comparison" if ready else "blocked_on_review_or_adjudication",
        "evaluation_ready": ready,
        "annotation_guide_version": guide["version"],
        "input_files": inputs,
        "pilot_status": pilot,
        "agreement": agreement,
        "agreement_error": agreement_error,
        "same_ai_agent_two_pass": same_ai_agent_two_pass,
        "ai_passes_valid": ai_passes_valid,
        "adjudicated_quality": adjudication_quality,
        "split_validation": split_validation,
        "gates": gates,
        "limitations": [
            "This readiness report does not establish linguistic correctness or population representativeness.",
            "The current Phase 2 ML artifact was trained on a small, single-review pilot and is not a credible final comparator without an expanded development protocol.",
            "A category absent from the test partition has no meaningful category-specific performance estimate.",
        ],
    }


def markdown_phase3_readiness_report(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 3 independent evaluation readiness",
        "",
        f"- Status: **{report['status']}**",
        f"- Evaluation ready: **{'yes' if report['evaluation_ready'] else 'no'}**",
        f"- Annotation guide: `{report['annotation_guide_version']}`",
        "",
        "## Gates",
        "",
        "| Gate | Result | Detail |",
        "|---|---|---|",
    ]
    for name, gate in report["gates"].items():
        lines.append(f"| `{name}` | {'passed' if gate['passed'] else 'open'} | {gate['detail']} |")
    lines += ["", "## Reviewer progress", "", "| Reviewer | Status | Reviewed | Needs review | Unreviewed |", "|---|---|---:|---:|---:|"]
    for name, reviewer in report["pilot_status"]["reviewers"].items():
        lines.append(f"| {name} | {reviewer['status']} | {reviewer['reviewed_words']} | {reviewer['needs_review_words']} | {reviewer['unreviewed_words']} |")
    lines += ["", "## Limitations", ""]
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.append("")
    return "\n".join(lines)
