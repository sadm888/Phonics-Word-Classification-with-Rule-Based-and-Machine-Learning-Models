"""Merge unreviewed source candidate files without merging phonics labels."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .source_candidates import validate_source_candidate
from .registry import load_source_registry
from .splitting import _load_jsonl


MERGED_LIST_FIELDS = (
    "original_forms",
    "word_source_refs",
    "grade_placements",
    "learner_levels",
    "frequency_observations",
    "pronunciations",
    "candidate_input_refs",
)


def _key(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _merge_unique(target: list[Any], values: list[Any], *, field: str, source_path: str, record_id: str) -> None:
    for value in values:
        if field == "original_forms" and not isinstance(value, str):
            raise ValueError(f"{source_path}:{record_id}: original_forms entries must be strings.")
        if field != "original_forms" and not isinstance(value, (dict, str)):
            raise ValueError(f"{source_path}:{record_id}: {field} entries must be objects or source IDs.")
        signature = _key(value)
        if all(_key(existing) != signature for existing in target):
            target.append(value)


def merge_candidate_files(
    paths: list[str | Path],
    *,
    registry_path: str | Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Merge candidate JSONL files by normalized spelling, retaining provenance."""
    if not paths:
        raise ValueError("Provide at least one candidate JSONL input.")
    registry = load_source_registry(registry_path)
    merged: dict[str, dict[str, Any]] = {}
    input_counts: list[dict[str, Any]] = []

    for path in paths:
        records = _load_jsonl(path)
        file_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        input_counts.append({
            "file": str(path),
            "record_count": len(records),
            "sha256": file_hash,
        })
        for record in records:
            record_id = str(record.get("word_id") or record.get("id") or record.get("word") or "<missing>")
            word, source_ids = validate_source_candidate(
                record, registry=registry, context=str(path)
            )

            target = merged.setdefault(word, {
                "word_id": word,
                "word": word,
                "original_forms": [],
                "word_source_refs": [],
                "review_status": "unreviewed",
                "review_notes": [],
                "grade_placements": [],
                "learner_levels": [],
                "frequency_observations": [],
                "pronunciations": [],
                "candidate_input_refs": [],
                "annotations": None,
            })
            input_ref = {
                "file": str(path),
                "file_sha256": file_hash,
                "input_word_id": record_id,
                "record_json_sha256": hashlib.sha256(
                    _key(record).encode("utf-8")
                ).hexdigest(),
                "source_ids": sorted(source_ids),
            }
            _merge_unique(
                target["candidate_input_refs"], [input_ref],
                field="candidate_input_refs", source_path=str(path), record_id=record_id,
            )
            original_forms = record.get("original_forms", [])
            _merge_unique(target["original_forms"], original_forms + [str(record["word"])], field="original_forms", source_path=str(path), record_id=record_id)
            for field in MERGED_LIST_FIELDS[1:]:
                values = record.get(field, [])
                if not isinstance(values, list):
                    raise ValueError(f"{path}:{record_id}: {field} must be a list.")
                _merge_unique(target[field], values, field=field, source_path=str(path), record_id=record_id)

    output = [merged[word] for word in sorted(merged)]
    conflicts: list[dict[str, Any]] = []
    for record in output:
        grades_by_source: dict[tuple[str, str], set[str]] = defaultdict(set)
        for placement in record["grade_placements"]:
            if isinstance(placement, dict):
                key = (str(placement.get("source_id") or placement.get("source") or ""), str(placement.get("grade_system") or ""))
                value = str(placement.get("grade") or placement.get("grade_band") or "")
                if value:
                    grades_by_source[key].add(value)
        for (source_id, grade_system), values in sorted(grades_by_source.items()):
            if len(values) > 1:
                conflicts.append({"word_id": record["word_id"], "field": "grade_placements", "source_id": source_id, "grade_system": grade_system, "values": sorted(values)})

        frequencies_by_source: dict[tuple[str, str, str], set[str]] = defaultdict(set)
        for observation in record["frequency_observations"]:
            if isinstance(observation, dict):
                key = (
                    str(observation.get("source_id") or ""),
                    str(observation.get("measure") or ""),
                    str(observation.get("context") or ""),
                )
                value = str(observation.get("value") or "")
                if value:
                    frequencies_by_source[key].add(value)
        for (source_id, measure, context), values in sorted(frequencies_by_source.items()):
            if len(values) > 1:
                conflicts.append({"word_id": record["word_id"], "field": "frequency_observations", "source_id": source_id, "measure": measure, "context": context or None, "values": sorted(values)})

    report = {
        "schema_version": 1,
        "input_files": input_counts,
        "registry_path": str(registry_path),
        "input_record_count": sum(item["record_count"] for item in input_counts),
        "unique_word_count": len(output),
        "duplicate_normalized_records_merged": sum(item["record_count"] for item in input_counts) - len(output),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "phonics_labels_merged": False,
        "notes": [
            "Only unreviewed/candidate records with annotations set to null are accepted.",
            "All source references, original forms, source-native levels, frequency observations, and pronunciation records are preserved as distinct entries.",
            "Conflicting values are reported; no source value is selected or discarded.",
        ],
    }
    return output, report
