"""Compare rule, logistic, and Naive Bayes outputs on one frozen pilot test set."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phonics_ml.contracts import CATEGORY_IDS  # noqa: E402
from phonics_ml.evaluation import compare_systems, prediction_disagreement_report  # noqa: E402
from phonics_ml.splitting import _load_jsonl, _record_id, validate_split_manifest  # noqa: E402


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(dataset: Path, split: Path, rules: Path, logistic: Path, naive_bayes: Path, output: Path) -> dict:
    split_result = validate_split_manifest(dataset, split)
    if not split_result["valid"]:
        raise ValueError("Split validation failed: " + "; ".join(split_result["errors"]))
    manifest = json.loads(split.read_text(encoding="utf-8"))
    records = _load_jsonl(dataset)
    by_id = {_record_id(record): record for record in records}
    test_ids = {rid for rid, part in manifest["assignments"].items() if part == "test"}
    test_records = [by_id[rid] for rid in manifest["assignments"] if rid in test_ids]
    systems = {
        "rule_based": _load_jsonl(rules),
        "tfidf_ovr_logistic_regression": _load_jsonl(logistic),
        "tfidf_ovr_multinomial_nb": _load_jsonl(naive_bayes),
    }
    metrics = compare_systems(test_records, systems, categories=CATEGORY_IDS)
    coverage = {}
    disagreement_examples = {}
    expected_ids = {_record_id(record) for record in test_records}
    for name, predictions in systems.items():
        prediction_ids = {_record_id(prediction) for prediction in predictions}
        nonempty_predictions = sum(
            bool(prediction.get("categories") or [item.get("category") for item in prediction.get("annotations", [])])
            for prediction in predictions
        )
        predicted_category_count = sum(
            len(prediction.get("categories") or {item.get("category") for item in prediction.get("annotations", []) if item.get("category")})
            for prediction in predictions
        )
        coverage[name] = {
            "test_word_count": len(expected_ids),
            "prediction_id_count": len(prediction_ids & expected_ids),
            "id_coverage": len(prediction_ids & expected_ids) / len(expected_ids),
            "words_with_any_predicted_category": nonempty_predictions,
            "nonempty_prediction_rate": nonempty_predictions / len(expected_ids),
            "predicted_category_count": predicted_category_count,
        }
        disagreements = prediction_disagreement_report(
            test_records, predictions, categories=CATEGORY_IDS, require_reviewed=True
        )
        disagreement_examples[name] = {
            "total_word_disagreements": disagreements["label_disagreement_count"],
            "examples_limit": 10,
            "examples": disagreements["disagreements"][:10],
            "interpretation": "Disagreement with single-review labels; these examples do not identify which side is correct.",
        }

    result = {
        "evidence_level": "single_review_exploratory_agreement_only",
        "reference_kind": "single_review_pilot_labels",
        "dataset_sha256": sha256(dataset),
        "split_manifest_sha256": sha256(split),
        "python_version": platform.python_version(),
        "test_word_count": metrics["test_word_count"],
        "test_ids": sorted(test_ids),
        "system_prediction_paths": {
            "rule_based": str(rules),
            "tfidf_ovr_logistic_regression": str(logistic),
            "tfidf_ovr_multinomial_nb": str(naive_bayes),
        },
        "system_prediction_sha256": {
            "rule_based": sha256(rules),
            "tfidf_ovr_logistic_regression": sha256(logistic),
            "tfidf_ovr_multinomial_nb": sha256(naive_bayes),
        },
        "coverage_by_system": coverage,
        "label_disagreement_examples_by_system": disagreement_examples,
        "systems": metrics["systems"],
        "limitations": [
            "The reference labels were produced by one reviewer and are not independent gold labels.",
            "All three systems use the same 75 frozen test IDs; this does not make the reference labels independent.",
            "Both ML baselines use fixed 0.5 thresholds because the split has no validation partition.",
            "The multinomial Naive Bayes baseline predicts no categories at the fixed threshold on this split.",
            "These results are exploratory agreement only, not accuracy evidence or a basis for superiority claims.",
        ],
    }
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = output.with_suffix(".md")
    rows = [
        "# Phase 6 exploratory baseline comparison",
        "",
        f"**Test words:** {result['test_word_count']}  ",
        f"**Python:** {result['python_version']}  ",
        "**Evidence level:** single-review exploratory agreement only",
        "",
        "**Compare command:** `python scripts/compare_baselines.py data/pilot_single_reviewed.jsonl data/splits/pilot_50_50/split_assignments.json artifacts/pilot_test/rule_test_predictions.jsonl artifacts/pilot_baseline/ml_test_predictions.jsonl artifacts/pilot_baselines/nb_test_predictions.jsonl reports/release_all_baselines.json`",
        "",
        "| System | ID coverage | Words with any category | Exact match | Micro F1 | Macro F1 | Span F1 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, system in result["systems"].items():
        span = system["span_level"]
        span_text = f"{span['f1']:.3%}" if span is not None else "N/A"
        system_coverage = result["coverage_by_system"][name]
        rows.append(
            f"| {name} | {system_coverage['id_coverage']:.1%} | "
            f"{system_coverage['words_with_any_predicted_category']}/{system_coverage['test_word_count']} "
            f"({system_coverage['nonempty_prediction_rate']:.1%}) | {system['exact_match_accuracy']:.3%} | "
            f"{system['micro']['f1']:.3%} | {system['macro']['f1']:.3%} | {span_text} |"
        )
    rows += ["", "## Sample disagreements with the single-review labels", ""]
    for name, detail in result["label_disagreement_examples_by_system"].items():
        rows += [
            f"### {name}",
            "",
            f"Total words with a category-set disagreement: {detail['total_word_disagreements']}. "
            f"Showing up to {detail['examples_limit']} examples, ordered by word ID.",
            "",
        ]
        if not detail["examples"]:
            rows += ["No category-set disagreements on these labels.", ""]
            continue
        for example in detail["examples"]:
            expected = ", ".join(example["expected_categories"]) or "(none)"
            predicted = ", ".join(example["predicted_categories"]) or "(none)"
            rows.append(
                f"- `{example['word']}` (`{example['word_id']}`): label categories `{expected}`; "
                f"predicted categories `{predicted}`."
            )
        rows.append("")
    rows += [
        "",
        "The test IDs are identical across systems. Span F1 is not applicable to either word-level ML model.",
        "The Naive Bayes model produced no categories at its fixed 0.5 threshold. The split has no validation partition, so thresholds were not tuned.",
        "",
        "These values and examples measure agreement with a single-review pilot, not independent accuracy or system superiority. A disagreement is not a verified error. See the JSON sidecar for per-category metrics, IDs, hashes, and structured examples.",
    ]
    markdown_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("split_manifest", type=Path)
    parser.add_argument("rule_predictions", type=Path)
    parser.add_argument("logistic_predictions", type=Path)
    parser.add_argument("naive_bayes_predictions", type=Path)
    parser.add_argument("output_json", type=Path)
    args = parser.parse_args()
    result = run(
        args.dataset, args.split_manifest, args.rule_predictions,
        args.logistic_predictions, args.naive_bayes_predictions, args.output_json,
    )
    print(json.dumps({
        "test_word_count": result["test_word_count"],
        "evidence_level": result["evidence_level"],
        "systems": {
            name: {
                "exact_match": metrics["exact_match_accuracy"],
                "micro_f1": metrics["micro"]["f1"],
                "macro_f1": metrics["macro"]["f1"],
                "id_coverage": result["coverage_by_system"][name]["id_coverage"],
                "nonempty_prediction_rate": result["coverage_by_system"][name]["nonempty_prediction_rate"],
            }
            for name, metrics in result["systems"].items()
        },
        "report": str(args.output_json),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
