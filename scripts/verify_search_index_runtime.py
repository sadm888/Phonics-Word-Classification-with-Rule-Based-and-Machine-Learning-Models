"""Run read-only Phase 5 acceptance checks against a built local index."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Callable


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phonics_ml.search import (  # noqa: E402
    lookup_word,
    search_words,
    suggest_prefix,
    verify_search_index,
)


def _expect_error(action: Callable[[], object]) -> bool:
    try:
        action()
    except (ValueError, FileNotFoundError):
        return True
    return False


def run(index: Path, catalog: Path, registry: Path) -> dict[str, object]:
    checks: dict[str, bool] = {}

    verification = verify_search_index(index, catalog, registry)
    checks["index_integrity_and_source_hashes"] = verification["valid"] is True

    train = lookup_word(index, "TRAIN")
    checks["exact_lookup_and_normalization"] = bool(train and train["word_id"] == "train")
    checks["absent_lookup"] = lookup_word(index, "notacatalogwordxyz") is None
    checks["zero_match_prefix"] = suggest_prefix(index, "notacatalogprefixxyz") == []
    one = suggest_prefix(index, "a's", limit=100)
    checks["one_match_prefix"] = one == ["a's"]
    many = suggest_prefix(index, "tr", limit=100)
    checks["bounded_deterministic_prefix"] = (
        len(many) == 100 and many == sorted(many) and suggest_prefix(index, "tr", limit=100) == many
    )

    source_results = search_words(index, source_id="esdb", limit=3)
    grade_results = search_words(
        index,
        grade_source_id="lumi_spelling_lists",
        grade_system="Lumi published grade",
        grade_value="1st Grade",
        limit=3,
    )
    category_results = search_words(index, prefix="tr", category="consonant_blend", limit=10)
    pattern_results = search_words(index, prefix="tr", pattern="tr", limit=10)
    learner_results = search_words(
        index,
        learner_system="CEFR",
        learner_level="A1",
        limit=3,
    )
    checks["source_filter"] = bool(source_results)
    checks["source_native_grade_filter"] = bool(grade_results)
    checks["category_filter_stays_candidate"] = bool(category_results) and all(
        result["labels_are_candidates"] for result in category_results
    )
    checks["pattern_filter"] = bool(pattern_results)
    checks["empty_learner_filter_is_clean"] = learner_results == []

    frequency_kwargs = {
        "frequency_source_id": "lingevo_oanc_frequency",
        "frequency_measure": "OANC written tokens per million",
        "frequency_context": "VERB",
    }
    filtered = search_words(
        index,
        prefix="train",
        **frequency_kwargs,
        frequency_min=70,
        frequency_max=80,
        limit=5,
    )
    matching = filtered[0].get("matched_frequency_observations", []) if filtered else []
    checks["frequency_filter_identifies_match"] = (
        bool(filtered)
        and filtered[0]["word"] == "train"
        and len(filtered[0]["frequency_observations"]) > len(matching) == 1
        and matching[0]["value"] == "75.59"
    )

    descending = search_words(index, **frequency_kwargs, frequency_order="desc", limit=5)
    ascending = search_words(index, **frequency_kwargs, frequency_order="asc", limit=5)
    desc_values = [row["frequency_sort"]["value"] for row in descending]
    asc_values = [row["frequency_sort"]["value"] for row in ascending]
    checks["frequency_descending_order"] = (
        descending[0]["word"] == "be" and desc_values == sorted(desc_values, reverse=True)
    )
    checks["frequency_ascending_and_tie_order"] = (
        ascending[0]["word"] == "abject"
        and asc_values == sorted(asc_values)
        and [row["word"] for row in ascending[:5]] == sorted(row["word"] for row in ascending[:5])
    )
    missing_frequency = search_words(
        index,
        prefix="zz",
        **frequency_kwargs,
        frequency_order="desc",
        limit=5,
    )
    checks["missing_frequency_sorts_last"] = bool(missing_frequency) and all(
        row["frequency_sort"]["value"] is None for row in missing_frequency
    )

    unsupported = lookup_word(index, "a's")
    checks["unsupported_spelling_remains_searchable"] = bool(
        unsupported and unsupported["analysis_supported"] is False
    )
    checks["invalid_bounds_rejected"] = _expect_error(
        lambda: search_words(index, **frequency_kwargs, frequency_min=2, frequency_max=1)
    )
    checks["nonfinite_bound_rejected"] = _expect_error(
        lambda: search_words(index, **frequency_kwargs, frequency_min=float("nan"))
    )
    checks["frequency_order_requires_context"] = _expect_error(
        lambda: search_words(
            index,
            frequency_source_id="lingevo_oanc_frequency",
            frequency_measure="OANC written tokens per million",
            frequency_order="desc",
        )
    )
    checks["invalid_limits_rejected"] = _expect_error(lambda: suggest_prefix(index, "tr", limit=0))
    checks["empty_search_rejected"] = _expect_error(lambda: search_words(index))

    failed = [name for name, passed in checks.items() if not passed]
    return {
        "phase": "Phase 5 runtime acceptance",
        "index": str(index),
        "index_sha256": verification.get("current_index_sha256"),
        "check_count": len(checks),
        "passed_count": len(checks) - len(failed),
        "failed_checks": failed,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=ROOT / "data/index/phonics_catalog.sqlite3")
    parser.add_argument("--catalog", type=Path, default=ROOT / "data/normalized/merged_candidates.jsonl")
    parser.add_argument("--registry", type=Path, default=ROOT / "data/source_registry.csv")
    args = parser.parse_args()
    try:
        report = run(args.index, args.catalog, args.registry)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if not report["failed_checks"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
