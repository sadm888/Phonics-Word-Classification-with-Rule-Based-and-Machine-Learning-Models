"""Train a second character-ngram multi-label baseline on the frozen Phase 2 split.

This is a small-data exploratory comparison. It fits only on the train partition,
uses a fixed 0.5 probability threshold (no validation partition exists), and
scores the frozen test IDs once. It never changes labels or split assignments.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phonics_ml.contracts import CATEGORY_IDS, PREDICTION_SCHEMA_VERSION
from phonics_ml.evaluation import evaluate_predictions
from phonics_ml.normalization import normalize_word, normalize_word_id
from phonics_ml.splitting import (
    _is_verified,
    _load_jsonl,
    _record_id,
    validate_split_manifest,
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def categories_for(record: dict) -> set[str]:
    labels = {str(item["category"]) for item in record.get("annotations") or [] if item.get("category")}
    unknown = labels - set(CATEGORY_IDS)
    if unknown:
        raise ValueError(f"Unknown categories for {_record_id(record)}: {sorted(unknown)}")
    return labels


def run(dataset_path: Path, split_path: Path, output_dir: Path) -> dict:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.multiclass import OneVsRestClassifier
    from sklearn.naive_bayes import MultinomialNB
    from sklearn.preprocessing import MultiLabelBinarizer
    import joblib

    split_check = validate_split_manifest(dataset_path, split_path)
    if not split_check["valid"]:
        raise ValueError("Invalid split manifest: " + "; ".join(split_check["errors"]))
    manifest = json.loads(split_path.read_text(encoding="utf-8"))
    assignments = manifest["assignments"]
    if manifest.get("mode") != "50-50":
        raise ValueError("This baseline runner expects the frozen 50-50 pilot split.")

    records = _load_jsonl(dataset_path)
    by_id = {_record_id(record): record for record in records}
    if len(by_id) != len(records) or set(assignments) - set(by_id):
        raise ValueError("Dataset IDs do not match the split manifest.")
    selected = {rid: by_id[rid] for rid in assignments}
    if any(not _is_verified(record) for record in selected.values()):
        raise ValueError("Every selected pilot record must have reviewed annotations.")

    train = [selected[rid] for rid, part in assignments.items() if part == "train"]
    test = [selected[rid] for rid, part in assignments.items() if part == "test"]
    if not train or not test:
        raise ValueError("Train and test partitions must both be nonempty.")

    # The feature vocabulary and classifier are fitted from train records only.
    vectorizer = TfidfVectorizer(
        analyzer="char", ngram_range=(2, 5), lowercase=True,
        min_df=1, sublinear_tf=True,
    )
    x_train = vectorizer.fit_transform([normalize_word(record["word"]) for record in train])
    mlb = MultiLabelBinarizer(classes=list(CATEGORY_IDS))
    y_train = mlb.fit_transform([categories_for(record) for record in train])
    estimator = OneVsRestClassifier(MultinomialNB(alpha=1.0))
    estimator.fit(x_train, y_train)

    # The 50-50 pilot split has no validation set; retain the declared fixed threshold.
    thresholds = {category: 0.5 for category in CATEGORY_IDS}
    probabilities = estimator.predict_proba(
        vectorizer.transform([normalize_word(record["word"]) for record in test])
    )
    model_path = output_dir / "char_tfidf_ovr_multinomial_nb.joblib"
    predictions = []
    for record, row in zip(test, probabilities):
        scores = {category: float(row[index]) for index, category in enumerate(CATEGORY_IDS)}
        predictions.append({
            "prediction_schema_version": PREDICTION_SCHEMA_VERSION,
            "word_id": normalize_word_id(record, normalize_word(record["word"])),
            "input_word": str(record["word"]),
            "word": normalize_word(record["word"]),
            "categories": [category for category in CATEGORY_IDS if scores[category] >= 0.5],
            "category_scores": scores,
            "category_thresholds": thresholds,
            "annotations": [],
            "span_metrics_supported": False,
            "prediction_source": "ml_char_tfidf_ovr_multinomial_nb",
            "prediction_status": "candidate",
            "model_artifact": str(model_path),
        })

    metrics = evaluate_predictions(test, predictions, categories=CATEGORY_IDS, require_reviewed=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "vectorizer": vectorizer,
        "estimator": estimator,
        "mlb": mlb,
        "categories": list(CATEGORY_IDS),
        "thresholds": thresholds,
        "model": "character_tfidf_one_vs_rest_multinomial_nb",
        "split_manifest_sha256": sha256(split_path),
        "dataset_sha256": sha256(dataset_path),
    }, model_path)
    model_digest = sha256(model_path)
    for prediction in predictions:
        prediction["model_artifact_sha256"] = model_digest

    pred_path = output_dir / "nb_test_predictions.jsonl"
    pred_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in predictions),
        encoding="utf-8",
    )
    report = {
        "evidence_level": "single_review_exploratory_agreement_only",
        "model": "character_tfidf_one_vs_rest_multinomial_nb",
        "feature_analyzer": "character_ngrams_2_to_5",
        "split_mode": manifest["mode"],
        "split_seed": manifest.get("seed"),
        "threshold_source": "fixed_0.5_no_validation_set",
        "thresholds": thresholds,
        "train_word_count": len(train),
        "test_word_count": len(test),
        "train_ids": sorted(_record_id(record) for record in train),
        "test_ids": sorted(_record_id(record) for record in test),
        "dataset_sha256": sha256(dataset_path),
        "split_manifest_sha256": sha256(split_path),
        "model_artifact": str(model_path),
        "model_artifact_sha256": model_digest,
        "prediction_output": str(pred_path),
        "prediction_output_sha256": sha256(pred_path),
        "metrics": metrics,
        "limitations": [
            "The labels come from a single reviewer and are not independent gold labels.",
            "The 75-word test partition is small and is used here only for exploratory comparison.",
            "No validation partition exists; the threshold is fixed at 0.5 and was not tuned on test data.",
            "This word-level model does not predict spans; span metrics are not applicable.",
            "This baseline comparison does not establish model superiority or general accuracy.",
        ],
    }
    report_path = output_dir / "nb_evaluation.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("split_manifest", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    report = run(args.dataset, args.split_manifest, args.output_dir)
    metrics = report["metrics"]
    print(json.dumps({
        "model": report["model"],
        "test_word_count": metrics["word_count"],
        "exact_match": metrics["exact_match_accuracy"],
        "micro_f1": metrics["micro"]["f1"],
        "macro_f1": metrics["macro"]["f1"],
        "evidence_level": report["evidence_level"],
        "report": str(args.output_dir / "nb_evaluation.json"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
