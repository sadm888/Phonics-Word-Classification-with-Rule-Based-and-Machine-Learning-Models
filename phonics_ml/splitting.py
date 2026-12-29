"""Deterministic, grouped, multi-label-aware dataset splitting.

This module uses only the Python standard library. It stratifies at the leakage
group level, balancing category presence, source-specific grade bands, and split
size. It is deliberately conservative: related records are never separated.
"""

from __future__ import annotations

import json
import hashlib
import random
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


SPLIT_RATIOS = {
    "50-50": {"train": 0.50, "test": 0.50},
    "50-25-25": {"train": 0.50, "validation": 0.25, "test": 0.25},
}
ALGORITHM_VERSION = "grouped-connected-greedy-multilabel-v2"
VERIFIED_STATES = {"reviewed", "human_reviewed", "adjudicated", "gold"}


@dataclass(frozen=True)
class SplitResult:
    assignments: dict[str, str]
    manifest: dict[str, Any]
    records_by_split: dict[str, list[dict[str, Any]]]
    excluded_unverified: list[str]


def _normalized_word(record: dict[str, Any]) -> str:
    raw = str(record.get("word", "")).strip()
    return unicodedata.normalize("NFKC", raw).casefold()


def _record_id(record: dict[str, Any]) -> str:
    value = record.get("word_id") or record.get("id") or record.get("word")
    if value is None or not str(value).strip():
        raise ValueError("Every record needs word_id, id, or word.")
    return str(value)


def _annotations(record: dict[str, Any]) -> list[dict[str, Any]]:
    value = record.get("annotations", [])
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{_record_id(record)}: annotations must be a list or null.")
    if any(not isinstance(item, dict) for item in value):
        raise ValueError(f"{_record_id(record)}: every annotation must be an object.")
    return value


def _is_verified(record: dict[str, Any]) -> bool:
    # All populated word-level aliases must agree, and word-level completion
    # cannot override missing or incomplete annotation-level review.
    declared_states = {
        str(record.get(key)).strip().casefold()
        for key in ("review_status", "word_review_status", "verification_status")
        if record.get(key) is not None and str(record.get(key)).strip()
    }
    if len(declared_states) > 1:
        return False
    if declared_states and not isinstance(record.get("annotations"), list):
        return False
    annotations = _annotations(record)
    if declared_states:
        status = next(iter(declared_states))
        return status in VERIFIED_STATES and all(
            str(annotation.get("verification_status", "")).casefold() in VERIFIED_STATES
            for annotation in annotations
        )
    return bool(annotations) and all(
        str(a.get("verification_status", "")).casefold() in VERIFIED_STATES
        for a in annotations
    )


def _grade_features(record: dict[str, Any]) -> set[str]:
    """Return provenance-aware grade strata; never merge curricula implicitly."""
    result: set[str] = set()
    placements = record.get("grade_placements") or []
    if not isinstance(placements, list):
        placements = []
    if not placements:
        placements = [record] if any(k in record for k in ("grade", "grade_band")) else []

    for placement in placements:
        if not isinstance(placement, dict):
            continue
        curriculum = str(
            placement.get("curriculum")
            or placement.get("board")
            or placement.get("source")
            or "unspecified"
        ).strip().casefold()
        band = str(placement.get("grade_band") or "").strip().casefold()
        if not band:
            grade = placement.get("grade", placement.get("class", placement.get("grade_range")))
            if grade is None:
                continue
            match = re.fullmatch(r"\s*(?:class|grade|year)?\s*(\d{1,2})\s*", str(grade), re.I)
            if match:
                n = int(match.group(1))
                band = "classes_1_2" if n <= 2 else "classes_3_5" if n <= 5 else "classes_6_8" if n <= 8 else "classes_9_10" if n <= 10 else f"grade_{n}"
            else:
                band = str(grade).strip().casefold()
        result.add(f"grade:{curriculum}:{band}")
    return result


def _record_features(record: dict[str, Any]) -> set[str]:
    features = {
        f"category:{str(a.get('category')).strip()}"
        for a in _annotations(record)
        if a.get("category")
    }
    features.update(_grade_features(record))
    return features


def _group_tokens(record: dict[str, Any]) -> set[str]:
    """Return spelling and every explicit family key for leakage grouping."""
    word = _normalized_word(record)
    if not word:
        raise ValueError(f"{_record_id(record)}: word is empty.")
    tokens = {f"word:{word}"}
    for field in ("leakage_group", "word_family_id", "morphology_group", "lemma", "base_word"):
        value = record.get(field)
        if value is not None and str(value).strip():
            family_value = unicodedata.normalize("NFKC", str(value)).strip().casefold()
            tokens.add(f"family:{family_value}")
    return tokens


def _leakage_groups(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Build connected leakage groups, joining exact spellings and family IDs."""
    parent = list(range(len(records)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[max(root_left, root_right)] = min(root_left, root_right)

    token_owner: dict[str, int] = {}
    record_tokens: list[set[str]] = []
    for index, record in enumerate(records):
        tokens = _group_tokens(record)
        record_tokens.append(tokens)
        for token in tokens:
            prior = token_owner.setdefault(token, index)
            union(index, prior)

    components: dict[int, list[int]] = defaultdict(list)
    for index in range(len(records)):
        components[find(index)].append(index)

    groups: dict[str, list[dict[str, Any]]] = {}
    for members in components.values():
        stable_key = min(token for index in members for token in record_tokens[index])
        groups[stable_key] = [records[index] for index in members]
    return groups


def _load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    # Accept files saved by common Windows editors, which may prepend a UTF-8 BOM.
    with Path(path).open("r", encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_no}: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"Line {line_no} must contain a JSON object.")
            records.append(item)
    return records


def split_records(
    records: Iterable[dict[str, Any]],
    *,
    mode: str = "50-50",
    seed: int = 42,
    require_verified: bool = True,
) -> SplitResult:
    """Split records with stable group assignments and approximate target sizes.

    Groups are explicit `leakage_group`/`word_family_id`/`morphology_group`
    values when supplied, otherwise normalized spellings. Category and grade
    distributions are balanced across groups. Exact word percentages can be
    impossible when a related-word group is large; the report exposes actuals.
    """
    if mode not in SPLIT_RATIOS:
        raise ValueError(f"Unsupported mode {mode!r}; choose one of {sorted(SPLIT_RATIOS)}.")

    all_records = list(records)
    eligible: list[dict[str, Any]] = []
    excluded: list[str] = []
    for record in all_records:
        if require_verified and not _is_verified(record):
            excluded.append(_record_id(record))
        else:
            eligible.append(record)
    if not eligible:
        raise ValueError("No eligible records. Human-review/adjudicate labels or set require_verified=False for exploratory splitting.")

    ids = [_record_id(r) for r in eligible]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate record IDs found; normalize/deduplicate records before splitting.")

    ratios = SPLIT_RATIOS[mode]
    split_names = list(ratios)
    rng = random.Random(seed)
    groups = _leakage_groups(eligible)

    group_features: dict[str, set[str]] = {
        group: set().union(*(_record_features(r) for r in members))
        for group, members in groups.items()
    }
    feature_group_support = Counter(
        feature for features in group_features.values() for feature in features
    )
    total_feature_words = Counter(
        feature for record in eligible for feature in _record_features(record)
    )
    group_sizes = {group: len(members) for group, members in groups.items()}
    total_words = len(eligible)
    target_words = {name: ratios[name] * total_words for name in split_names}
    target_features = {
        name: {feature: ratios[name] * count for feature, count in total_feature_words.items()}
        for name in split_names
    }
    split_group_sizes = Counter()
    split_word_sizes = Counter()
    split_feature_counts: dict[str, Counter[str]] = {name: Counter() for name in split_names}

    # Place groups carrying rare features first. Randomness is used only to
    # break equal-priority/equal-cost ties and is fully controlled by `seed`.
    group_order = sorted(groups)
    rng.shuffle(group_order)
    group_order.sort(
        key=lambda group: (
            -sum(1 / feature_group_support[f] for f in group_features[group]),
            -group_sizes[group],
        )
    )

    def incremental_cost(group: str, split: str) -> float:
        members = group_sizes[group]
        size_target = max(target_words[split], 1.0)
        size_before = split_word_sizes[split]
        size_after = split_word_sizes[split] + members
        cost = (
            ((size_after - target_words[split]) / size_target) ** 2
            - ((size_before - target_words[split]) / size_target) ** 2
        )
        for feature in group_features[group]:
            target = target_features[split][feature]
            before = split_feature_counts[split][feature]
            after = split_feature_counts[split][feature] + sum(
                1 for record in groups[group] if feature in _record_features(record)
            )
            denominator = max(target, 1.0)
            cost += ((after - target) / denominator) ** 2 - ((before - target) / denominator) ** 2
        # Grade/category dimensions have equal influence; size gets one term.
        return cost

    group_assignment: dict[str, str] = {}
    for group in group_order:
        tie_order = split_names[:]
        rng.shuffle(tie_order)
        chosen = min(tie_order, key=lambda split: incremental_cost(group, split))
        group_assignment[group] = chosen
        split_group_sizes[chosen] += 1
        split_word_sizes[chosen] += group_sizes[group]
        for record in groups[group]:
            split_feature_counts[chosen].update(_record_features(record))

    assignments: dict[str, str] = {}
    records_by_split: dict[str, list[dict[str, Any]]] = {name: [] for name in split_names}
    group_ids_by_split: dict[str, list[str]] = {name: [] for name in split_names}
    for group, members in groups.items():
        split = group_assignment[group]
        group_ids_by_split[split].append(group)
        for record in members:
            rid = _record_id(record)
            assignments[rid] = split
            records_by_split[split].append(record)

    category_distribution: dict[str, dict[str, int]] = {name: {} for name in split_names}
    grade_distribution: dict[str, dict[str, int]] = {name: {} for name in split_names}
    for split, members in records_by_split.items():
        cat_counts: Counter[str] = Counter()
        grade_counts: Counter[str] = Counter()
        for record in members:
            cat_counts.update({a["category"] for a in _annotations(record) if a.get("category")})
            grade_counts.update(_grade_features(record))
        category_distribution[split] = dict(sorted(cat_counts.items()))
        grade_distribution[split] = dict(sorted(grade_counts.items()))

    coverage_warnings = []
    for feature, group_support in sorted(feature_group_support.items()):
        missing = [s for s in split_names if split_feature_counts[s][feature] == 0]
        if missing:
            coverage_warnings.append({
                "feature": feature,
                "groups_with_feature": group_support,
                "missing_from_splits": missing,
                "reason": "group constraints or low support may make representation impossible",
            })

    manifest = {
        "schema_version": 1,
        "algorithm": ALGORITHM_VERSION,
        "mode": mode,
        "ratios": ratios,
        "seed": seed,
        "require_verified": require_verified,
        "eligible_record_count": total_words,
        "excluded_unverified_ids": sorted(excluded),
        "group_count": len(groups),
        "records_without_explicit_family_metadata": sum(
            1 for record in eligible
            if not any(record.get(k) for k in ("leakage_group", "word_family_id", "morphology_group", "lemma", "base_word"))
        ),
        "group_ids_by_split": {k: sorted(v) for k, v in group_ids_by_split.items()},
        "assignments": dict(sorted(assignments.items())),
        "split_record_counts": {k: len(v) for k, v in records_by_split.items()},
        "split_group_counts": {k: len(v) for k, v in group_ids_by_split.items()},
        "category_distribution": category_distribution,
        "grade_distribution": grade_distribution,
        "category_group_support": dict(sorted(feature_group_support.items())),
        "coverage_warnings": coverage_warnings,
        "notes": [
            "Assignments are deterministic for the same input order/content, algorithm version, and seed.",
            "Related records sharing an explicit family group or normalized spelling stay together.",
            "Morphological relatives without lemma/family metadata cannot be reliably inferred and may leak.",
            "Exact percentages may differ from targets when groups contain multiple records.",
            "Any family relationship not represented in the data cannot be inferred reliably.",
        ],
    }
    return SplitResult(assignments, manifest, records_by_split, sorted(excluded))


def create_split_files(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    mode: str = "50-50",
    seed: int = 42,
    require_verified: bool = True,
) -> dict[str, Any]:
    """Read JSONL, split, and save per-split JSONL plus a fixed assignment manifest."""
    input_bytes = Path(input_path).read_bytes()
    result = split_records(
        _load_jsonl(input_path), mode=mode, seed=seed, require_verified=require_verified
    )
    result.manifest["dataset_sha256"] = hashlib.sha256(input_bytes).hexdigest()
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("train", "validation", "test"):
        path = out / f"{name}.jsonl"
        members = result.records_by_split.get(name)
        if members is None:
            if path.exists():
                path.unlink()
            continue
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            for record in members:
                stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    manifest_path = out / "split_assignments.json"
    manifest_path.write_text(
        json.dumps(result.manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result.manifest


def validate_split_manifest(dataset_path: str | Path, manifest_path: str | Path) -> dict[str, Any]:
    """Check a saved assignment manifest against its dataset and leakage groups."""
    dataset_bytes = Path(dataset_path).read_bytes()
    dataset_hash = hashlib.sha256(dataset_bytes).hexdigest()
    try:
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid split manifest JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError("Split manifest must be a JSON object.")

    errors: list[str] = []
    if manifest.get("algorithm") != ALGORITHM_VERSION:
        errors.append(f"Unsupported split algorithm {manifest.get('algorithm')!r}; expected {ALGORITHM_VERSION!r}.")
    mode = manifest.get("mode")
    if not isinstance(mode, str) or mode not in SPLIT_RATIOS:
        errors.append(f"Unsupported split mode {mode!r}.")
    if manifest.get("dataset_sha256") != dataset_hash:
        errors.append("Dataset SHA-256 does not match the split manifest or is missing.")

    assignments = manifest.get("assignments")
    if not isinstance(assignments, dict):
        errors.append("assignments must be an object mapping word IDs to split names.")
        assignments = {}
    allowed_splits = set(SPLIT_RATIOS[mode]) if isinstance(mode, str) and mode in SPLIT_RATIOS else set()
    assignments_valid = all(
        isinstance(rid, str) and isinstance(split, str) and split in allowed_splits
        for rid, split in assignments.items()
    )
    if not assignments_valid:
        errors.append("assignments contains invalid word IDs or split names for the declared mode.")

    records = _load_jsonl(dataset_path)
    all_ids = [_record_id(record) for record in records]
    id_counts = Counter(all_ids)
    duplicate_ids = sorted(rid for rid, count in id_counts.items() if count > 1)
    if duplicate_ids:
        errors.append(f"Dataset contains duplicate record IDs: {duplicate_ids[:10]}.")

    require_verified = manifest.get("require_verified", True)
    if not isinstance(require_verified, bool):
        errors.append("require_verified must be a boolean.")
        require_verified = True
    eligible: list[dict[str, Any]] = []
    excluded: list[str] = []
    for record in records:
        if require_verified and not _is_verified(record):
            excluded.append(_record_id(record))
        else:
            eligible.append(record)
    eligible_ids = {_record_id(record) for record in eligible}
    assignment_ids = set(assignments)
    missing_assignments = sorted(eligible_ids - assignment_ids)
    unexpected_assignments = sorted(assignment_ids - eligible_ids)
    if missing_assignments:
        errors.append(f"Eligible dataset IDs missing assignments: {missing_assignments[:10]}.")
    if unexpected_assignments:
        errors.append(f"Assignments reference excluded or unknown IDs: {unexpected_assignments[:10]}.")

    if assignments_valid and eligible_ids.issubset(assignment_ids):
        for group, members in _leakage_groups(eligible).items():
            splits = {assignments[_record_id(record)] for record in members}
            if len(splits) > 1:
                errors.append(f"Leakage group {group!r} is assigned across multiple splits: {sorted(splits)}.")

    actual_counts = Counter(split for split in assignments.values() if isinstance(split, str) and split in allowed_splits)
    declared_counts = manifest.get("split_record_counts")
    actual_count_map = {split: actual_counts[split] for split in sorted(allowed_splits)}
    if declared_counts != actual_count_map:
        errors.append(f"split_record_counts mismatch: manifest={declared_counts!r}, actual={actual_count_map!r}.")

    return {
        "dataset_path": str(dataset_path),
        "manifest_path": str(manifest_path),
        "dataset_sha256": dataset_hash,
        "algorithm": manifest.get("algorithm"),
        "mode": mode,
        "eligible_record_count": len(eligible),
        "excluded_unverified_count": len(excluded),
        "assignment_count": len(assignments),
        "split_record_counts": actual_count_map,
        "leakage_groups_checked": len(_leakage_groups(eligible)) if eligible else 0,
        "error_count": len(errors),
        "errors": errors,
        "valid": not errors,
    }
