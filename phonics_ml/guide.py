"""Read version and hash evidence for the active annotation guide."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import Any


def annotation_guide_evidence(path: str | Path) -> dict[str, Any]:
    guide_path = Path(path)
    raw = guide_path.read_bytes()
    content = raw.decode("utf-8-sig")
    match = re.search(r"^\*\*Version:\*\*\s*(.+?)\s*$", content, re.MULTILINE)
    return {
        "path": str(path),
        "version": match.group(1) if match else "unknown",
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
