"""Generate and verify ML candidates for supported words absent from training."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phonics_ml.contracts import CATEGORY_IDS  # noqa: E402
from phonics_ml.predictor import predict_many  # noqa: E402


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_jsonl(path: Path) -> list[dict]:
    records = []
    with path.open("r", encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"{path}: line {line_number} is not an object.")
            records.append(item)
    return records


def run(source_path: Path, train_path: Path, model_path: Path, output_path: Path) -> dict:
    source_records = _read_jsonl(source_path)
    train_words = {record["word"].strip().casefold() for record in _read_jsonl(train_path)}
    seen_words: set[str] = set()
    supported_records: list[dict] = []
    unsupported_count = 0
    train_overlap_count = 0
    for record in source_records:
        raw_word = record.get("word")
        if not isinstance(raw_word, str) or not re.fullmatch(r"[A-Za-z]+", raw_word.strip()):
            unsupported_count += 1
            continue
        word = raw_word.strip().casefold()
        if word in seen_words:
            raise ValueError(f"Duplicate source spelling: {word!r}.")
        seen_words.add(word)
        if word in train_words:
            train_overlap_count += 1
            continue
        supported_records.append({"word_id": record.get("word_id", word), "word": word})

    predictions = predict_many(supported_records, backend="ml", model_path=model_path)
    if len(predictions) != len(supported_records):
        raise ValueError("ML inference returned a different record count from its unseen inputs.")
    for source_record, prediction in zip(supported_records, predictions):
        if prediction["word_id"] != source_record["word_id"] or prediction["word"] != source_record["word"]:
            raise ValueError(f"ML output identity mismatch for {source_record['word_id']!r}.")
        if (
            prediction["prediction_status"] != "candidate"
            or prediction["prediction_source"] != "ml_tfidf_logistic"
            or prediction["span_metrics_supported"] is not False
            or prediction["annotations"] != []
            or set(prediction["category_scores"]) != set(CATEGORY_IDS)
            or len(prediction["model_artifact_sha256"]) != 64
        ):
            raise ValueError(f"ML provider contract failed for {source_record['word_id']!r}.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for prediction in predictions:
            stream.write(json.dumps(prediction, ensure_ascii=False, sort_keys=True) + "\n")

    report = {
        "phase": "Phase 6 unseen-word inference",
        "source_path": str(source_path),
        "source_sha256": _sha256(source_path),
        "train_path": str(train_path),
        "train_sha256": _sha256(train_path),
        "model_path": str(model_path),
        "model_sha256": _sha256(model_path),
        "source_record_count": len(source_records),
        "unsupported_spelling_count": unsupported_count,
        "training_spelling_overlap_count": train_overlap_count,
        "unseen_supported_word_count": len(predictions),
        "prediction_output": str(output_path),
        "prediction_output_sha256": _sha256(output_path),
        "accuracy_evaluated": False,
        "limitation": "No reviewed labels exist for these external words; this verifies inference contract only.",
    }
    manifest_path = output_path.with_suffix(output_path.suffix + ".manifest.json")
    report["manifest_path"] = str(manifest_path)
    manifest_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/normalized/lumi_grades_1_10.jsonl")
    parser.add_argument("--train", type=Path, default=ROOT / "data/splits/pilot_50_50/train.jsonl")
    parser.add_argument("--model", type=Path, default=ROOT / "artifacts/pilot_baseline/tfidf_ovr_logistic.joblib")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts/external_words/ml_lumi_unseen_predictions.jsonl",
    )
    args = parser.parse_args()
    try:
        report = run(args.source, args.train, args.model, args.output)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
