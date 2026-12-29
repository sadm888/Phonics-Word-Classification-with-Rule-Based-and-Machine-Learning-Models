"""Disk-backed catalog search and prefix autocomplete for Phase 5."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sqlite3
import tempfile
from typing import Any
import os

from .contracts import CATEGORY_IDS
from .normalization import normalize_word
from .registry import load_source_registry
from .rule_based import analyze_record
from .source_candidates import validate_source_candidate
from .source_ingest import _normalize_english_word


SEARCH_INDEX_SCHEMA_VERSION = 6
MAX_SUGGESTIONS = 100
MAX_SEARCH_RESULTS = 100
_CATALOG_FIELDS = (
    "word_id",
    "original_forms",
    "word_source_refs",
    "grade_placements",
    "learner_levels",
    "frequency_observations",
)


def _sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _code_sha256(names: tuple[str, ...]) -> str:
    digest = hashlib.sha256()
    for name in names:
        path = Path(__file__).with_name(name)
        digest.update(name.encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _rule_engine_sha256() -> str:
    return _code_sha256(("contracts.py", "normalization.py", "pronunciation.py", "rule_based.py"))


def _index_builder_sha256() -> str:
    return _code_sha256(("registry.py", "source_candidates.py", "source_ingest.py", "search.py"))


def _manifest_path(index_path: str | Path) -> Path:
    return Path(index_path).with_suffix(Path(index_path).suffix + ".manifest.json")


def _rule_annotations(connection: sqlite3.Connection, word: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT annotation_json FROM rule_candidates "
        "WHERE word = ? ORDER BY category, matched_pattern, annotation_json",
        (word,),
    )
    return [json.loads(row[0]) for row in rows]


def _candidate_categories(annotations: list[dict[str, Any]]) -> list[str]:
    found = {annotation.get("category") for annotation in annotations}
    return [category for category in CATEGORY_IDS if category in found]


def _normalize_catalog_word(value: Any) -> str:
    normalized = _normalize_english_word(value)
    if normalized is None:
        raise ValueError("Expected one normalized English catalog spelling.")
    return normalized


def _normalize_catalog_prefix(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Expected an English spelling prefix as text.")
    normalized = _normalize_english_word(value)
    if normalized is not None:
        return normalized
    trimmed = value.strip()
    if trimmed and trimmed[-1] in "'-":
        base = _normalize_english_word(trimmed[:-1])
        if base is not None:
            return base + trimmed[-1]
    raise ValueError("Expected one English spelling prefix without spaces or unsupported punctuation.")


def _prefix_upper_bound(prefix: str) -> str | None:
    characters = list(prefix)
    for index in range(len(characters) - 1, -1, -1):
        codepoint = ord(characters[index])
        if codepoint >= 0x10FFFF:
            continue
        next_codepoint = codepoint + 1
        if 0xD800 <= next_codepoint <= 0xDFFF:
            next_codepoint = 0xE000
        return "".join(characters[:index]) + chr(next_codepoint)
    return None


def _read_index_metadata(connection: sqlite3.Connection) -> dict[str, str]:
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != SEARCH_INDEX_SCHEMA_VERSION:
            raise ValueError(
                f"Search index schema version {version} is unsupported; expected {SEARCH_INDEX_SCHEMA_VERSION}."
            )
        return dict(connection.execute("SELECT key, value FROM index_metadata"))
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"File is not a readable Phase 5 search index: {exc}") from exc


def _connect_readonly(index_path: str | Path) -> sqlite3.Connection:
    path = Path(index_path)
    if not path.is_file():
        raise FileNotFoundError(f"Search index does not exist: {path}")
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(str(path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
    except sqlite3.DatabaseError as exc:
        if connection is not None:
            connection.close()
        raise ValueError(f"Could not open search index {path}: {exc}") from exc
    assert connection is not None
    return connection


def build_search_index(
    catalog_path: str | Path,
    registry_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    """Stream an unreviewed source-candidate catalog into a SQLite trie index.

    Catalog rows outside Phase 4's single ASCII-word input contract are counted
    and retained with ``analysis_supported=False``. The index keeps source and
    curriculum metadata but never imports annotations as search labels.
    """
    catalog = Path(catalog_path)
    registry_file = Path(registry_path)
    target = Path(output_path)
    if not catalog.is_file():
        raise FileNotFoundError(f"Candidate catalog does not exist: {catalog}")
    if not registry_file.is_file():
        raise FileNotFoundError(f"Source registry does not exist: {registry_file}")
    if target.resolve() in {catalog.resolve(), registry_file.resolve()}:
        raise ValueError("Search index output must not overwrite the candidate catalog or source registry.")

    registry = load_source_registry(registry_file)
    registry_sha256 = _sha256_file(registry_file)
    target.parent.mkdir(parents=True, exist_ok=True)
    db_temp_handle = tempfile.NamedTemporaryFile(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent, delete=False
    )
    db_temp = Path(db_temp_handle.name)
    db_temp_handle.close()
    manifest_target = _manifest_path(target)
    manifest_temp = manifest_target.with_name(f".{manifest_target.name}.tmp")
    input_digest = hashlib.sha256()
    input_rows = 0
    indexed_words = 0
    analysis_unsupported_words = 0
    frequency_observations_indexed = 0
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(str(db_temp))
        connection.execute("PRAGMA journal_mode = OFF")
        connection.execute("PRAGMA synchronous = OFF")
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE words (
                word TEXT PRIMARY KEY,
                metadata_json TEXT NOT NULL,
                analysis_supported INTEGER NOT NULL CHECK (analysis_supported IN (0, 1))
            );
            CREATE TABLE word_sources (
                word TEXT NOT NULL REFERENCES words(word),
                source_id TEXT NOT NULL,
                PRIMARY KEY(word, source_id)
            );
            CREATE INDEX word_sources_source_word_idx ON word_sources(source_id, word);
            CREATE TABLE grade_placements (
                word TEXT NOT NULL REFERENCES words(word),
                source_id TEXT NOT NULL,
                grade_system TEXT NOT NULL,
                grade_value TEXT NOT NULL,
                details_json TEXT NOT NULL
            );
            CREATE INDEX grade_placements_filter_idx
                ON grade_placements(source_id, grade_system, grade_value, word);
            CREATE TABLE learner_levels (
                word TEXT NOT NULL REFERENCES words(word),
                source_id TEXT NOT NULL,
                level_system TEXT NOT NULL,
                level_value TEXT NOT NULL,
                details_json TEXT NOT NULL
            );
            CREATE INDEX learner_levels_filter_idx
                ON learner_levels(source_id, level_system, level_value, word);
            CREATE TABLE frequency_observations (
                word TEXT NOT NULL REFERENCES words(word),
                source_id TEXT NOT NULL,
                measure TEXT NOT NULL,
                context TEXT,
                value_text TEXT NOT NULL,
                numeric_value REAL
            );
            CREATE INDEX frequency_observations_filter_idx
                ON frequency_observations(source_id, measure, context, numeric_value, word);
            CREATE INDEX frequency_observations_range_idx
                ON frequency_observations(source_id, measure, numeric_value, word);
            CREATE INDEX frequency_observations_word_filter_idx
                ON frequency_observations(word, source_id, measure, context, numeric_value);
            CREATE TABLE rule_candidates (
                word TEXT NOT NULL REFERENCES words(word),
                category TEXT NOT NULL,
                matched_pattern TEXT NOT NULL,
                annotation_json TEXT NOT NULL,
                PRIMARY KEY(word, category, matched_pattern, annotation_json)
            );
            CREATE INDEX rule_candidates_category_word_idx ON rule_candidates(category, word);
            CREATE INDEX rule_candidates_pattern_word_idx ON rule_candidates(matched_pattern, word);
            CREATE TABLE trie_nodes (
                node_id INTEGER PRIMARY KEY,
                parent_id INTEGER REFERENCES trie_nodes(node_id),
                character TEXT NOT NULL,
                terminal INTEGER NOT NULL DEFAULT 0,
                UNIQUE(parent_id, character)
            );
            CREATE INDEX trie_nodes_parent_character_idx
                ON trie_nodes(parent_id, character);
            CREATE INDEX trie_nodes_terminal_idx ON trie_nodes(terminal, node_id);
            CREATE TABLE index_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            INSERT INTO trie_nodes(node_id, parent_id, character, terminal)
                VALUES (1, NULL, '', 0);
            """
        )
        connection.execute(f"PRAGMA user_version = {SEARCH_INDEX_SCHEMA_VERSION}")

        with catalog.open("rb") as stream:
            for line_number, raw_line in enumerate(stream, start=1):
                input_digest.update(raw_line)
                if not raw_line.strip():
                    continue
                input_rows += 1
                try:
                    record = json.loads(raw_line)
                except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                    raise ValueError(f"{catalog}:row {line_number}: invalid UTF-8 JSON: {exc}") from exc
                if not isinstance(record, dict):
                    raise ValueError(f"{catalog}:row {line_number}: candidate record must be an object.")
                word, source_ids = validate_source_candidate(
                    record, registry=registry, context=f"{catalog}:row {line_number}"
                )
                normalized_word = _normalize_catalog_word(word)
                if normalized_word != word:
                    raise ValueError(
                        f"{catalog}:row {line_number}: candidate word {word!r} is not normalized."
                    )
                word_id = record.get("word_id")
                if not isinstance(word_id, str) or not word_id.strip():
                    raise ValueError(f"{catalog}:row {line_number}: candidate record needs a stable non-empty word_id.")
                try:
                    normalize_word(word)
                    analysis_supported = True
                except ValueError:
                    analysis_supported = False
                    analysis_unsupported_words += 1

                metadata = {field: record.get(field, []) for field in _CATALOG_FIELDS}
                metadata_json = json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                try:
                    connection.execute(
                        "INSERT INTO words(word, metadata_json, analysis_supported) VALUES (?, ?, ?)",
                        (word, metadata_json, int(analysis_supported)),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError(f"{catalog}:row {line_number}: duplicate normalized word {word!r}.") from exc

                connection.executemany(
                    "INSERT INTO word_sources(word, source_id) VALUES (?, ?)",
                    [(word, source_id) for source_id in sorted(source_ids)],
                )
                for placement in record.get("grade_placements", []):
                    grade_value = placement.get("grade")
                    if grade_value is None or not str(grade_value).strip():
                        grade_value = placement.get("grade_band")
                    connection.execute(
                        "INSERT INTO grade_placements(word, source_id, grade_system, grade_value, details_json) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            word,
                            str(placement.get("source_id") or placement.get("id")),
                            str(placement.get("grade_system", "")).strip(),
                            str(grade_value).strip(),
                            json.dumps(placement, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                        ),
                    )
                for level in record.get("learner_levels", []):
                    connection.execute(
                        "INSERT INTO learner_levels(word, source_id, level_system, level_value, details_json) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            word,
                            str(level.get("source_id") or level.get("id")),
                            str(level.get("system", "")).strip(),
                            str(level.get("level", "")).strip(),
                            json.dumps(level, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                        ),
                    )
                for observation in record.get("frequency_observations", []):
                    if not isinstance(observation, dict):
                        raise ValueError(f"{catalog}:row {line_number}: frequency observation must be an object.")
                    frequency_source = observation.get("source_id") or observation.get("id")
                    measure = observation.get("measure")
                    value = observation.get("value")
                    if not isinstance(frequency_source, str) or not frequency_source.strip():
                        raise ValueError(f"{catalog}:row {line_number}: frequency observation needs a source ID.")
                    if not isinstance(measure, str) or not measure.strip():
                        raise ValueError(f"{catalog}:row {line_number}: frequency observation needs a measure.")
                    if value is None or isinstance(value, bool) or not str(value).strip():
                        raise ValueError(f"{catalog}:row {line_number}: frequency observation needs a value.")
                    value_text = str(value).strip()
                    numeric_value: float | None
                    try:
                        parsed_value = float(value_text)
                    except ValueError:
                        numeric_value = None
                    else:
                        numeric_value = parsed_value if math.isfinite(parsed_value) else None
                    context = observation.get("context")
                    context_text = str(context).strip() if context is not None and str(context).strip() else None
                    connection.execute(
                        "INSERT INTO frequency_observations(word, source_id, measure, context, value_text, numeric_value) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (word, frequency_source.strip(), measure.strip(), context_text, value_text, numeric_value),
                    )
                    frequency_observations_indexed += 1

                prediction = analyze_record({"word": word}) if analysis_supported else {"annotations": []}
                connection.executemany(
                    "INSERT INTO rule_candidates(word, category, matched_pattern, annotation_json) "
                    "VALUES (?, ?, ?, ?)",
                    [
                        (
                            word,
                            annotation["category"],
                            annotation["matched_pattern"],
                            json.dumps(annotation, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                        )
                        for annotation in prediction["annotations"]
                    ],
                )

                parent_node_id = 1
                for character in word:
                    connection.execute(
                        "INSERT OR IGNORE INTO trie_nodes(parent_id, character, terminal) VALUES (?, ?, 0)",
                        (parent_node_id, character),
                    )
                    row = connection.execute(
                        "SELECT node_id FROM trie_nodes WHERE parent_id = ? AND character = ?",
                        (parent_node_id, character),
                    ).fetchone()
                    if row is None:
                        raise ValueError(f"Could not build trie node for {word!r}.")
                    parent_node_id = row[0]
                connection.execute("UPDATE trie_nodes SET terminal = 1 WHERE node_id = ?", (parent_node_id,))
                indexed_words += 1

        catalog_sha256 = input_digest.hexdigest()
        manifest: dict[str, Any] = {
            "search_index_schema_version": SEARCH_INDEX_SCHEMA_VERSION,
            "catalog_path": str(catalog),
            "catalog_sha256": catalog_sha256,
            "source_registry_path": str(registry_file),
            "source_registry_sha256": registry_sha256,
            "rule_engine_sha256": _rule_engine_sha256(),
            "index_builder_sha256": _index_builder_sha256(),
            "input_record_count": input_rows,
            "indexed_word_count": indexed_words,
            "analysis_unsupported_word_count": analysis_unsupported_words,
            "frequency_observation_count": frequency_observations_indexed,
        }
        connection.executemany(
            "INSERT INTO index_metadata(key, value) VALUES (?, ?)",
            [(key, json.dumps(value, ensure_ascii=False, sort_keys=True)) for key, value in manifest.items()],
        )
        connection.commit()
        connection.close()
        connection = None

        manifest["index_sha256"] = _sha256_file(db_temp)
        manifest_temp.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(db_temp, target)
        os.replace(manifest_temp, manifest_target)
        return {**manifest, "index_path": str(target), "manifest_path": str(manifest_target)}
    except sqlite3.DatabaseError as exc:
        if connection is not None:
            connection.close()
        for temporary in (db_temp, manifest_temp):
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        raise ValueError(f"Could not build search index {target}: {exc}") from exc
    except Exception:
        if connection is not None:
            connection.close()
        for temporary in (db_temp, manifest_temp):
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def verify_search_index(
    index_path: str | Path,
    catalog_path: str | Path,
    registry_path: str | Path,
) -> dict[str, Any]:
    """Compare index source hashes with the current catalog and registry files."""
    catalog = Path(catalog_path)
    registry_file = Path(registry_path)
    if not catalog.is_file():
        raise FileNotFoundError(f"Candidate catalog does not exist: {catalog}")
    if not registry_file.is_file():
        raise FileNotFoundError(f"Source registry does not exist: {registry_file}")
    connection = _connect_readonly(index_path)
    try:
        metadata = _read_index_metadata(connection)
        word_count = connection.execute("SELECT COUNT(*) FROM words").fetchone()[0]
        analysis_unsupported_count = connection.execute(
            "SELECT COUNT(*) FROM words WHERE analysis_supported = 0"
        ).fetchone()[0]
        frequency_observation_count = connection.execute(
            "SELECT COUNT(*) FROM frequency_observations"
        ).fetchone()[0]
        trie_terminal_count = connection.execute(
            "SELECT COUNT(*) FROM trie_nodes WHERE terminal = 1"
        ).fetchone()[0]
        trie_root_count = connection.execute(
            "SELECT COUNT(*) FROM trie_nodes WHERE parent_id IS NULL AND character = ''"
        ).fetchone()[0]
        quick_check_rows = [row[0] for row in connection.execute("PRAGMA quick_check")]
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Search index integrity check failed: {exc}") from exc
    finally:
        connection.close()
    expected_catalog_hash = json.loads(metadata.get("catalog_sha256", "null"))
    expected_registry_hash = json.loads(metadata.get("source_registry_sha256", "null"))
    expected_rule_hash = json.loads(metadata.get("rule_engine_sha256", "null"))
    expected_builder_hash = json.loads(metadata.get("index_builder_sha256", "null"))
    manifest_path = _manifest_path(index_path)
    if not manifest_path.is_file():
        raise ValueError(f"Search index sidecar manifest is missing: {manifest_path}")
    try:
        sidecar = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Search index sidecar manifest is unreadable: {exc}") from exc
    if not isinstance(sidecar, dict):
        raise ValueError(f"Search index sidecar manifest must be an object: {manifest_path}")
    index_manifest = {key: json.loads(value) for key, value in metadata.items()}
    manifest_keys = (
        "search_index_schema_version", "catalog_sha256", "source_registry_sha256",
        "rule_engine_sha256", "index_builder_sha256", "input_record_count", "indexed_word_count",
        "analysis_unsupported_word_count", "frequency_observation_count",
    )
    manifest_matches = all(sidecar.get(key) == index_manifest.get(key) for key in manifest_keys)
    actual_catalog_hash = _sha256_file(catalog)
    actual_registry_hash = _sha256_file(registry_file)
    actual_rule_hash = _rule_engine_sha256()
    actual_builder_hash = _index_builder_sha256()
    actual_index_hash = _sha256_file(index_path)
    expected_word_count = json.loads(metadata.get("indexed_word_count", "null"))
    expected_unsupported_count = json.loads(metadata.get("analysis_unsupported_word_count", "null"))
    expected_frequency_count = json.loads(metadata.get("frequency_observation_count", "null"))
    catalog_matches = expected_catalog_hash == actual_catalog_hash
    registry_matches = expected_registry_hash == actual_registry_hash
    rule_engine_matches = expected_rule_hash == actual_rule_hash
    index_builder_matches = expected_builder_hash == actual_builder_hash
    index_matches = sidecar.get("index_sha256") == actual_index_hash
    word_count_matches = word_count == expected_word_count
    analysis_unsupported_count_matches = analysis_unsupported_count == expected_unsupported_count
    frequency_observation_count_matches = frequency_observation_count == expected_frequency_count
    trie_count_matches = trie_terminal_count == expected_word_count
    trie_root_matches = trie_root_count == 1
    sqlite_integrity_ok = bool(quick_check_rows) and all(item == "ok" for item in quick_check_rows)
    return {
        "valid": (
            catalog_matches and registry_matches and rule_engine_matches and index_builder_matches and manifest_matches
            and index_matches and word_count_matches and analysis_unsupported_count_matches
            and frequency_observation_count_matches and trie_count_matches and trie_root_matches and sqlite_integrity_ok
        ),
        "catalog_matches": catalog_matches,
        "registry_matches": registry_matches,
        "rule_engine_matches": rule_engine_matches,
        "index_builder_matches": index_builder_matches,
        "sidecar_manifest_matches": manifest_matches,
        "index_file_matches": index_matches,
        "word_count_matches": word_count_matches,
        "analysis_unsupported_count_matches": analysis_unsupported_count_matches,
        "frequency_observation_count_matches": frequency_observation_count_matches,
        "trie_terminal_count_matches": trie_count_matches,
        "trie_root_matches": trie_root_matches,
        "sqlite_integrity_ok": sqlite_integrity_ok,
        "word_table_count": word_count,
        "analysis_unsupported_word_count": analysis_unsupported_count,
        "frequency_observation_count": frequency_observation_count,
        "trie_terminal_count": trie_terminal_count,
        "trie_root_count": trie_root_count,
        "sqlite_quick_check": quick_check_rows,
        "indexed_catalog_sha256": expected_catalog_hash,
        "current_catalog_sha256": actual_catalog_hash,
        "indexed_registry_sha256": expected_registry_hash,
        "current_registry_sha256": actual_registry_hash,
        "indexed_rule_engine_sha256": expected_rule_hash,
        "current_rule_engine_sha256": actual_rule_hash,
        "indexed_index_builder_sha256": expected_builder_hash,
        "current_index_builder_sha256": actual_builder_hash,
        "indexed_index_sha256": sidecar.get("index_sha256"),
        "current_index_sha256": actual_index_hash,
    }


def lookup_word(index_path: str | Path, word: str) -> dict[str, Any] | None:
    """Return one candidate's source metadata, or ``None`` if it is absent."""
    normalized_word = _normalize_catalog_word(word)
    connection = _connect_readonly(index_path)
    try:
        _read_index_metadata(connection)
        row = connection.execute(
            "SELECT metadata_json, analysis_supported FROM words WHERE word = ?", (normalized_word,)
        ).fetchone()
        annotations = _rule_annotations(connection, normalized_word) if row is not None else []
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Search index {index_path} is missing a required lookup table: {exc}") from exc
    finally:
        connection.close()
    if row is None:
        return None
    return {
        "word": normalized_word,
        "record_status": "unreviewed_candidate",
        "analysis_supported": bool(row["analysis_supported"]),
        "labels_are_candidates": True,
        "rule_candidate_categories": _candidate_categories(annotations),
        "rule_candidate_annotations": annotations,
        **json.loads(row["metadata_json"]),
    }


def suggest_prefix(index_path: str | Path, prefix: str, *, limit: int = 10) -> list[str]:
    """Return bounded, deterministic lexical suggestions from the SQLite trie."""
    normalized_prefix = _normalize_catalog_prefix(prefix)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_SUGGESTIONS:
        raise ValueError(f"Suggestion limit must be an integer from 1 to {MAX_SUGGESTIONS}.")
    connection = _connect_readonly(index_path)
    try:
        _read_index_metadata(connection)
        current_node_id = 1
        for character in normalized_prefix:
            row = connection.execute(
                "SELECT node_id FROM trie_nodes WHERE parent_id = ? AND character = ?",
                (current_node_id, character),
            ).fetchone()
            if row is None:
                return []
            current_node_id = row["node_id"]
        if connection.execute("SELECT 1 FROM trie_nodes WHERE node_id = ?", (current_node_id,)).fetchone() is None:
            return []
        suggestions: list[str] = []
        pending = [(current_node_id, normalized_prefix)]
        while pending and len(suggestions) < limit:
            node_id, current_word = pending.pop()
            row = connection.execute(
                "SELECT terminal FROM trie_nodes WHERE node_id = ?", (node_id,)
            ).fetchone()
            if row is None:
                continue
            if row["terminal"]:
                suggestions.append(current_word)
            children = connection.execute(
                "SELECT node_id, character FROM trie_nodes WHERE parent_id = ? ORDER BY character DESC",
                (node_id,),
            ).fetchall()
            pending.extend((child["node_id"], current_word + child["character"]) for child in children)
        return suggestions[:limit]
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Search index {index_path} is missing a required trie table: {exc}") from exc
    finally:
        connection.close()


def search_words(
    index_path: str | Path,
    *,
    prefix: str | None = None,
    source_id: str | None = None,
    grade_source_id: str | None = None,
    grade_system: str | None = None,
    grade_value: str | None = None,
    learner_source_id: str | None = None,
    learner_system: str | None = None,
    learner_level: str | None = None,
    frequency_source_id: str | None = None,
    frequency_measure: str | None = None,
    frequency_context: str | None = None,
    frequency_min: float | None = None,
    frequency_max: float | None = None,
    frequency_order: str | None = None,
    category: str | None = None,
    pattern: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Search indexed source metadata and rule-generated candidate annotations.

    Filters use exact source-native values. Frequency ordering requires one
    exact source, measure, and context; missing observations sort last. The
    returned categories and spans are rule candidates, never reviewed labels.
    """
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_SEARCH_RESULTS:
        raise ValueError(f"Search result limit must be an integer from 1 to {MAX_SEARCH_RESULTS}.")

    normalized_prefix = _normalize_catalog_prefix(prefix) if prefix is not None else None

    def clean_filter(value: str | None, field: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string when supplied.")
        return value.strip()

    source_id = clean_filter(source_id, "source_id")
    grade_source_id = clean_filter(grade_source_id, "grade_source_id")
    grade_system = clean_filter(grade_system, "grade_system")
    grade_value = clean_filter(grade_value, "grade_value")
    learner_source_id = clean_filter(learner_source_id, "learner_source_id")
    learner_system = clean_filter(learner_system, "learner_system")
    learner_level = clean_filter(learner_level, "learner_level")
    frequency_source_id = clean_filter(frequency_source_id, "frequency_source_id")
    frequency_measure = clean_filter(frequency_measure, "frequency_measure")
    frequency_context = clean_filter(frequency_context, "frequency_context")
    if frequency_order is not None and (
        not isinstance(frequency_order, str) or frequency_order not in {"asc", "desc"}
    ):
        raise ValueError("frequency_order must be 'asc' or 'desc' when supplied.")
    for field, value in (("frequency_min", frequency_min), ("frequency_max", frequency_max)):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
        ):
            raise ValueError(f"{field} must be a finite number when supplied.")
    if frequency_min is not None and frequency_max is not None and frequency_min > frequency_max:
        raise ValueError("frequency_min must not be greater than frequency_max.")
    if any(value is not None for value in (
        frequency_source_id, frequency_measure, frequency_context, frequency_min, frequency_max
    )) and (
        frequency_source_id is None or frequency_measure is None
    ):
        raise ValueError("frequency_source_id and frequency_measure are required for frequency filtering.")
    if frequency_order is not None and (
        frequency_source_id is None or frequency_measure is None or frequency_context is None
    ):
        raise ValueError(
            "frequency_source_id, frequency_measure, and frequency_context are required for frequency ordering."
        )
    if grade_value is not None and grade_source_id is None:
        raise ValueError("grade_source_id is required when filtering by grade_value.")
    if learner_level is not None and learner_system is None:
        raise ValueError("learner_system is required when filtering by learner_level.")
    if category is not None:
        category = clean_filter(category, "category")
        if category not in CATEGORY_IDS:
            raise ValueError(f"Unknown phonics category {category!r}.")
    if pattern is not None:
        pattern = clean_filter(pattern, "pattern")
        pattern = pattern.casefold()
    filters = (
        normalized_prefix, source_id, grade_source_id, grade_system, grade_value,
        learner_source_id, learner_system, learner_level, frequency_source_id, frequency_measure,
        frequency_context, frequency_min, frequency_max, frequency_order, category, pattern,
    )
    if not any(value is not None for value in filters):
        raise ValueError("Provide at least one prefix, source, grade, learner-level, category, or pattern filter.")

    conditions: list[str] = []
    parameters: list[Any] = []
    if normalized_prefix is not None:
        upper_bound = _prefix_upper_bound(normalized_prefix)
        if upper_bound is None:
            conditions.append("w.word >= ?")
            parameters.append(normalized_prefix)
        else:
            conditions.append("w.word >= ? AND w.word < ?")
            parameters.extend((normalized_prefix, upper_bound))
    if source_id is not None:
        conditions.append(
            "EXISTS (SELECT 1 FROM word_sources ws WHERE ws.word = w.word AND ws.source_id = ?)"
        )
        parameters.append(source_id)
    if any(value is not None for value in (grade_source_id, grade_system, grade_value)):
        grade_conditions = ["gp.word = w.word"]
        if grade_source_id is not None:
            grade_conditions.append("gp.source_id = ?")
            parameters.append(grade_source_id)
        if grade_system is not None:
            grade_conditions.append("gp.grade_system = ?")
            parameters.append(grade_system)
        if grade_value is not None:
            grade_conditions.append("gp.grade_value = ?")
            parameters.append(grade_value)
        conditions.append("EXISTS (SELECT 1 FROM grade_placements gp WHERE " + " AND ".join(grade_conditions) + ")")
    if any(value is not None for value in (learner_source_id, learner_system, learner_level)):
        level_conditions = ["ll.word = w.word"]
        if learner_source_id is not None:
            level_conditions.append("ll.source_id = ?")
            parameters.append(learner_source_id)
        if learner_system is not None:
            level_conditions.append("ll.level_system = ?")
            parameters.append(learner_system)
        if learner_level is not None:
            level_conditions.append("ll.level_value = ?")
            parameters.append(learner_level)
        conditions.append("EXISTS (SELECT 1 FROM learner_levels ll WHERE " + " AND ".join(level_conditions) + ")")
    frequency_filter_active = (
        frequency_min is not None
        or frequency_max is not None
        or (
            frequency_order is None
            and any(value is not None for value in (frequency_source_id, frequency_measure, frequency_context))
        )
    )
    if frequency_filter_active:
        frequency_conditions = ["fo.word = w.word"]
        if frequency_source_id is not None:
            frequency_conditions.append("fo.source_id = ?")
            parameters.append(frequency_source_id)
        if frequency_measure is not None:
            frequency_conditions.append("fo.measure = ?")
            parameters.append(frequency_measure)
        if frequency_context is not None:
            frequency_conditions.append("fo.context = ?")
            parameters.append(frequency_context)
        if frequency_min is not None:
            frequency_conditions.append("fo.numeric_value >= ?")
            parameters.append(float(frequency_min))
        if frequency_max is not None:
            frequency_conditions.append("fo.numeric_value <= ?")
            parameters.append(float(frequency_max))
        conditions.append(
            "EXISTS (SELECT 1 FROM frequency_observations fo WHERE "
            + " AND ".join(frequency_conditions)
            + ")"
        )
    if category is not None or pattern is not None:
        candidate_conditions = ["rc.word = w.word"]
        if category is not None:
            candidate_conditions.append("rc.category = ?")
            parameters.append(category)
        if pattern is not None:
            candidate_conditions.append("rc.matched_pattern = ?")
            parameters.append(pattern)
        conditions.append(
            "EXISTS (SELECT 1 FROM rule_candidates rc WHERE "
            + " AND ".join(candidate_conditions)
            + ")"
        )

    connection = _connect_readonly(index_path)
    try:
        _read_index_metadata(connection)
        select_columns = "w.word, w.metadata_json, w.analysis_supported"
        query_parameters: list[Any] = []
        order_by = "w.word"
        if frequency_order is not None:
            select_columns += (
                ", (SELECT fo.numeric_value FROM frequency_observations fo "
                "WHERE fo.word = w.word AND fo.source_id = ? AND fo.measure = ? AND fo.context = ?) "
                "AS frequency_sort_value"
            )
            query_parameters.extend((frequency_source_id, frequency_measure, frequency_context))
            direction = "ASC" if frequency_order == "asc" else "DESC"
            order_by = (
                f"CASE WHEN frequency_sort_value IS NULL THEN 1 ELSE 0 END, "
                f"frequency_sort_value {direction}, w.word ASC"
            )
        rows = connection.execute(
            "SELECT " + select_columns + " FROM words w WHERE "
            + (" AND ".join(conditions) if conditions else "1")
            + " ORDER BY " + order_by + " LIMIT ?",
            [*query_parameters, *parameters, limit],
        ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            all_annotations = _rule_annotations(connection, row["word"])
            annotations = all_annotations
            if category is not None:
                annotations = [item for item in annotations if item["category"] == category]
            if pattern is not None:
                annotations = [item for item in annotations if item["matched_pattern"].casefold() == pattern]
            metadata = json.loads(row["metadata_json"])
            if any(value is not None for value in (
                frequency_source_id, frequency_measure, frequency_context, frequency_min, frequency_max
            )):
                matched_frequency_observations = []
                for observation in metadata.get("frequency_observations", []):
                    if frequency_source_id is not None and (observation.get("source_id") or observation.get("id")) != frequency_source_id:
                        continue
                    if frequency_measure is not None and observation.get("measure") != frequency_measure:
                        continue
                    if frequency_context is not None and observation.get("context") != frequency_context:
                        continue
                    try:
                        numeric_value = float(observation.get("value"))
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if not math.isfinite(numeric_value):
                        continue
                    if frequency_min is not None and numeric_value < frequency_min:
                        continue
                    if frequency_max is not None and numeric_value > frequency_max:
                        continue
                    matched_frequency_observations.append(observation)
                metadata["matched_frequency_observations"] = matched_frequency_observations
            results.append({
                "word": row["word"],
                "record_status": "unreviewed_candidate",
                "analysis_supported": bool(row["analysis_supported"]),
                "labels_are_candidates": True,
                "rule_candidate_categories": _candidate_categories(all_annotations),
                "rule_candidate_annotations": annotations,
                **metadata,
            })
            if frequency_order is not None:
                results[-1]["frequency_sort"] = {
                    "source_id": frequency_source_id,
                    "measure": frequency_measure,
                    "context": frequency_context,
                    "direction": "ascending" if frequency_order == "asc" else "descending",
                    "value": row["frequency_sort_value"],
                }
        return results
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Search index {index_path} is missing a required filter table: {exc}") from exc
    finally:
        connection.close()
