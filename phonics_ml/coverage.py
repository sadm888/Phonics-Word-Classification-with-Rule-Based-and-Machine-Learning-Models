"""Source-backed vocabulary/level coverage for the blank pilot word pool."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .source_candidates import validate_source_candidate, validate_source_candidate_file
from .source_ingest import _normalize_english_word
from .registry import load_source_registry
from .splitting import _load_jsonl


def _source_id(reference: Any) -> str | None:
    if isinstance(reference, str):
        return reference
    if isinstance(reference, dict):
        value = reference.get("source_id") or reference.get("id")
        return str(value) if value else None
    return None


def pilot_source_coverage(
    pilot_path: str | Path,
    source_paths: list[str | Path],
    *,
    registry_path: str | Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if not source_paths:
        raise ValueError("Provide at least one imported or merged source candidate file.")
    registry = load_source_registry(registry_path)

    pilot_rows = _load_jsonl(pilot_path)
    pilot: dict[str, dict[str, Any]] = {}
    for record in pilot_rows:
        word = _normalize_english_word(record.get("word"))
        if word is None:
            raise ValueError(f"{pilot_path}: invalid pilot word {record.get('word')!r}.")
        if word in pilot:
            raise ValueError(f"{pilot_path}: duplicate normalized pilot word {word!r}.")
        pilot[word] = record

    source_records: dict[str, dict[str, dict[str, Any]]] = {}
    input_manifests: list[dict[str, Any]] = []
    input_source_ids: set[str] = set()
    for path in source_paths:
        rows = _load_jsonl(path)
        if not rows:
            raise ValueError(f"{path}: source candidate file is empty.")
        input_manifests.append({
            "file": str(path),
            "row_count": len(rows),
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        })
        for record in rows:
            word, source_ids = validate_source_candidate(
                record, registry=registry, context=str(path)
            )
            target = source_records.setdefault(word, {})
            for source_id in source_ids:
                input_source_ids.add(source_id)
                entry = target.setdefault(source_id, {
                    "source_id": source_id,
                    "source_name": registry[source_id].get("source_name", ""),
                    "grade_placements": [],
                    "learner_levels": [],
                    "frequency_observations": [],
                })
                for field in ("grade_placements", "learner_levels", "frequency_observations"):
                    values = record.get(field, [])
                    if not isinstance(values, list):
                        raise ValueError(f"{path}:{word}: {field} must be a list.")
                    for value in values:
                        if not isinstance(value, dict):
                            raise ValueError(f"{path}:{word}: {field} entries must be objects.")
                        value_source_id = _source_id(value)
                        if not value_source_id or value_source_id not in source_ids or value_source_id not in registry:
                            raise ValueError(f"{path}:{word}: {field} entry has an unregistered or unmatched source_id {value_source_id!r}.")
                        source_entry = target.setdefault(value_source_id, {
                            "source_id": value_source_id,
                            "source_name": registry[value_source_id].get("source_name", ""),
                            "grade_placements": [],
                            "learner_levels": [],
                            "frequency_observations": [],
                        })
                        if value not in source_entry[field]:
                            source_entry[field].append(value)

    coverage_counts: dict[str, int] = {source_id: 0 for source_id in input_source_ids}
    per_word: list[dict[str, Any]] = []
    uncovered: list[str] = []
    for word in sorted(pilot):
        source_details = source_records.get(word, {})
        source_ids = sorted(source_details)
        if not source_ids:
            uncovered.append(word)
        for source_id in source_ids:
            coverage_counts[source_id] = coverage_counts.get(source_id, 0) + 1
        per_word.append({
            "word_id": str(pilot[word].get("word_id") or pilot[word].get("id") or word),
            "word": word,
            "source_ids": source_ids,
            "source_names": [source_details[source_id]["source_name"] for source_id in source_ids],
            "grade_placements": [placement for source_id in source_ids for placement in source_details[source_id]["grade_placements"]],
            "learner_levels": [level for source_id in source_ids for level in source_details[source_id]["learner_levels"]],
            "frequency_observations": [observation for source_id in source_ids for observation in source_details[source_id]["frequency_observations"]],
        })

    report = {
        "schema_version": 1,
        "pilot_file": str(pilot_path),
        "pilot_sha256": hashlib.sha256(Path(pilot_path).read_bytes()).hexdigest(),
        "source_files": input_manifests,
        "registry_path": str(registry_path),
        "pilot_word_count": len(pilot),
        "words_found_in_any_source": len(pilot) - len(uncovered),
        "words_without_source_match": len(uncovered),
        "source_coverage_counts": {
            source_id: {
                "source_name": registry[source_id].get("source_name", ""),
                "pilot_words_found": count,
                "pilot_coverage_percent": 100 * count / len(pilot) if pilot else 0.0,
            }
            for source_id, count in sorted(coverage_counts.items())
        },
        "uncovered_words": uncovered,
        "grade_labels_remain_source_native": True,
        "per_word": per_word,
    }
    return report, per_word


def enrich_pilot_metadata(
    pilot_path: str | Path,
    source_path: str | Path,
    *,
    registry_path: str | Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Attach verified source metadata to pilot candidates without adding labels."""
    source_validation = validate_source_candidate_file(source_path, registry_path=registry_path)
    if source_validation["error_count"]:
        raise ValueError(
            f"Source candidate input has {source_validation['error_count']} validation errors; "
            "fix it before enriching the pilot."
        )
    pilot_rows = _load_jsonl(pilot_path)
    source_rows = _load_jsonl(source_path)
    source_by_word = {row["word"]: row for row in source_rows}
    if len(source_by_word) != len(source_rows):
        raise ValueError(f"{source_path}: merged source candidates must have unique normalized spellings.")
    seen: set[str] = set()
    fields = (
        "original_forms",
        "word_source_refs",
        "grade_placements",
        "learner_levels",
        "frequency_observations",
        "pronunciations",
        "candidate_input_refs",
    )
    enriched: list[dict[str, Any]] = []
    matched: list[str] = []
    unmatched: list[str] = []
    for record in pilot_rows:
        word = _normalize_english_word(record.get("word"))
        if word is None:
            raise ValueError(f"{pilot_path}: invalid pilot spelling {record.get('word')!r}.")
        if word in seen:
            raise ValueError(f"{pilot_path}: duplicate normalized pilot word {word!r}.")
        seen.add(word)
        source = source_by_word.get(word)
        result = dict(record)
        if source is None:
            unmatched.append(word)
        else:
            for field in fields:
                result[field] = source.get(field, [word] if field == "original_forms" else [])
            matched.append(word)
        # Source enrichment must never replace or generate annotation labels.
        result["annotations"] = record.get("annotations")
        enriched.append(result)
    report = {
        "schema_version": 1,
        "pilot_input_file": str(pilot_path),
        "pilot_input_sha256": hashlib.sha256(Path(pilot_path).read_bytes()).hexdigest(),
        "source_input_file": str(source_path),
        "source_input_sha256": source_validation["file_sha256"],
        "source_registry_file": str(registry_path),
        "source_registry_sha256": hashlib.sha256(Path(registry_path).read_bytes()).hexdigest(),
        "pilot_word_count": len(pilot_rows),
        "matched_word_count": len(matched),
        "unmatched_word_count": len(unmatched),
        "unmatched_words": unmatched,
        "metadata_fields_attached": list(fields),
        "phonics_labels_added": False,
    }
    return enriched, report


def markdown_coverage_report(report: dict[str, Any]) -> str:
    lines = [
        "# Pilot source coverage report",
        "",
        f"- Pilot words: {report['pilot_word_count']}",
        f"- Found in at least one source: {report['words_found_in_any_source']}",
        f"- No source match: {report['words_without_source_match']}",
        "- Grade and learner levels are retained as source-native values.",
        "",
        "| Source ID | Source | Pilot words found | Coverage |",
        "|---|---|---:|---:|",
    ]
    for source_id, item in report["source_coverage_counts"].items():
        lines.append(f"| `{source_id}` | {item['source_name']} | {item['pilot_words_found']} | {item['pilot_coverage_percent']:.1f}% |")
    lines.extend(["", "## Pilot words without a source match", ""])
    lines.extend(f"- `{word}`" for word in report["uncovered_words"])
    if not report["uncovered_words"]:
        lines.append("None.")
    lines.append("")
    return "\n".join(lines)
