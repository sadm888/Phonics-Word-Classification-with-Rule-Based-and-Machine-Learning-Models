"""Schema-driven import of local vocabulary source files into candidate JSONL."""

from __future__ import annotations

import csv
import hashlib
import json
import unicodedata
from pathlib import Path
from typing import Any

from .source_manifest import verify_source_manifest
from .registry import load_source_registry


def _registry_entry(registry_path: str | Path, source_id: str) -> dict[str, str]:
    registry = load_source_registry(registry_path)
    if source_id in registry:
        return registry[source_id]
    raise ValueError(f"Source ID {source_id!r} is not present in {registry_path}.")


def _value_at_path(row: Any, field_path: str) -> Any:
    value = row
    for component in field_path.split(".") if field_path else []:
        if isinstance(value, dict):
            value = value.get(component)
        elif isinstance(value, list) and component.isdigit():
            index = int(component)
            value = value[index] if index < len(value) else None
        else:
            return None
    return value


def _read_rows(path: str | Path, file_format: str, records_path: str | None) -> list[Any]:
    source_path = Path(path)
    if file_format in {"csv", "tsv"}:
        delimiter = "," if file_format == "csv" else "\t"
        with source_path.open("r", encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream, delimiter=delimiter))
    if file_format == "txt":
        with source_path.open("r", encoding="utf-8-sig") as stream:
            return [line.rstrip("\r\n") for line in stream if line.strip()]
    if file_format == "jsonl":
        rows: list[Any] = []
        with source_path.open("r", encoding="utf-8-sig") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON on line {line_number} of {source_path}: {exc}") from exc
        return rows
    if file_format == "json":
        with source_path.open("r", encoding="utf-8-sig") as stream:
            payload = json.load(stream)
        rows = _value_at_path(payload, records_path) if records_path else payload
        if isinstance(rows, list):
            return rows
        if isinstance(rows, dict):
            return [rows]
        raise ValueError("JSON input must be a list or object; use --records-path for a nested list/object.")
    raise ValueError(f"Unsupported file format: {file_format!r}.")


def _normalize_english_word(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    raw = unicodedata.normalize("NFKC", str(value)).casefold().strip()
    if not raw or any(character.isspace() for character in raw):
        return None
    for index, character in enumerate(raw):
        if character in "'-":
            if index == 0 or index == len(raw) - 1 or not raw[index - 1].isalpha() or not raw[index + 1].isalpha():
                return None
        elif not character.isalpha():
            return None
    return raw


def _add_unique(target: list[dict[str, Any]], value: dict[str, Any]) -> None:
    signature = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if all(json.dumps(existing, ensure_ascii=False, sort_keys=True, separators=(",", ":")) != signature for existing in target):
        target.append(value)


def import_vocabulary_source(
    input_path: str | Path,
    *,
    file_format: str,
    source_id: str,
    registry_path: str | Path,
    manifest_path: str | Path,
    word_field: str = "word",
    records_path: str | None = None,
    grade_field: str | None = None,
    grade_system: str | None = None,
    include_grade_values: list[str] | None = None,
    learner_level_field: str | None = None,
    learner_level_system: str | None = None,
    frequency_field: str | None = None,
    frequency_measure: str | None = None,
    frequency_context_field: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Import one local source with explicit field mappings and provenance.

    Phonics labels are never imported by this function. Every output word starts
    with ``annotations: null`` and ``review_status: unreviewed``.
    """
    if grade_field and not grade_system:
        raise ValueError("--grade-system is required when --grade-field is used; keep source level systems explicit.")
    if include_grade_values and not grade_field:
        raise ValueError("--grade-field is required when --include-grade is used.")
    allowed_grades = {
        str(value).strip().casefold()
        for value in (include_grade_values or [])
        if str(value).strip()
    }
    if learner_level_field and not learner_level_system:
        raise ValueError("--learner-level-system is required when --learner-level-field is used.")
    if frequency_field and not frequency_measure:
        raise ValueError("--frequency-measure is required when --frequency-field is used.")
    if frequency_context_field and not frequency_field:
        raise ValueError("--frequency-field is required when --frequency-context-field is used.")

    registry_entry = _registry_entry(registry_path, source_id)
    manifest_report = verify_source_manifest(manifest_path, registry_path=registry_path)
    if manifest_report["failed_count"]:
        raise ValueError(f"Source manifest has {manifest_report['failed_count']} failed integrity checks; verify it before import.")
    with Path(manifest_path).open("r", encoding="utf-8-sig") as stream:
        manifest_payload = json.load(stream)
    manifest_entries = [manifest_payload] if isinstance(manifest_payload, dict) else manifest_payload
    input_resolved = Path(input_path).resolve()
    matching_entries = [
        entry for entry in manifest_entries
        if isinstance(entry, dict)
        and str(entry.get("source_id", "")).strip() == source_id
        and (Path(manifest_path).parent / str(entry.get("file_name", ""))).resolve() == input_resolved
    ]
    if not matching_entries:
        raise ValueError(f"Input file {input_path} is not listed for source_id {source_id!r} in {manifest_path}.")
    acquisition_entry = matching_entries[0]
    source_ref = {
        "source_id": source_id,
        "source_name": registry_entry.get("source_name", ""),
        "version_or_revision": registry_entry.get("version_or_revision", ""),
        "artifact_id": acquisition_entry.get("artifact_id"),
        "source_url": acquisition_entry.get("source_url", ""),
        "artifact_version_or_revision": acquisition_entry.get("version_or_revision", ""),
        "artifact_sha256": acquisition_entry.get("sha256", ""),
        "artifact_bytes": acquisition_entry.get("bytes"),
        "license_or_terms": registry_entry.get("license_or_terms", ""),
    }
    rows = _read_rows(input_path, file_format, records_path)
    merged: dict[str, dict[str, Any]] = {}
    skipped_missing_word = 0
    skipped_invalid_word = 0
    skipped_grade_filter = 0
    metadata_value_counts = {"grade_placements": 0, "learner_levels": 0, "frequency_observations": 0}

    for row in rows:
        if allowed_grades:
            grade_value = _value_at_path(row, grade_field or "")
            if grade_value is None or str(grade_value).strip().casefold() not in allowed_grades:
                skipped_grade_filter += 1
                continue
        raw_word = row if file_format == "txt" or isinstance(row, str) else _value_at_path(row, word_field)
        if raw_word is None or (isinstance(raw_word, str) and not raw_word.strip()):
            skipped_missing_word += 1
            continue
        word = _normalize_english_word(raw_word)
        if word is None:
            skipped_invalid_word += 1
            continue
        if word not in merged:
            merged[word] = {
                "word_id": word,
                "word": word,
                "original_forms": [],
                "word_source_refs": [source_ref],
                "review_status": "unreviewed",
                "review_notes": [],
                "grade_placements": [],
                "learner_levels": [],
                "frequency_observations": [],
                "pronunciations": [],
                "annotations": None,
            }
        record = merged[word]
        original_form = str(raw_word).strip()
        if original_form not in record["original_forms"]:
            record["original_forms"].append(original_form)

        if grade_field:
            value = _value_at_path(row, grade_field)
            if value is not None and str(value).strip():
                placement = {
                    "source_id": source_id,
                    "source": source_id,
                    "grade": str(value).strip(),
                    "grade_system": grade_system,
                }
                before = len(record["grade_placements"])
                _add_unique(record["grade_placements"], placement)
                metadata_value_counts["grade_placements"] += len(record["grade_placements"]) - before
        if learner_level_field:
            value = _value_at_path(row, learner_level_field)
            if value is not None and str(value).strip():
                level = {"source_id": source_id, "system": learner_level_system, "level": str(value).strip()}
                before = len(record["learner_levels"])
                _add_unique(record["learner_levels"], level)
                metadata_value_counts["learner_levels"] += len(record["learner_levels"]) - before
        if frequency_field:
            value = _value_at_path(row, frequency_field)
            if value is not None and str(value).strip():
                observation = {"source_id": source_id, "measure": frequency_measure, "value": str(value).strip()}
                if frequency_context_field:
                    context = _value_at_path(row, frequency_context_field)
                    if context is not None and str(context).strip():
                        observation["context"] = str(context).strip()
                before = len(record["frequency_observations"])
                _add_unique(record["frequency_observations"], observation)
                metadata_value_counts["frequency_observations"] += len(record["frequency_observations"]) - before

    if not merged:
        raise ValueError("No valid single English words were imported; check the format and field mappings.")
    output = [merged[word] for word in sorted(merged)]
    input_bytes = Path(input_path).read_bytes()
    report = {
        "schema_version": 1,
        "source_id": source_id,
        "source_name": source_ref["source_name"],
        "input_file": str(input_path),
        "input_sha256": hashlib.sha256(input_bytes).hexdigest(),
        "acquisition_manifest": str(manifest_path),
        "acquisition_manifest_sha256": hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest(),
        "source_registry": str(registry_path),
        "source_registry_sha256": hashlib.sha256(Path(registry_path).read_bytes()).hexdigest(),
        "acquisition_artifact_id": acquisition_entry.get("artifact_id"),
        "acquisition_artifact_url": acquisition_entry.get("source_url"),
        "acquisition_artifact_sha256": acquisition_entry.get("sha256"),
        "acquisition_artifact_bytes": acquisition_entry.get("bytes"),
        "input_format": file_format,
        "records_path": records_path,
        "field_mapping": {
            "word": word_field,
            "grade": grade_field,
            "grade_system": grade_system,
            "include_grade_values": sorted(allowed_grades),
            "learner_level": learner_level_field,
            "learner_level_system": learner_level_system,
            "frequency": frequency_field,
            "frequency_measure": frequency_measure,
            "frequency_context": frequency_context_field,
        },
        "source_registry_entry": registry_entry,
        "input_row_count": len(rows),
        "unique_word_count": len(output),
        "duplicate_normalized_rows_merged": len(rows) - skipped_missing_word - skipped_invalid_word - skipped_grade_filter - len(output),
        "skipped_missing_word_count": skipped_missing_word,
        "skipped_invalid_or_non_single_word_count": skipped_invalid_word,
        "skipped_grade_filter_count": skipped_grade_filter,
        "metadata_values_imported": metadata_value_counts,
        "labels_imported": False,
        "notes": [
            "Source files are not modified.",
            "Every output record is an unreviewed candidate; this importer does not import phonics labels.",
            "Grade, learner-level, and frequency values remain source-specific and are not converted into one another.",
        ],
    }
    return output, report
