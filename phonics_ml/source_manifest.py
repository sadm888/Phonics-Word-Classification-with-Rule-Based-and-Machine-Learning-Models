"""Verify a local source acquisition manifest without network access."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .registry import load_source_registry


def verify_source_manifest(
    manifest_path: str | Path,
    *,
    registry_path: str | Path | None = None,
) -> dict[str, Any]:
    manifest_file = Path(manifest_path)
    raw_directory = manifest_file.parent.resolve()
    with manifest_file.open("r", encoding="utf-8-sig") as stream:
        payload = json.load(stream)
    if isinstance(payload, dict):
        entries = [payload]
    elif isinstance(payload, list):
        entries = payload
    else:
        raise ValueError("Source manifest must be a JSON object or array of objects.")

    known_source_ids: set[str] | None = None
    known_source_urls: dict[str, set[str]] | None = None
    if registry_path is not None:
        registry = load_source_registry(registry_path)
        known_source_ids = set(registry)
        known_source_urls = {
            source_id: {url.strip() for url in entry["source_url"].split(";") if url.strip()}
            for source_id, entry in registry.items()
        }

    seen_names: set[str] = set()
    seen_artifacts: set[tuple[str, str]] = set()
    checks: list[dict[str, Any]] = []
    manifest_errors: list[str] = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            checks.append({"entry_index": index, "ok": False, "error": "manifest entry is not an object"})
            continue
        file_name = str(entry.get("file_name", "")).strip()
        source_id = str(entry.get("source_id", "")).strip()
        artifact_id = str(entry.get("artifact_id", "")).strip()
        expected_hash = str(entry.get("sha256", "")).casefold().strip()
        item: dict[str, Any] = {
            "entry_index": index,
            "file_name": file_name or None,
            "source_id": entry.get("source_id"),
            "ok": True,
            "errors": [],
        }
        if not file_name:
            item["errors"].append("missing file_name")
        elif file_name in seen_names:
            item["errors"].append("duplicate file_name in manifest")
        else:
            seen_names.add(file_name)
        if not artifact_id:
            item["errors"].append("missing artifact_id")
        else:
            artifact_key = (source_id, artifact_id)
            if artifact_key in seen_artifacts:
                item["errors"].append("duplicate source_id/artifact_id in manifest")
            seen_artifacts.add(artifact_key)
        if not str(entry.get("version_or_revision", "")).strip():
            item["errors"].append("missing version_or_revision")
        if len(expected_hash) != 64 or any(character not in "0123456789abcdef" for character in expected_hash):
            item["errors"].append("sha256 must be 64 lowercase/uppercase hexadecimal characters")
        expected_size: int | None = None
        if entry.get("bytes") is None:
            item["errors"].append("missing bytes")
        else:
            try:
                expected_size = int(entry["bytes"])
            except (TypeError, ValueError):
                item["errors"].append("bytes must be an integer")
            else:
                if expected_size < 0:
                    item["errors"].append("bytes must be nonnegative")
        if known_source_ids is not None:
            if source_id not in known_source_ids:
                item["errors"].append(f"unknown source_id: {source_id!r}")
            source_url = str(entry.get("source_url", "")).strip()
            if not source_url:
                item["errors"].append("missing source_url")
            elif source_url not in (known_source_urls or {}).get(source_id, set()):
                item["errors"].append(f"source_url is not registered for source_id {source_id!r}")

        if file_name:
            target = (raw_directory / file_name).resolve()
            try:
                target.relative_to(raw_directory)
            except ValueError:
                item["errors"].append("file path escapes the raw source directory")
                target = None
            if target is not None:
                if not target.is_file():
                    item["errors"].append("file is missing")
                else:
                    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
                    actual_size = target.stat().st_size
                    item["actual_sha256"] = actual_hash
                    item["actual_bytes"] = actual_size
                    if expected_hash and actual_hash != expected_hash:
                        item["errors"].append("SHA-256 mismatch")
                    if expected_size is not None and expected_size != actual_size:
                        item["errors"].append("byte-size mismatch")
        item["ok"] = not item["errors"]
        checks.append(item)

    if not entries:
        manifest_errors.append("manifest contains no entries")
    failed = sum(not item["ok"] for item in checks) + len(manifest_errors)
    return {
        "manifest_path": str(manifest_file),
        "registry_path": str(registry_path) if registry_path is not None else None,
        "entry_count": len(entries),
        "verified_count": sum(bool(item["ok"]) for item in checks),
        "failed_count": failed,
        "manifest_errors": manifest_errors,
        "checks": checks,
        "network_accessed": False,
    }


def markdown_source_manifest_report(report: dict[str, Any]) -> str:
    lines = [
        "# Source manifest integrity report",
        "",
        f"- Manifest entries: {report['entry_count']}",
        f"- Verified: {report['verified_count']}",
        f"- Failed: {report['failed_count']}",
        "- Network accessed: no",
        "",
        "| File | Source ID | Result | Details |",
        "|---|---|---|---|",
    ]
    lines.extend(f"- Manifest error: {error}" for error in report.get("manifest_errors", []))
    for item in report["checks"]:
        details = "; ".join(item.get("errors", [])) or "hash and size match"
        lines.append(f"| `{item.get('file_name') or ''}` | `{item.get('source_id') or ''}` | {'OK' if item['ok'] else 'FAIL'} | {details} |")
    lines.append("")
    return "\n".join(lines)
