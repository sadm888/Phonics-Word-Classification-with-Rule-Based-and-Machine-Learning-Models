"""Strict loader for the project source registry."""

from __future__ import annotations

import csv
from pathlib import Path


REQUIRED_REGISTRY_COLUMNS = {"source_id", "source_name", "source_url", "license_or_terms"}


def load_source_registry(path: str | Path) -> dict[str, dict[str, str]]:
    """Load registry rows and reject ambiguous IDs or incomplete provenance."""
    registry: dict[str, dict[str, str]] = {}
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fieldnames = reader.fieldnames or []
        if any(not name.strip() for name in fieldnames):
            raise ValueError(f"Source registry {path} contains a blank column name.")
        if len(fieldnames) != len(set(fieldnames)):
            raise ValueError(f"Source registry {path} contains duplicate column names.")
        fields = set(fieldnames)
        missing_columns = REQUIRED_REGISTRY_COLUMNS - fields
        if missing_columns:
            raise ValueError(f"Source registry {path} is missing columns: {sorted(missing_columns)}.")
        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Source registry row {row_number} has more fields than the header.")
            entry = {key: str(value or "").strip() for key, value in row.items() if key is not None}
            source_id = entry.get("source_id", "")
            if not source_id:
                raise ValueError(f"Source registry row {row_number} has no source_id.")
            if source_id in registry:
                raise ValueError(f"Source registry row {row_number} duplicates source_id {source_id!r}.")
            for field in ("source_name", "source_url", "license_or_terms"):
                if not entry.get(field):
                    raise ValueError(f"Source registry row {row_number} has no {field} for {source_id!r}.")
            registry[source_id] = entry
    if not registry:
        raise ValueError(f"Source registry {path} contains no source rows.")
    return registry
