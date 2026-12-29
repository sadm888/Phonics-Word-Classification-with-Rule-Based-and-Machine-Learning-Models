"""Locate the published prediction JSON Schema files."""

from __future__ import annotations

from pathlib import Path
import sysconfig
from typing import Literal


SchemaName = Literal["prediction-input-v1.schema.json", "prediction-v1.schema.json"]
_SCHEMA_NAMES = frozenset({"prediction-input-v1.schema.json", "prediction-v1.schema.json"})


def get_schema_path(name: SchemaName) -> Path:
    """Return a schema path from a source checkout or installed distribution.

    Raises ``ValueError`` for names outside the two published schema files and
    ``FileNotFoundError`` if the distribution is incomplete.
    """
    if name not in _SCHEMA_NAMES:
        raise ValueError(f"Unknown prediction schema: {name!r}.")
    source_root = Path(__file__).resolve().parent.parent
    candidates: list[Path] = []
    if (source_root / "pyproject.toml").is_file() and (source_root / "data" / "api_search_scope.md").is_file():
        candidates.append(source_root / "schemas" / name)
    candidates.append(
        Path(sysconfig.get_path("data")) / "share" / "giftolexia-phonics" / "schemas" / name
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Prediction schema {name!r} is missing from this installation.")
