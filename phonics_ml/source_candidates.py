"""Shared structural checks for normalized, unreviewed source candidates."""

from __future__ import annotations

from typing import Any
import hashlib
from pathlib import Path

from .registry import load_source_registry
from .splitting import _load_jsonl
from .source_ingest import _normalize_english_word


ALLOWED_CANDIDATE_STATES = {"", "unreviewed", "candidate"}
METADATA_FIELDS = {
    "grade_placements": (("grade_system",), ("grade", "grade_band")),
    "learner_levels": (("system", "level"), ()),
    "frequency_observations": (("measure", "value"), ()),
}


def _source_id(reference: Any) -> str | None:
    if isinstance(reference, str):
        return reference.strip() or None
    if isinstance(reference, dict):
        value = reference.get("source_id") or reference.get("id")
        return str(value).strip() if value is not None and str(value).strip() else None
    return None


def validate_source_candidate(
    record: dict[str, Any],
    *,
    registry: dict[str, dict[str, str]],
    context: str,
) -> tuple[str, set[str]]:
    """Validate one unreviewed candidate and return its spelling/source IDs."""
    record_id = str(record.get("word_id") or record.get("id") or record.get("word") or "<missing>")
    word = _normalize_english_word(record.get("word"))
    if word is None or word != record.get("word"):
        raise ValueError(f"{context}:{record_id}: word must be a normalized single English spelling.")

    statuses = {
        str(record.get(field)).strip().casefold()
        for field in ("review_status", "word_review_status", "verification_status")
        if record.get(field) is not None and str(record.get(field)).strip()
    }
    if len(statuses) > 1:
        raise ValueError(f"{context}:{record_id}: word-level review status fields conflict: {sorted(statuses)}.")
    status = next(iter(statuses), "")
    if status not in ALLOWED_CANDIDATE_STATES:
        raise ValueError(f"{context}:{record_id}: source candidate has disallowed review status {status!r}.")
    if "annotations" not in record or record["annotations"] is not None:
        raise ValueError(f"{context}:{record_id}: source candidate must contain annotations: null.")

    refs = record.get("word_source_refs")
    if not isinstance(refs, list) or not refs:
        raise ValueError(f"{context}:{record_id}: source candidate needs at least one word_source_ref.")
    source_ids: set[str] = set()
    for reference in refs:
        if not isinstance(reference, dict):
            raise ValueError(f"{context}:{record_id}: word source references must be objects with artifact provenance.")
        source_id = _source_id(reference)
        if not source_id:
            raise ValueError(f"{context}:{record_id}: malformed word source reference {reference!r}.")
        if source_id not in registry:
            raise ValueError(f"{context}:{record_id}: word source {source_id!r} is missing from the registry.")
        if not all(str(reference.get(field, "")).strip() for field in ("artifact_id", "source_url", "artifact_version_or_revision")):
            raise ValueError(f"{context}:{record_id}: word source {source_id!r} needs artifact ID, URL, and revision.")
        registered_urls = {url.strip() for url in registry[source_id].get("source_url", "").split(";") if url.strip()}
        if reference.get("source_url") not in registered_urls:
            raise ValueError(f"{context}:{record_id}: artifact URL for source {source_id!r} is not registered.")
        artifact_hash = str(reference.get("artifact_sha256", "")).casefold()
        if len(artifact_hash) != 64 or any(character not in "0123456789abcdef" for character in artifact_hash):
            raise ValueError(f"{context}:{record_id}: word source {source_id!r} needs a valid artifact SHA-256.")
        try:
            artifact_bytes = int(reference.get("artifact_bytes"))
        except (TypeError, ValueError):
            raise ValueError(f"{context}:{record_id}: word source {source_id!r} needs an integer artifact byte count.") from None
        if artifact_bytes < 0:
            raise ValueError(f"{context}:{record_id}: word source {source_id!r} artifact byte count must be nonnegative.")
        source_ids.add(source_id)

    originals = record.get("original_forms", [])
    if not isinstance(originals, list) or any(
        not isinstance(form, str) or not form.strip() or _normalize_english_word(form) != word
        for form in originals
    ):
        raise ValueError(f"{context}:{record_id}: original_forms must be strings that normalize to {word!r}.")

    for field, (required, one_of) in METADATA_FIELDS.items():
        values = record.get(field, [])
        if not isinstance(values, list):
            raise ValueError(f"{context}:{record_id}: {field} must be a list.")
        for value in values:
            if not isinstance(value, dict):
                raise ValueError(f"{context}:{record_id}: {field} entries must be objects.")
            metadata_source = _source_id(value)
            if not metadata_source or metadata_source not in source_ids:
                raise ValueError(f"{context}:{record_id}: {field} source must also appear in word_source_refs.")
            if any(not str(value.get(key, "")).strip() for key in required) or (
                one_of and not any(str(value.get(key, "")).strip() for key in one_of)
            ):
                raise ValueError(f"{context}:{record_id}: {field} entry needs fields {required} and one of {one_of}.")

    pronunciations = record.get("pronunciations", [])
    if not isinstance(pronunciations, list) or any(not isinstance(item, dict) for item in pronunciations):
        raise ValueError(f"{context}:{record_id}: pronunciations must be a list of objects.")
    input_refs = record.get("candidate_input_refs", [])
    if not isinstance(input_refs, list):
        raise ValueError(f"{context}:{record_id}: candidate_input_refs must be a list.")
    for input_ref in input_refs:
        if not isinstance(input_ref, dict):
            raise ValueError(f"{context}:{record_id}: candidate_input_refs entries must be objects.")
        for hash_field in ("file_sha256", "record_json_sha256"):
            value = str(input_ref.get(hash_field, "")).casefold()
            if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
                raise ValueError(f"{context}:{record_id}: candidate input {hash_field} must be a SHA-256 hex digest.")
        if not str(input_ref.get("file", "")).strip() or not str(input_ref.get("input_word_id", "")).strip():
            raise ValueError(f"{context}:{record_id}: candidate input reference needs file and input_word_id.")
        input_source_ids = input_ref.get("source_ids")
        if not isinstance(input_source_ids, list) or not input_source_ids:
            raise ValueError(f"{context}:{record_id}: candidate input reference needs source_ids.")
        if any(not isinstance(source_id, str) or source_id not in source_ids for source_id in input_source_ids):
            raise ValueError(f"{context}:{record_id}: candidate input source_ids must be cited by the word.")
    return word, source_ids


def validate_source_candidate_file(
    path: str | Path,
    *,
    registry_path: str | Path,
) -> dict[str, Any]:
    """Validate one imported candidate file and summarize its provenance."""
    registry = load_source_registry(registry_path)
    records = _load_jsonl(path)
    errors: list[dict[str, str]] = []
    word_counts: dict[str, int] = {}
    source_counts: dict[str, int] = {}
    for index, record in enumerate(records, start=1):
        try:
            word, source_ids = validate_source_candidate(
                record, registry=registry, context=f"{path}:row {index}"
            )
        except ValueError as exc:
            errors.append({"row": str(index), "message": str(exc)})
            continue
        word_counts[word] = word_counts.get(word, 0) + 1
        for source_id in source_ids:
            source_counts[source_id] = source_counts.get(source_id, 0) + 1
    duplicate_words = {word: count for word, count in sorted(word_counts.items()) if count > 1}
    return {
        "file": str(path),
        "file_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        "registry_file": str(registry_path),
        "record_count": len(records),
        "valid_record_count": sum(word_counts.values()),
        "unique_word_count": len(word_counts),
        "duplicate_normalized_words": duplicate_words,
        "duplicate_normalized_record_count": sum(count - 1 for count in duplicate_words.values()),
        "source_record_counts": dict(sorted(source_counts.items())),
        "error_count": len(errors),
        "errors": errors,
        "valid": not errors,
    }
