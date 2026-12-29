"""Validation helpers for caller-supplied pronunciation evidence."""

from __future__ import annotations

from typing import Any


def validate_pronunciations(value: Any, *, record_id: str) -> list[dict[str, Any]] | None:
    """Validate source-backed pronunciation variants without inferring evidence."""
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError(f"{record_id}: pronunciations must be a list.")
    seen_ids: set[str] = set()
    for index, variant in enumerate(value, 1):
        label = f"{record_id}: pronunciation {index}"
        if not isinstance(variant, dict):
            raise ValueError(f"{label} must be an object.")
        variant_id = variant.get("id")
        if not isinstance(variant_id, str) or not variant_id.strip():
            raise ValueError(f"{label} needs a stable non-empty id.")
        if variant_id in seen_ids:
            raise ValueError(f"{record_id}: duplicate pronunciation id {variant_id!r}.")
        seen_ids.add(variant_id)
        for field in ("dialect", "variety"):
            if field in variant and (
                not isinstance(variant[field], str) or not variant[field].strip()
            ):
                raise ValueError(f"{label}: {field} must be a non-empty string when supplied.")
        if not any(isinstance(variant.get(field), str) and variant[field].strip() for field in ("dialect", "variety")):
            raise ValueError(f"{label} needs a dialect or variety.")
        system = variant.get("transcription_system")
        transcription = variant.get("transcription")
        if not isinstance(system, str) or not system.strip():
            raise ValueError(f"{label} needs transcription_system.")
        if not isinstance(transcription, str) or not transcription.strip():
            raise ValueError(f"{label} needs transcription.")
        if system.casefold() == "ipa" and ("?" in transcription or not (transcription.startswith("/") and transcription.endswith("/"))):
            raise ValueError(f"{label}: IPA transcription must be slash-delimited and contain no replacement '?'.")
        source_id = variant.get("source_id")
        source_version = variant.get("source_version")
        if not isinstance(source_id, str) or not source_id.strip() or not isinstance(source_version, str) or not source_version.strip():
            raise ValueError(f"{label} needs source_id and source_version.")
        count = variant.get("syllable_count")
        method = variant.get("syllable_count_method")
        if count is not None:
            if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                raise ValueError(f"{label}: syllable_count must be a positive integer.")
            if not isinstance(method, str) or not method.strip():
                raise ValueError(f"{label}: syllable_count_method is required with syllable_count.")
        elif method is not None and (not isinstance(method, str) or not method.strip()):
            raise ValueError(f"{label}: syllable_count_method must be a non-empty string when supplied.")
        breakdown = variant.get("syllable_breakdown")
        if breakdown is not None and (
            not isinstance(breakdown, list)
            or any(not isinstance(item, str) or not item.strip() for item in breakdown)
        ):
            raise ValueError(f"{label}: syllable_breakdown must be a list of non-empty strings.")
    return value
