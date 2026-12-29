"""Shared normalization for one-word English prediction inputs."""

from __future__ import annotations

import re
from typing import Any


def normalize_word(value: Any) -> str:
    """Trim and case-fold a single ASCII English word; reject other input."""
    if not isinstance(value, str):
        raise ValueError(f"Expected one English word as text, got {type(value).__name__}.")
    raw_word = value.strip()
    if not re.fullmatch(r"[A-Za-z]+", raw_word):
        raise ValueError(f"Expected one English alphabetic word, got {value!r}.")
    return raw_word.casefold()


def normalize_word_id(record: dict[str, Any], fallback: str) -> str:
    """Resolve the supported ID aliases to a trimmed string identifier."""
    normalized: dict[str, str] = {}
    for field in ("word_id", "id"):
        if field not in record:
            continue
        value = record[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string when supplied.")
        normalized[field] = value.strip()
    return normalized.get("word_id") or normalized.get("id") or fallback
