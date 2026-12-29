"""Word-level and exact category-aware span metrics for reviewed ground truth."""

from __future__ import annotations

import unicodedata
from typing import Any, Iterable

from .splitting import _is_verified


def _annotations(record: dict[str, Any]) -> list[dict[str, Any]]:
    value = record.get("annotations")
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{record.get('word_id', record.get('word'))}: annotations must be a list or null")
    if any(not isinstance(item, dict) for item in value):
        raise ValueError(f"{record.get('word_id', record.get('word'))}: each annotation must be an object")
    if any(not isinstance(item.get("category"), str) or not item["category"].strip() for item in value):
        raise ValueError(f"{record.get('word_id', record.get('word'))}: each annotation needs a non-empty category string")
    return value


def _word_id(record: dict[str, Any]) -> str:
    value = record.get("word_id") or record.get("id") or record.get("word")
    if value is None:
        raise ValueError("Prediction and ground-truth records need word_id, id, or word.")
    return str(value)


def _index_records(records: Iterable[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for record in records:
        rid = _word_id(record)
        if rid in indexed:
            raise ValueError(f"Duplicate {label} record ID: {rid}")
        indexed[rid] = record
    return indexed


def _category_set(record: dict[str, Any]) -> set[str]:
    categories = {str(a["category"]) for a in _annotations(record) if a.get("category")}
    declared = record.get("categories") or []
    if not isinstance(declared, list):
        raise ValueError(f"{_word_id(record)}: categories must be a list when provided.")
    if any(not isinstance(category, str) or not category.strip() for category in declared):
        raise ValueError(f"{_word_id(record)}: every declared category must be a non-empty string.")
    categories.update(str(c) for c in declared if c)
    return categories


def _span_set(record: dict[str, Any]) -> set[tuple[str, tuple[tuple[int, int], ...]]]:
    result = set()
    for annotation in _annotations(record):
        category = annotation.get("category")
        if not category:
            continue
        segments = annotation.get("segments")
        if segments is None and annotation.get("start") is not None and annotation.get("end") is not None:
            segments = [{"start": annotation["start"], "end": annotation["end"]}]
        if not isinstance(segments, list) or not segments:
            raise ValueError(f"{_word_id(record)}: annotation needs a non-empty segments list for span evaluation.")
        word = record.get("word")
        if not isinstance(word, str):
            raise ValueError(f"{_word_id(record)}: span evaluation requires a word string.")
        boundaries: list[tuple[int, int]] = []
        for segment in segments:
            if not isinstance(segment, dict):
                raise ValueError(f"{_word_id(record)}: span segment must be an object.")
            start, end = segment.get("start"), segment.get("end")
            if (
                not isinstance(start, int) or isinstance(start, bool)
                or not isinstance(end, int) or isinstance(end, bool)
                or start < 0 or end <= start or end > len(word)
            ):
                raise ValueError(f"{_word_id(record)}: span segment has invalid word boundaries.")
            if segment.get("text") is not None and segment["text"] != word[start:end]:
                raise ValueError(f"{_word_id(record)}: span segment text does not match its word boundaries.")
            boundaries.append((start, end))
        result.add((str(category), tuple(boundaries)))
    return result


def _prf(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def evaluate_predictions(
    ground_truth: Iterable[dict[str, Any]],
    predictions: Iterable[dict[str, Any]],
    *,
    categories: Iterable[str] | None = None,
    require_reviewed: bool = False,
) -> dict[str, Any]:
    """Evaluate predictions; exact span match requires category and boundaries.

    Ground truth should be human-reviewed/adjudicated. The function checks IDs
    but cannot establish that annotations are truly independent or gold.
    """
    truth_records = _index_records(ground_truth, "ground-truth")
    pred_records = _index_records(predictions, "prediction")
    if len(truth_records) == 0:
        raise ValueError("Ground-truth set is empty.")
    if set(truth_records) != set(pred_records):
        missing = sorted(set(truth_records) - set(pred_records))
        extra = sorted(set(pred_records) - set(truth_records))
        raise ValueError(f"Prediction IDs must equal ground truth IDs. Missing={missing[:10]}, extra={extra[:10]}")

    for rid, truth_record in truth_records.items():
        prediction = pred_records[rid]
        truth_word = unicodedata.normalize("NFKC", str(truth_record.get("word", ""))).casefold()
        prediction_word = unicodedata.normalize("NFKC", str(prediction.get("word", ""))).casefold()
        if not truth_word or truth_word != prediction_word:
            raise ValueError(f"Prediction spelling does not match ground truth for word ID {rid!r}.")
        if require_reviewed and not _is_verified(truth_record):
            raise ValueError(f"Ground-truth record {rid!r} is not fully reviewed.")

    category_names = sorted(set(categories or ()) | {
        c for r in truth_records.values() for c in _category_set(r)
    } | {c for r in pred_records.values() for c in _category_set(r)})
    per_category: dict[str, dict[str, float | int]] = {}
    total_tp = total_fp = total_fn = 0
    exact_words = 0
    for rid in truth_records:
        if _category_set(truth_records[rid]) == _category_set(pred_records[rid]):
            exact_words += 1
    for category in category_names:
        tp = fp = fn = 0
        for rid in truth_records:
            gold = category in _category_set(truth_records[rid])
            pred = category in _category_set(pred_records[rid])
            if gold and pred:
                tp += 1
            elif pred:
                fp += 1
            elif gold:
                fn += 1
        per_category[category] = _prf(tp, fp, fn)
        per_category[category]["support"] = tp + fn
        per_category[category]["tn"] = len(truth_records) - tp - fp - fn
        total_tp += tp
        total_fp += fp
        total_fn += fn

    spans_supported = all(r.get("span_metrics_supported", True) for r in pred_records.values())
    gold_spans = {rid: _span_set(r) for rid, r in truth_records.items()}
    pred_spans = {rid: _span_set(r) for rid, r in pred_records.items()}
    span_tp = sum(len(gold_spans[rid] & pred_spans[rid]) for rid in truth_records)
    span_fp = sum(len(pred_spans[rid] - gold_spans[rid]) for rid in truth_records)
    span_fn = sum(len(gold_spans[rid] - pred_spans[rid]) for rid in truth_records)
    per_category_span: dict[str, dict[str, float | int]] = {}
    for category in category_names:
        tp = fp = fn = 0
        for rid in truth_records:
            gold = {s for s in gold_spans[rid] if s[0] == category}
            pred = {s for s in pred_spans[rid] if s[0] == category}
            tp += len(gold & pred)
            fp += len(pred - gold)
            fn += len(gold - pred)
        per_category_span[category] = _prf(tp, fp, fn)
        per_category_span[category]["support"] = tp + fn

    micro = _prf(total_tp, total_fp, total_fn)
    span = _prf(span_tp, span_fp, span_fn)
    macro_precision = sum(float(x["precision"]) for x in per_category.values()) / len(category_names) if category_names else 0.0
    macro_recall = sum(float(x["recall"]) for x in per_category.values()) / len(category_names) if category_names else 0.0
    macro_f1 = sum(float(x["f1"]) for x in per_category.values()) / len(category_names) if category_names else 0.0
    return {
        "word_count": len(truth_records),
        "exact_match_accuracy": exact_words / len(truth_records),
        "micro": micro,
        "macro": {"precision": macro_precision, "recall": macro_recall, "f1": macro_f1},
        "per_category": per_category,
        "span_level": span if spans_supported else None,
        "per_category_span": per_category_span if spans_supported else None,
        "span_metric_note": (
            "A true positive requires exact category and exact boundaries for every segment."
            if spans_supported else "Not applicable: this system does not predict spans."
        ),
        "limitations": [
            "This calculation does not verify annotator independence or label quality.",
            "A word-level classifier that returns no spans has no meaningful span score; report span metrics as not applicable for that system rather than treating them as zero-performance span predictions.",
        ],
    }


def compare_systems(
    ground_truth: Iterable[dict[str, Any]],
    prediction_sets: dict[str, Iterable[dict[str, Any]]],
    *,
    categories: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Compare systems on exactly the same IDs; fail if any test set differs."""
    truth = list(ground_truth)
    expected_ids = {_word_id(r) for r in truth}
    result = {}
    for system_name, predictions in prediction_sets.items():
        pred_list = list(predictions)
        pred_ids = {_word_id(r) for r in pred_list}
        if pred_ids != expected_ids:
            raise ValueError(f"{system_name} did not predict the exact same test IDs as ground truth.")
        result[system_name] = evaluate_predictions(
            truth, pred_list, categories=categories, require_reviewed=True
        )
    return {"test_word_count": len(expected_ids), "systems": result}


def compare_to_pseudo_labels(
    pseudo_labels: Iterable[dict[str, Any]],
    prediction_sets: dict[str, Iterable[dict[str, Any]]],
    *,
    categories: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Report agreement with provisional labels without calling them ground truth."""
    pseudo = list(pseudo_labels)
    expected_ids = {_word_id(record) for record in pseudo}
    if not expected_ids:
        raise ValueError("Pseudo-label set is empty.")
    systems = {}
    for name, predictions in prediction_sets.items():
        prediction_list = list(predictions)
        if {_word_id(record) for record in prediction_list} != expected_ids:
            raise ValueError(f"{name} did not predict exactly the pseudo-label IDs.")
        systems[name] = evaluate_predictions(
            pseudo, prediction_list, categories=categories, require_reviewed=False
        )
    return {
        "record_count": len(expected_ids),
        "test_word_count": len(expected_ids),
        "reference_kind": "provisional_pseudo_labels",
        "interpretation": "Agreement with provisional machine-generated labels only; these metrics are not accuracy, human agreement, or gold-label evaluation.",
        "systems": systems,
    }


def prediction_disagreement_report(
    ground_truth: Iterable[dict[str, Any]],
    predictions: Iterable[dict[str, Any]],
    *,
    categories: Iterable[str] | None = None,
    require_reviewed: bool = False,
) -> dict[str, Any]:
    """List word/category disagreements without calling them verified errors."""
    truth_records = _index_records(ground_truth, "ground-truth")
    pred_records = _index_records(predictions, "prediction")
    if set(truth_records) != set(pred_records):
        missing = sorted(set(truth_records) - set(pred_records))
        extra = sorted(set(pred_records) - set(truth_records))
        raise ValueError(f"Prediction IDs differ from ground truth. Missing={missing[:10]}, extra={extra[:10]}")
    if not truth_records:
        raise ValueError("Ground-truth set is empty.")

    category_names = list(dict.fromkeys(categories or sorted({
        category
        for record in list(truth_records.values()) + list(pred_records.values())
        for category in _category_set(record)
    })))
    counts = {
        category: {"support": 0, "predicted": 0, "false_positive": 0, "false_negative": 0}
        for category in category_names
    }
    disagreements: list[dict[str, Any]] = []
    exact_matches = 0
    for record_id in sorted(truth_records):
        truth = truth_records[record_id]
        prediction = pred_records[record_id]
        truth_word = unicodedata.normalize("NFKC", str(truth.get("word", ""))).casefold()
        prediction_word = unicodedata.normalize("NFKC", str(prediction.get("word", ""))).casefold()
        if not truth_word or truth_word != prediction_word:
            raise ValueError(f"Prediction spelling does not match ground truth for word ID {record_id!r}.")
        if require_reviewed and not _is_verified(truth):
            raise ValueError(f"Ground-truth record {record_id!r} is not fully reviewed.")

        expected = _category_set(truth)
        predicted = _category_set(prediction)
        for category in category_names:
            counts[category]["support"] += category in expected
            counts[category]["predicted"] += category in predicted
            counts[category]["false_positive"] += category in predicted and category not in expected
            counts[category]["false_negative"] += category in expected and category not in predicted
        if expected == predicted:
            exact_matches += 1
            continue

        scores = prediction.get("category_scores")
        if not isinstance(scores, dict):
            scores = {}
        missing_categories = sorted(expected - predicted)
        extra_categories = sorted(predicted - expected)
        disagreements.append({
            "word_id": record_id,
            "word": truth["word"],
            "expected_categories": sorted(expected),
            "predicted_categories": sorted(predicted),
            "missed_categories": [
                {"category": category, "score": scores.get(category)}
                for category in missing_categories
            ],
            "extra_categories": [
                {"category": category, "score": scores.get(category)}
                for category in extra_categories
            ],
        })

    return {
        "record_count": len(truth_records),
        "exact_match_count": exact_matches,
        "label_disagreement_count": len(disagreements),
        "per_category": counts,
        "disagreements": disagreements,
        "limitations": [
            "Disagreements are measured against the supplied labels and do not establish which label or prediction is correct.",
            "The Phase 2 pilot labels have one review pass; this report is exploratory and is not an independent error audit.",
        ],
    }


def markdown_disagreement_report(report: dict[str, Any]) -> str:
    """Render a calculated, word-level disagreement report."""
    lines = [
        "# Pilot label and ML prediction disagreements",
        "",
        f"Records: {report['record_count']}",
        f"Exact category matches: {report['exact_match_count']}",
        f"Words with category disagreements: {report['label_disagreement_count']}",
        "",
        "These are disagreements with supplied pilot labels, not verified model errors.",
        "",
        "## Category totals",
        "",
        "| Category | Label support | Predicted | Extra predictions | Missed labels |",
        "|---|---:|---:|---:|---:|",
    ]
    for category, values in report["per_category"].items():
        lines.append(
            f"| {category} | {values['support']} | {values['predicted']} | "
            f"{values['false_positive']} | {values['false_negative']} |"
        )
    lines += ["", "## Word-level disagreements", "", "| ID | Word | Pilot labels | Model labels | Missed label (score) | Extra model label (score) |", "|---|---|---|---|---|---|"]
    for item in report["disagreements"]:
        missed = "; ".join(
            f"{value['category']} ({value['score']:.3f})" if isinstance(value.get("score"), (int, float)) else value["category"]
            for value in item["missed_categories"]
        ) or "—"
        extra = "; ".join(
            f"{value['category']} ({value['score']:.3f})" if isinstance(value.get("score"), (int, float)) else value["category"]
            for value in item["extra_categories"]
        ) or "—"
        lines.append(
            f"| {item['word_id']} | {item['word']} | "
            f"{', '.join(item['expected_categories']) or '—'} | "
            f"{', '.join(item['predicted_categories']) or '—'} | {missed} | {extra} |"
        )
    lines += ["", "## Limitations", ""]
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines) + "\n"


def markdown_report(comparison: dict[str, Any]) -> str:
    """Render calculated results; never inserts example/hardcoded metrics."""
    lines = ["# Classifier comparison", "", f"Test words: {comparison['test_word_count']}", ""]
    lines += ["| System | Exact match | Micro F1 | Macro F1 | Span F1 |", "|---|---:|---:|---:|---:|"]
    for name, metrics in comparison["systems"].items():
        span_f1 = metrics["span_level"]["f1"] if metrics["span_level"] is not None else None
        lines.append(
            f"| {name} | {metrics['exact_match_accuracy']:.3%} | "
            f"{metrics['micro']['f1']:.3%} | {metrics['macro']['f1']:.3%} | "
            f"{f'{span_f1:.3%}' if span_f1 is not None else 'N/A'} |"
        )
    lines.append("")
    lines.append("Span F1 is not applicable to systems whose output contains no spans.")
    return "\n".join(lines) + "\n"
