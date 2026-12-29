"""Run focused rule/ML behavior checks for the Phase 6 category contract."""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path
import sys
from typing import Callable


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phonics_ml.predictor import predict_word  # noqa: E402
from phonics_ml.splitting import _load_jsonl  # noqa: E402


def _expect_value_error(action: Callable[[], object]) -> bool:
    try:
        action()
    except ValueError:
        return True
    return False


def _has(prediction: dict, category: str, pattern: str | None = None) -> bool:
    return any(
        annotation["category"] == category
        and (pattern is None or annotation["matched_pattern"] == pattern)
        for annotation in prediction["annotations"]
    )


def run(model_path: Path) -> dict[str, object]:
    checks: dict[str, bool] = {}
    pronunciation_words = {
        "table", "little", "candle", "rabbit", "picture", "animal", "computer", "remember",
    }
    sourced_pronunciations = {
        str(record.get("word", "")).casefold(): record.get("pronunciations")
        for record in _load_jsonl(ROOT / "data/pilot_single_reviewed.jsonl")
        if str(record.get("word", "")).casefold() in pronunciation_words
    }
    checks["cambridge_pronunciation_records_available"] = (
        set(sourced_pronunciations) == pronunciation_words
        and all(
            isinstance(variants, list)
            and len(variants) >= 1
            and all(
                variant.get("source_id") == "cambridge_dictionary"
                and isinstance(variant.get("syllable_count"), int)
                and isinstance(variant.get("syllable_count_method"), str)
                for variant in variants
            )
            for variants in sourced_pronunciations.values()
        )
    )

    structural_examples = {
        "cv": ("CV", ("so", "to", "no", "me")),
        "vc": ("VC", ("it", "in", "is", "an", "at")),
        "cvc": ("CVC", ("cat", "mat", "pen", "bin")),
        "cvcc": ("CVCC", ("bell", "till", "bend")),
    }
    for category, (pattern, words) in structural_examples.items():
        checks[f"whole_word_{category}"] = all(
            any(
                item["category"] == category
                and item["matched_pattern"] == pattern
                and item["segments"] == [{"start": 0, "end": len(word), "text": word}]
                for item in predict_word(word)["annotations"]
            )
            for word in words
        )
    checks["digraph_not_collapsed_for_structure"] = not _has(predict_word("ship"), "cvc")

    church = predict_word("church")
    church_spans = [
        (segment["start"], segment["end"], segment["text"])
        for annotation in church["annotations"]
        if annotation["category"] == "consonant_digraph"
        for segment in annotation["segments"]
    ]
    checks["repeated_digraph_spans"] = church_spans == [(0, 2, "ch"), (4, 6, "ch")]
    checks["listed_digraph_examples"] = all(
        _has(predict_word(word), "consonant_digraph", pattern)
        for word, pattern in (
            ("ship", "sh"), ("chop", "ch"), ("thin", "th"), ("phone", "ph"),
            ("what", "wh"), ("why", "wh"), ("who", "wh"), ("king", "ng"), ("back", "ck"),
        )
    )

    blend = predict_word("friday")
    checks["initial_blend_exact_span"] = any(
        annotation["category"] == "consonant_blend"
        and annotation["segments"] == [{"start": 0, "end": 2, "text": "fr"}]
        for annotation in blend["annotations"]
    )
    checks["initial_blend_examples"] = all(
        _has(predict_word(word), "consonant_blend", pattern)
        for word, pattern in (("scale", "sc"), ("stop", "st"))
    )
    checks["final_blend_example"] = _has(predict_word("bend"), "consonant_blend", "nd")
    checks["digraph_excluded_from_blend"] = (
        _has(predict_word("black"), "consonant_blend", "bl")
        and _has(predict_word("black"), "consonant_digraph", "ck")
        and not _has(predict_word("bell"), "consonant_blend")
    )

    cake = predict_word("cake")
    magic_e = next(
        (item for item in cake["annotations"] if item["category"] == "magic_e"), None
    )
    checks["magic_e_discontinuous_span_and_warning"] = bool(
        magic_e
        and magic_e["segments"] == [
            {"start": 1, "end": 2, "text": "a"},
            {"start": 3, "end": 4, "text": "e"},
        ]
        and magic_e["verification_status"] == "candidate"
        and cake["warnings"]
    )
    checks["magic_e_examples_and_exceptions"] = all(
        _has(predict_word(word), "magic_e") for word in ("make", "kite")
    ) and not _has(predict_word("have"), "magic_e") and not _has(predict_word("picture"), "magic_e")
    checks["vowel_team_examples"] = all(
        _has(predict_word(word), "vowel_team", pattern)
        for word, pattern in (
            ("pain", "ai"), ("play", "ay"), ("see", "ee"), ("meal", "ea"),
            ("pie", "ie"), ("boat", "oa"), ("moon", "oo"), ("cloud", "ou"),
            ("cow", "ow"), ("oil", "oi"), ("boy", "oy"), ("author", "au"),
            ("saw", "aw"), ("new", "ew"), ("blue", "ue"), ("fruit", "ui"),
            ("corn", "or"), ("night", "igh"),
        )
    )

    test_variant_two = {
        "id": "phase6-test-two-syllables",
        "dialect": "test fixture",
        "transcription_system": "test fixture",
        "transcription": "ta-ble",
        "source_id": "phase6_test_fixture",
        "source_version": "1",
        "syllable_count": 2,
        "syllable_count_method": "explicit test fixture",
    }
    test_variant_one = {
        **test_variant_two,
        "id": "phase6-test-one-syllable",
        "transcription": "table",
        "syllable_count": 1,
    }
    table_unresolved = predict_word("table")
    table_variants = predict_word("table", pronunciations=[test_variant_two, test_variant_one])
    dependent = [
        item for item in table_variants["annotations"]
        if item["category"] in {"consonant_le", "multisyllabic"}
    ]
    checks["pronunciation_required_for_syllable_labels"] = (
        not _has(table_unresolved, "consonant_le")
        and not _has(table_unresolved, "multisyllabic")
        and bool(table_unresolved["warnings"])
    )
    checks["pronunciation_variant_isolation"] = (
        len(dependent) == 2
        and all(item["pronunciation_variant_id"] == test_variant_two["id"] for item in dependent)
        and _has(table_variants, "consonant_le", "ble")
        and _has(table_variants, "multisyllabic", "2_syllables")
    )
    consonant_le_examples = ("table", "little", "candle")
    checks["consonant_le_examples_and_spans"] = all(
        all(
            any(
                item["category"] == "consonant_le"
                and item["matched_pattern"] == word[-3:]
                and item["segments"] == [{"start": len(word) - 3, "end": len(word), "text": word[-3:]}]
                and item["pronunciation_variant_id"] == variant["id"]
                for item in predict_word(word, pronunciations=sourced_pronunciations[word])["annotations"]
            )
            for variant in sourced_pronunciations[word]
        )
        for word in consonant_le_examples
    )
    rabbit_source = predict_word("rabbit", pronunciations=sourced_pronunciations["rabbit"])
    rabbit_multisyllabic_ids = {
        item["pronunciation_variant_id"]
        for item in rabbit_source["annotations"]
        if item["category"] == "multisyllabic" and item["matched_pattern"] == "2_syllables"
    }
    checks["multisyllabic_requires_pronunciation"] = (
        not _has(predict_word("rabbit"), "multisyllabic")
        and rabbit_multisyllabic_ids == {variant["id"] for variant in sourced_pronunciations["rabbit"]}
    )
    checks["picture_sourced_pronunciation_not_consonant_le"] = not _has(
        predict_word("picture", pronunciations=sourced_pronunciations["picture"]), "consonant_le"
    )
    checks["sourced_three_syllable_variants"] = all(
        {
            item["pronunciation_variant_id"]
            for item in predict_word(word, pronunciations=sourced_pronunciations[word])["annotations"]
            if item["category"] == "multisyllabic" and item["matched_pattern"] == "3_syllables"
        }
        == {variant["id"] for variant in sourced_pronunciations[word]}
        for word in ("animal", "computer", "remember")
    )
    banana_with_pronunciation = predict_word("banana", pronunciations=[{
        **test_variant_two,
        "id": "phase6-test-banana",
        "transcription": "ba-na-na",
        "syllable_count": 3,
    }])
    checks["banana_requires_and_uses_three_syllable_fixture"] = (
        not predict_word("banana")["annotations"]
        and _has(banana_with_pronunciation, "multisyllabic", "3_syllables")
        and len(banana_with_pronunciation["annotations"]) == 1
    )
    checks["overlapping_categories"] = (
        _has(predict_word("train"), "consonant_blend", "tr")
        and _has(predict_word("train"), "vowel_team", "ai")
    )
    checks["no_forced_label"] = not predict_word("rabbit")["annotations"]

    mixed = predict_word("  CAT  ")
    checks["case_and_whitespace_normalization"] = mixed["input_word"] == "  CAT  " and mixed["word"] == "cat"
    checks["invalid_inputs_rejected"] = all(
        _expect_value_error(lambda value=value: predict_word(value))
        for value in (None, "", "two words", "café")
    )
    checks["rule_predictions_remain_candidates_with_spans"] = (
        cake["prediction_status"] == "candidate"
        and cake["prediction_source"] == "rule_based"
        and cake["span_metrics_supported"] is True
        and all(item["verification_status"] == "candidate" for item in cake["annotations"])
    )

    ml = predict_word("train", backend="ml", model_path=model_path)
    checks["ml_scores_provenance_and_no_spans"] = (
        ml["prediction_source"] == "ml_tfidf_logistic"
        and ml["prediction_status"] == "candidate"
        and ml["span_metrics_supported"] is False
        and ml["annotations"] == []
        and set(ml["category_scores"]) != set()
        and all(0 <= score <= 1 for score in ml["category_scores"].values())
        and len(ml["model_artifact_sha256"]) == 64
    )

    failed = [name for name, passed in checks.items() if not passed]
    return {
        "phase": "Phase 6 category and provider behavior",
        "guide": "annotation_guide.md v1.2",
        "python_version": platform.python_version(),
        "model_artifact": str(model_path),
        "model_artifact_sha256": ml["model_artifact_sha256"],
        "check_count": len(checks),
        "passed_count": len(checks) - len(failed),
        "failed_checks": failed,
        "checks": checks,
        "limitations": [
            "These focused software checks do not establish linguistic accuracy or independent model performance.",
            "Syllable behavior uses Cambridge-sourced UK/US pronunciations available for eight pilot words, including three-syllable animal, computer, and remember. The banana demonstration and conflicting-count cases use synthetic fixtures.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        type=Path,
        default=ROOT / "artifacts/pilot_baseline/tfidf_ovr_logistic.joblib",
    )
    args = parser.parse_args()
    if not args.model.is_file():
        parser.error(f"ML model artifact does not exist: {args.model}")
    try:
        report = run(args.model)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if not report["failed_checks"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
