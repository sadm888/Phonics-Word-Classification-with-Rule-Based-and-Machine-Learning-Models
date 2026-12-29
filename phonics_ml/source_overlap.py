"""Pairwise spelling overlap reports for source-specific candidate files."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .source_candidates import validate_source_candidate
from .registry import load_source_registry
from .splitting import _load_jsonl


def source_overlap_report(
    input_paths: list[str | Path],
    *,
    registry_path: str | Path,
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    if len(input_paths) < 2:
        raise ValueError("Provide at least two source-specific candidate files for overlap analysis.")

    registry = load_source_registry(registry_path)

    source_words: dict[str, set[str]] = {}
    file_records: list[dict[str, Any]] = []
    for path in input_paths:
        records = _load_jsonl(path)
        words: set[str] = set()
        source_ids: set[str] = set()
        for record in records:
            word, record_sources = validate_source_candidate(
                record, registry=registry, context=str(path)
            )
            source_ids.update(record_sources)
            words.add(word)
        if len(source_ids) != 1:
            raise ValueError(f"{path}: overlap analysis requires exactly one source_id per input file; found {sorted(source_ids)}.")
        source_id = next(iter(source_ids))
        if source_id in source_words:
            source_words[source_id].update(words)
        else:
            source_words[source_id] = words
        file_records.append({
            "file": str(path),
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            "row_count": len(records),
            "unique_word_count": len(words),
            "source_id": source_id,
        })

    if len(source_words) < 2:
        raise ValueError("At least two distinct source IDs are required for pairwise overlap analysis.")
    source_ids = sorted(source_words)
    pairwise: list[dict[str, Any]] = []
    overlap_words: list[dict[str, str]] = []
    for index, source_a in enumerate(source_ids):
        for source_b in source_ids[index + 1:]:
            words_a, words_b = source_words[source_a], source_words[source_b]
            shared = words_a & words_b
            union = words_a | words_b
            pairwise.append({
                "source_a": source_a,
                "source_a_name": registry[source_a].get("source_name", ""),
                "source_b": source_b,
                "source_b_name": registry[source_b].get("source_name", ""),
                "source_a_unique_word_count": len(words_a),
                "source_b_unique_word_count": len(words_b),
                "shared_word_count": len(shared),
                "a_only_word_count": len(words_a - words_b),
                "b_only_word_count": len(words_b - words_a),
                "jaccard_overlap": len(shared) / len(union) if union else 0.0,
                "overlap_percent_of_a": 100 * len(shared) / len(words_a) if words_a else 0.0,
                "overlap_percent_of_b": 100 * len(shared) / len(words_b) if words_b else 0.0,
            })
            overlap_words.extend(
                {"source_a": source_a, "source_b": source_b, "word": word}
                for word in sorted(shared)
            )

    report = {
        "schema_version": 1,
        "registry_path": str(registry_path),
        "source_count": len(source_words),
        "sources": [
            {
                "source_id": source_id,
                "source_name": registry[source_id].get("source_name", ""),
                "unique_word_count": len(source_words[source_id]),
            }
            for source_id in source_ids
        ],
        "files": file_records,
        "unique_words_across_sources": len(set().union(*source_words.values())) if source_words else 0,
        "pairwise": pairwise,
        "overlap_word_rows": len(overlap_words),
    }
    return report, overlap_words


def markdown_overlap_report(report: dict[str, Any]) -> str:
    lines = [
        "# Source vocabulary overlap report",
        "",
        f"- Sources compared: {report['source_count']}",
        f"- Unique normalized spellings across all sources: {report['unique_words_across_sources']}",
        f"- Shared-word rows in companion CSV: {report['overlap_word_rows']}",
        "",
        "| Source A | Source B | A words | B words | Shared | A only | B only | Jaccard | Overlap of A | Overlap of B |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for pair in report["pairwise"]:
        lines.append(
            f"| `{pair['source_a']}` | `{pair['source_b']}` | {pair['source_a_unique_word_count']} | "
            f"{pair['source_b_unique_word_count']} | {pair['shared_word_count']} | {pair['a_only_word_count']} | "
            f"{pair['b_only_word_count']} | {pair['jaccard_overlap']:.4f} | "
            f"{pair['overlap_percent_of_a']:.1f}% | {pair['overlap_percent_of_b']:.1f}% |"
        )
    lines.append("")
    return "\n".join(lines)
