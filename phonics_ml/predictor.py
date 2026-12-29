"""Stable in-process prediction API for the Phonics project."""

from __future__ import annotations

from pathlib import Path
import hashlib
import math
from typing import Any, Iterable

from .contracts import CATEGORY_IDS, ML_INSTALL_HINT, PREDICTION_SCHEMA_VERSION
from .normalization import normalize_word, normalize_word_id
from .rule_based import predict_records


def _load_ml_bundle(model_path: str | Path) -> dict[str, Any]:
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
    if not callable(getattr(vectorizer, "transform", None)) or not callable(
        getattr(estimator, "predict_proba", None)
    ):
        raise ValueError("Model artifact is missing a compatible vectorizer or estimator.")
    categories = bundle.get("categories")
    thresholds = bundle.get("thresholds")
    if (
        not isinstance(categories, list)
        or not categories
        or any(not isinstance(category, str) or category not in CATEGORY_IDS for category in categories)
    ):
        raise ValueError("Model artifact has an invalid category list.")
    if len(categories) != len(set(categories)) or not isinstance(thresholds, dict) or set(thresholds) != set(categories):
        raise ValueError("Model thresholds do not match the model categories.")
    if any(
        isinstance(thresholds[category], bool)
        or not isinstance(thresholds[category], (int, float))
        or not math.isfinite(thresholds[category])
        or not 0 <= thresholds[category] <= 1
        for category in categories
    ):
        raise ValueError("Model thresholds must be numbers in [0, 1].")
    return bundle


def _ml_predictions(records: list[dict[str, Any]], bundle: dict[str, Any]) -> list[dict[str, Any]]:
    words: list[str] = []
    ids: list[str] = []
    seen: set[str] = set()
    for index, record in enumerate(records, 1):
        if not isinstance(record, dict):
            raise ValueError(f"Record {index} must be an object.")
        if "pronunciation" in record:
            raise ValueError("The current ML backend uses spelling only and does not accept pronunciation records.")
        if "pronunciations" in record:
            supplied_pronunciations = record["pronunciations"]
            if not isinstance(supplied_pronunciations, list):
                raise ValueError(f"Record {index}: pronunciations must be a list when supplied.")
            if supplied_pronunciations:
                raise ValueError("The current ML backend uses spelling only and does not accept pronunciation records.")
        raw_word = record.get("word")
        if not isinstance(raw_word, str) or not raw_word.strip():
            raise ValueError(f"Record {index} must contain a non-empty word string.")
        try:
            word = normalize_word(raw_word)
        except ValueError as exc:
            raise ValueError(f"Record {index} must contain one ASCII English word using letters a-z.") from exc
        record_id = normalize_word_id(record, word)
        if record_id in seen:
            raise ValueError(f"Duplicate input word ID: {record_id!r}.")
        seen.add(record_id)
        words.append(word)
        ids.append(record_id)
    if not records:
        return []
    categories = bundle["categories"]
    thresholds = bundle["thresholds"]
    try:
        probabilities = bundle["estimator"].predict_proba(bundle["vectorizer"].transform(words))
        rows = list(probabilities)
    except Exception as exc:
        raise ValueError(f"ML model could not produce category scores: {exc}") from exc
    if len(rows) != len(records):
        raise ValueError("ML model output dimensions do not match the input words and saved categories.")
    output = []
    for record, record_id, word, row in zip(records, ids, words, rows):
        try:
            values = list(row)
        except TypeError as exc:
            raise ValueError("ML model output dimensions do not match the input words and saved categories.") from exc
        if len(values) != len(categories):
            raise ValueError("ML model output dimensions do not match the input words and saved categories.")
        try:
            scores = {category: float(values[index]) for index, category in enumerate(categories)}
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"ML model returned a non-numeric category score for word ID {record_id!r}.") from exc
        if any(not math.isfinite(score) or not 0 <= score <= 1 for score in scores.values()):
            raise ValueError(f"ML model returned an invalid category score for word ID {record_id!r}.")
        output.append({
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
        })
    return output


def predict_many(
    records: Iterable[dict[str, Any]],
    *,
    backend: str = "rules",
    model_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Predict a batch using `rules` or a saved `ml` artifact.

    Rule outputs include candidate spans and warnings. ML outputs include category
    scores but do not support spans. This API reports predictions, not verified labels.
    """
    if isinstance(records, (dict, str, bytes)):
        raise ValueError("records must be an iterable of word-record objects; use predict_word for one word.")
    try:
        values = list(records)
    except TypeError as exc:
        raise ValueError("records must be an iterable of word-record objects.") from exc
    if backend == "rules":
        if model_path is not None:
            raise ValueError("model_path is only valid with backend='ml'.")
        return predict_records(values)
    if backend == "ml":
        if model_path is None:
            raise ValueError("model_path is required with backend='ml'.")
        predictions = _ml_predictions(values, _load_ml_bundle(model_path))
        artifact_sha256 = hashlib.sha256(Path(model_path).read_bytes()).hexdigest()
        for prediction in predictions:
            prediction["model_artifact"] = str(model_path)
            prediction["model_artifact_sha256"] = artifact_sha256
        return predictions
    raise ValueError("backend must be 'rules' or 'ml'.")


def predict_word(
    word: str,
    *,
    word_id: str | None = None,
    pronunciations: list[dict[str, Any]] | None = None,
    backend: str = "rules",
    model_path: str | Path | None = None,
) -> dict[str, Any]:
    """Predict one English word string and retain its original input form."""
    record: dict[str, Any] = {"word": word}
    if word_id is not None:
        record["word_id"] = word_id
    if pronunciations is not None:
        record["pronunciations"] = pronunciations
    result = predict_many([record], backend=backend, model_path=model_path)
    return result[0]
