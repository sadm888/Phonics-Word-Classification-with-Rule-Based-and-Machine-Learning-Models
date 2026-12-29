"""Train the word-level TF-IDF/OvR logistic baseline without test leakage."""

from __future__ import annotations

import json
import hashlib
import math
from pathlib import Path
from typing import Any

from .contracts import CATEGORY_IDS, ML_INSTALL_HINT, PREDICTION_SCHEMA_VERSION
from .normalization import normalize_word, normalize_word_id
from .evaluation import (
    evaluate_predictions,
    markdown_disagreement_report,
    prediction_disagreement_report,
)
from .splitting import _is_verified, _load_jsonl, _record_id, validate_split_manifest


def _categories(record: dict[str, Any]) -> set[str]:
    result = set()
    for annotation in record.get("annotations") or []:
        if annotation.get("category"):
            result.add(str(annotation["category"]))
    unknown = result - set(CATEGORY_IDS)
    if unknown:
        raise ValueError(f"Unknown categories in {_record_id(record)}: {sorted(unknown)}")
    return result


def _best_thresholds(y_true: Any, probabilities: Any) -> dict[str, float]:
    """Select thresholds from validation only; ties choose the higher threshold."""
    thresholds: dict[str, float] = {}
    for column, category in enumerate(CATEGORY_IDS):
        candidates = [i / 100 for i in range(10, 91, 5)]
        best = (float("-inf"), 0.5)
        for threshold in candidates:
            predicted = probabilities[:, column] >= threshold
            actual = y_true[:, column].astype(bool)
            tp = int((predicted & actual).sum())
            fp = int((predicted & ~actual).sum())
            fn = int((~predicted & actual).sum())
            precision = tp / (tp + fp) if tp + fp else 0.0
            recall = tp / (tp + fn) if tp + fn else 0.0
            f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
            score = (f1, threshold)
            if score > best:
                best = score
        thresholds[category] = best[1]
    return thresholds


def predict_with_logistic(
    model_path: str | Path,
    input_path: str | Path,
) -> list[dict[str, Any]]:
    """Apply a saved word-level model to JSONL records without using labels."""
    try:
        import joblib
    except ImportError as exc:
        raise RuntimeError(f"ML inference requires scikit-learn and joblib. {ML_INSTALL_HINT}") from exc

    try:
        bundle = joblib.load(model_path)
    except ImportError as exc:
        raise RuntimeError(f"Loading this model requires scikit-learn and joblib. {ML_INSTALL_HINT}") from exc
    except Exception as exc:
        raise ValueError(f"Could not load ML model artifact {str(model_path)!r}: {exc}") from exc
    if not isinstance(bundle, dict):
        raise ValueError("Model artifact must contain a model bundle object.")
    vectorizer = bundle.get("vectorizer")
    estimator = bundle.get("estimator")
    categories = bundle.get("categories")
    thresholds = bundle.get("thresholds")
    if vectorizer is None or estimator is None or not hasattr(estimator, "predict_proba"):
        raise ValueError("Model artifact is missing a compatible vectorizer or probability estimator.")
    if (
        not isinstance(categories, list)
        or not categories
        or any(not isinstance(category, str) or category not in CATEGORY_IDS for category in categories)
        or len(categories) != len(set(categories))
    ):
        raise ValueError("Model artifact has an invalid category list.")
    if not isinstance(thresholds, dict) or set(thresholds) != set(categories):
        raise ValueError("Model artifact thresholds do not match its category list.")
    if any(
        isinstance(thresholds[category], bool)
        or not isinstance(thresholds[category], (int, float))
        or not math.isfinite(thresholds[category])
        or not 0 <= thresholds[category] <= 1
        for category in categories
    ):
        raise ValueError("Model artifact contains a threshold outside [0, 1].")

    records = _load_jsonl(input_path)
    ids: set[str] = set()
    words: list[str] = []
    record_ids: list[str] = []
    for line_number, record in enumerate(records, 1):
        raw_word = record.get("word")
        if not isinstance(raw_word, str) or not raw_word.strip():
            raise ValueError(f"Input record {line_number} must contain a non-empty word string.")
        try:
            word = normalize_word(raw_word)
        except ValueError as exc:
            raise ValueError(f"Input record {line_number} must contain one ASCII English word using letters a-z.") from exc
        record_id = normalize_word_id(record, word)
        if record_id in ids:
            raise ValueError(f"Duplicate input record ID: {record_id}")
        ids.add(record_id)
        record_ids.append(record_id)
        words.append(word)

    if not records:
        return []

    probabilities = estimator.predict_proba(vectorizer.transform(words))
    if len(probabilities) != len(records) or any(len(row) != len(categories) for row in probabilities):
        raise ValueError("Model output dimensions do not match the input records and categories.")

    artifact_sha256 = hashlib.sha256(Path(model_path).read_bytes()).hexdigest()
    predictions: list[dict[str, Any]] = []
    for record, record_id, word, row in zip(records, record_ids, words, probabilities):
        scores = {category: float(row[index]) for index, category in enumerate(categories)}
        if any(not math.isfinite(score) or not 0 <= score <= 1 for score in scores.values()):
            raise ValueError(f"Model returned an invalid category score for word ID {record_id!r}.")
        predictions.append({
            "prediction_schema_version": PREDICTION_SCHEMA_VERSION,
            "word_id": record_id,
            "input_word": str(record["word"]),
            "word": word,
            "categories": [category for category in categories if scores[category] >= thresholds[category]],
            "category_scores": scores,
            "annotations": [],
            "span_metrics_supported": False,
            "prediction_source": "ml_tfidf_logistic",
            "prediction_status": "candidate",
            "category_thresholds": dict(thresholds),
            "model_artifact": str(model_path),
            "model_artifact_sha256": artifact_sha256,
        })
    return predictions


def create_logistic_review_queue(
    model_path: str | Path,
    input_path: str | Path,
    predictions_path: str | Path,
    *,
    borderline_margin: float = 0.01,
) -> dict[str, Any]:
    """Rank candidate words by distance to saved category thresholds.

    The margin is a triage heuristic, not probability calibration or a claim
    that a nearby prediction is wrong.
    """
    if isinstance(borderline_margin, bool) or not isinstance(borderline_margin, (int, float)) or not 0 <= borderline_margin <= 1:
        raise ValueError("borderline_margin must be a number in [0, 1].")
    try:
        import joblib
    except ImportError as exc:
        raise RuntimeError(f"ML triage requires scikit-learn and joblib. {ML_INSTALL_HINT}") from exc
    try:
        bundle = joblib.load(model_path)
    except ImportError as exc:
        raise RuntimeError(f"Loading this model requires scikit-learn and joblib. {ML_INSTALL_HINT}") from exc
    if not isinstance(bundle, dict):
        raise ValueError("Model artifact must contain a model bundle object.")
    categories = bundle.get("categories")
    thresholds = bundle.get("thresholds")
    if not isinstance(categories, list) or not categories or any(not isinstance(c, str) or c not in CATEGORY_IDS for c in categories):
        raise ValueError("Model artifact has an invalid category list.")
    if len(categories) != len(set(categories)) or not isinstance(thresholds, dict) or set(thresholds) != set(categories):
        raise ValueError("Model artifact thresholds do not match its category list.")
    if any(
        isinstance(thresholds[category], bool)
        or not isinstance(thresholds[category], (int, float))
        or not 0 <= thresholds[category] <= 1
        for category in categories
    ):
        raise ValueError("Model artifact contains a threshold outside [0, 1].")

    input_records = _load_jsonl(input_path)
    prediction_records = _load_jsonl(predictions_path)
    inputs: dict[str, dict[str, Any]] = {}
    predictions: dict[str, dict[str, Any]] = {}
    for record in input_records:
        record_id = _record_id(record)
        if record_id in inputs:
            raise ValueError(f"Duplicate input record ID: {record_id}")
        inputs[record_id] = record
    for record in prediction_records:
        record_id = _record_id(record)
        if record_id in predictions:
            raise ValueError(f"Duplicate prediction record ID: {record_id}")
        predictions[record_id] = record
    if set(inputs) != set(predictions):
        missing = sorted(set(inputs) - set(predictions))
        extra = sorted(set(predictions) - set(inputs))
        raise ValueError(f"Prediction IDs differ from input. Missing={missing[:10]}, extra={extra[:10]}")

    items: list[dict[str, Any]] = []
    for record_id in sorted(inputs):
        record = inputs[record_id]
        prediction = predictions[record_id]
        word = record.get("word")
        if not isinstance(word, str) or not word.strip() or prediction.get("word") != word:
            raise ValueError(f"Prediction spelling does not match input for word ID {record_id!r}.")
        scores = prediction.get("category_scores")
        if not isinstance(scores, dict) or set(scores) != set(categories):
            raise ValueError(f"Prediction category scores do not match model categories for {record_id!r}.")
        for category in categories:
            score = scores[category]
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 1:
                raise ValueError(f"Invalid category score for {record_id!r}, {category!r}.")
        predicted_categories = prediction.get("categories")
        if (
            not isinstance(predicted_categories, list)
            or any(not isinstance(category, str) or category not in categories for category in predicted_categories)
        ):
            raise ValueError(f"Invalid predicted category list for {record_id!r}.")
        nearest = min(categories, key=lambda category: (abs(float(scores[category]) - float(thresholds[category])), categories.index(category)))
        margin = abs(float(scores[nearest]) - float(thresholds[nearest]))
        items.append({
            "review_priority": "borderline" if margin <= borderline_margin else "lower_priority",
            "threshold_margin": margin,
            "word_id": record_id,
            "word": word,
            "nearest_category": nearest,
            "category_score": float(scores[nearest]),
            "category_threshold": float(thresholds[nearest]),
            "predicted_categories": predicted_categories,
            "category_scores": {category: float(scores[category]) for category in categories},
            "grade_placements": record.get("grade_placements") or [],
            "learner_levels": record.get("learner_levels") or [],
            "word_source_refs": record.get("word_source_refs") or [],
            "review_status": record.get("review_status") or "unreviewed",
            "reviewer_label": "",
            "review_notes": "",
        })
    items.sort(key=lambda item: (item["threshold_margin"], item["word_id"]))
    for rank, item in enumerate(items, 1):
        item["review_rank"] = rank
    borderline_count = sum(item["review_priority"] == "borderline" for item in items)
    return {
        "model_artifact": str(model_path),
        "input_path": str(input_path),
        "prediction_path": str(predictions_path),
        "record_count": len(items),
        "borderline_margin": float(borderline_margin),
        "borderline_count": borderline_count,
        "lower_priority_count": len(items) - borderline_count,
        "limitations": [
            "Threshold distance is a review triage heuristic, not calibrated confidence.",
            "Model predictions remain suggestions; this output does not create or change reviewed annotations.",
        ],
        "items": items,
    }


def train_and_evaluate_logistic(
    dataset_path: str | Path,
    split_manifest_path: str | Path,
    output_dir: str | Path,
    *,
    seed: int = 42,
    ngram_range: tuple[int, int] = (2, 5),
    class_weight: str | None = "balanced",
) -> dict[str, Any]:
    """Fit on train only, tune thresholds on validation only, score test once.

    The 50-50 split has no validation set, so thresholds stay at 0.5. The test
    records are not passed to vectorizer/model fitting or threshold selection.
    """
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.multiclass import OneVsRestClassifier
        from sklearn.preprocessing import MultiLabelBinarizer
        import joblib
    except ImportError as exc:
        raise RuntimeError(f"Training requires scikit-learn and joblib. {ML_INSTALL_HINT}") from exc

    split_check = validate_split_manifest(dataset_path, split_manifest_path)
    if not split_check["valid"]:
        raise ValueError("Invalid split manifest: " + " ".join(split_check["errors"]))
    manifest = json.loads(Path(split_manifest_path).read_text(encoding="utf-8"))
    assignments = manifest.get("assignments", {})
    if manifest.get("mode") not in {"50-50", "50-25-25"}:
        raise ValueError("Unsupported or missing split mode in manifest.")
    if set(assignments.values()) - {"train", "validation", "test"}:
        raise ValueError("Split manifest has an invalid assignment.")
    if not any(v == "train" for v in assignments.values()) or not any(v == "test" for v in assignments.values()):
        raise ValueError("Split manifest must contain both train and test records.")

    input_bytes = Path(dataset_path).read_bytes()
    expected_hash = manifest.get("dataset_sha256")
    actual_hash = hashlib.sha256(input_bytes).hexdigest()
    if expected_hash and expected_hash != actual_hash:
        raise ValueError("Dataset content differs from the version used to create this split manifest. Reuse the saved dataset or create a new split.")
    loaded_records = _load_jsonl(dataset_path)
    records_by_id = {_record_id(r): r for r in loaded_records}
    missing = set(assignments) - set(records_by_id)
    if missing:
        raise ValueError(f"Split manifest references missing records: {sorted(missing)[:10]}")
    if len(records_by_id) != len(loaded_records):
        raise ValueError("Dataset contains duplicate record IDs.")
    selected = {rid: records_by_id[rid] for rid in assignments}
    unverified = [rid for rid, record in selected.items() if not _is_verified(record)]
    if unverified:
        raise ValueError(f"Training/evaluation input has unverified records: {unverified[:10]}")

    train_ids = [rid for rid, split in assignments.items() if split == "train"]
    validation_ids = [rid for rid, split in assignments.items() if split == "validation"]
    test_ids = [rid for rid, split in assignments.items() if split == "test"]
    if set(train_ids) & set(test_ids) or set(train_ids) & set(validation_ids) or set(validation_ids) & set(test_ids):
        raise ValueError("Split assignment overlap detected.")
    if manifest["mode"] == "50-50" and validation_ids:
        raise ValueError("50-50 manifest unexpectedly contains validation records.")

    train_records = [selected[rid] for rid in train_ids]
    validation_records = [selected[rid] for rid in validation_ids]
    test_records = [selected[rid] for rid in test_ids]
    if not train_records or not test_records:
        raise ValueError("Training and test sets must both be nonempty.")
    if manifest["mode"] == "50-25-25" and not validation_records:
        raise ValueError("The 50-25-25 mode requires a nonempty validation set for threshold selection.")

    # The following feature and target objects contain training records only.
    x_train_text = [normalize_word(r["word"]) for r in train_records]
    y_train_labels = [_categories(r) for r in train_records]
    mlb = MultiLabelBinarizer(classes=list(CATEGORY_IDS))
    y_train = mlb.fit_transform(y_train_labels)
    vectorizer = TfidfVectorizer(
        analyzer="char", ngram_range=ngram_range, lowercase=True,
        min_df=1, sublinear_tf=True,
    )
    x_train = vectorizer.fit_transform(x_train_text)
    estimator = OneVsRestClassifier(
        LogisticRegression(max_iter=2000, class_weight=class_weight, random_state=seed)
    )
    estimator.fit(x_train, y_train)

    thresholds = {category: 0.5 for category in CATEGORY_IDS}
    threshold_source = "fixed_0.5_no_validation_set"
    if validation_records:
        # Validation is used only after the estimator is fit on training data.
        x_validation = vectorizer.transform([normalize_word(r["word"]) for r in validation_records])
        y_validation = mlb.transform([_categories(r) for r in validation_records])
        validation_probabilities = estimator.predict_proba(x_validation)
        thresholds = _best_thresholds(y_validation, validation_probabilities)
        threshold_source = "validation_macro_per_category_f1"

    # Test is accessed only after model fitting and all threshold choices finish.
    x_test = vectorizer.transform([normalize_word(r["word"]) for r in test_records])
    test_probabilities = estimator.predict_proba(x_test)
    model_artifact_path = str(Path(output_dir) / "tfidf_ovr_logistic.joblib")
    predictions = []
    for record, row in zip(test_records, test_probabilities):
        scores = {category: float(row[i]) for i, category in enumerate(CATEGORY_IDS)}
        predicted_categories = [c for c in CATEGORY_IDS if scores[c] >= thresholds[c]]
        predictions.append({
            "prediction_schema_version": PREDICTION_SCHEMA_VERSION,
            "word_id": normalize_word_id(record, normalize_word(record["word"])),
            "input_word": str(record["word"]),
            "word": normalize_word(record["word"]),
            "categories": predicted_categories,
            "category_scores": scores,
            "annotations": [],
            "span_metrics_supported": False,
            "prediction_source": "ml_tfidf_logistic",
            "prediction_status": "candidate",
            "category_thresholds": dict(thresholds),
            "model_artifact": model_artifact_path,
        })
    metrics = evaluate_predictions(
        test_records, predictions, categories=CATEGORY_IDS, require_reviewed=True
    )
    metrics["span_level"] = None
    metrics["span_metric_note"] = "Not applicable: this word-level baseline does not predict spans."
    disagreement_report = prediction_disagreement_report(
        test_records, predictions, categories=CATEGORY_IDS, require_reviewed=True
    )

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    bundle_path = out / "tfidf_ovr_logistic.joblib"
    joblib.dump({
        "vectorizer": vectorizer,
        "estimator": estimator,
        "mlb": mlb,
        "categories": list(CATEGORY_IDS),
        "thresholds": thresholds,
        "split_manifest_mode": manifest["mode"],
        "split_seed": manifest["seed"],
    }, bundle_path)
    artifact_sha256 = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    for prediction in predictions:
        prediction["model_artifact_sha256"] = artifact_sha256
    with (out / "ml_test_predictions.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
        for prediction in predictions:
            stream.write(json.dumps(prediction, ensure_ascii=False, sort_keys=True) + "\n")
    disagreement_path = out / "ml_label_disagreements.json"
    disagreement_path.write_text(
        json.dumps(disagreement_report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out / "ml_label_disagreements.md").write_text(
        markdown_disagreement_report(disagreement_report), encoding="utf-8"
    )
    report = {
        "model": "character_tfidf_one_vs_rest_logistic_regression",
        "split_mode": manifest["mode"],
        "split_seed": manifest["seed"],
        "threshold_source": threshold_source,
        "thresholds": thresholds,
        "train_word_count": len(train_records),
        "validation_word_count": len(validation_records),
        "test_word_count": len(test_records),
        "train_ids": sorted(train_ids),
        "validation_ids": sorted(validation_ids),
        "test_ids": sorted(test_ids),
        "metrics": metrics,
        "model_artifact": str(bundle_path),
        "model_artifact_sha256": artifact_sha256,
        "label_disagreement_report": str(disagreement_path),
        "notes": [
            "Vectorizer and estimator were fit using training records only.",
            "Validation data, when present, was used only for per-category threshold selection.",
            "Test records were transformed and scored only after fit and threshold selection.",
            "This word-level model does not emit spans; span metrics are not applicable.",
            "The saved disagreement report lists differences from pilot labels, not verified model errors.",
        ],
    }
    (out / "ml_evaluation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
