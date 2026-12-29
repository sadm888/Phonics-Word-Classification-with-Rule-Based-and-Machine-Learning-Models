"""Command-line tools for phonics word analysis and dataset workflows."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from . import __version__
from .agreement import compare_reviewers, markdown_agreement_report
from .adjudication import create_adjudication_worksheet, export_adjudicated_records, worksheet_summary
from .candidate_merge import merge_candidate_files
from .coverage import enrich_pilot_metadata, markdown_coverage_report, pilot_source_coverage
from .evaluation import compare_systems, compare_to_pseudo_labels, markdown_report
from .guide import annotation_guide_evidence
from .data_quality import markdown_quality_report, validate_dataset
from .pilot import markdown_pilot_status, summarize_pilot
from .pilot_closeout_report import create_phase1_closeout_report, markdown_phase1_closeout_report
from .review_readiness_report import create_phase3_readiness_report, markdown_phase3_readiness_report
from .predictor import predict_word
from .rule_based import predict_records
from .source_ingest import import_vocabulary_source
from .source_candidates import validate_source_candidate_file
from .source_manifest import markdown_source_manifest_report, verify_source_manifest
from .source_overlap import markdown_overlap_report, source_overlap_report
from .single_review import export_single_review_records
from .search import build_search_index, lookup_word, search_words, suggest_prefix, verify_search_index
from .splitting import create_split_files, validate_split_manifest, _load_jsonl
from .training import create_logistic_review_queue, predict_with_logistic, train_and_evaluate_logistic


def _write_json(path: str, value: object) -> None:
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_jsonl(path: str, records: list[dict]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in records),
        encoding="utf-8",
    )


def _format_word_prediction(result: dict) -> str:
    labels = {
        "cv": "CV", "vc": "VC", "cvc": "CVC", "cvcc": "CVCC",
        "consonant_digraph": "Consonant digraph", "consonant_blend": "Consonant blend",
        "magic_e": "Magic E", "vowel_team": "Vowel team",
        "consonant_le": "Consonant-le", "multisyllabic": "Multisyllabic",
    }
    lines = [
        f"Input: {result.get('input_word', result['word'])}",
        f"Normalized word: {result['word']}",
        f"Provider: {result.get('prediction_source', 'unknown')}",
        f"Status: {result.get('prediction_status', 'candidate')}",
    ]
    annotations = result.get("annotations") or []
    if annotations:
        lines.append("Candidate categories:")
        for annotation in annotations:
            category = labels.get(annotation.get("category"), annotation.get("category", "unknown"))
            segments = annotation.get("segments") or []
            spans = ", ".join(
                f"{segment.get('text', '')} [{segment.get('start')}:{segment.get('end')})"
                for segment in segments
            ) or "span unavailable"
            lines.append(f"  - {category}: {annotation.get('matched_pattern', '')} — {spans}")
            lines.append(f"    Status: {annotation.get('verification_status', 'candidate')}; method: {annotation.get('annotation_method', 'unknown')}")
            variant_id = annotation.get("pronunciation_variant_id")
            if variant_id:
                lines.append(f"    Pronunciation variant: {variant_id}")
            if annotation.get("rationale"):
                lines.append(f"    {annotation['rationale']}")
            for note in annotation.get("ambiguity_notes") or []:
                lines.append(f"    Note: {note}")
        if any(item.get("category") == "vowel_team" for item in annotations):
            lines.append("Vowel Team membership follows the project's spelling inventory; it does not claim every listed pattern has the same sound.")
    elif result.get("prediction_source") == "ml_tfidf_logistic":
        predicted = result.get("categories") or []
        lines.append("Predicted categories: " + (", ".join(labels.get(item, item) for item in predicted) if predicted else "none crossed the saved thresholds"))
        lines.append("Category scores:")
        for category, score in sorted((result.get("category_scores") or {}).items()):
            threshold = (result.get("category_thresholds") or {}).get(category)
            threshold_text = f" (threshold {threshold:.3f})" if isinstance(threshold, (int, float)) else ""
            lines.append(f"  - {labels.get(category, category)}: {score:.3f}{threshold_text}")
        if result.get("model_artifact"):
            lines.append(f"Model artifact: {result['model_artifact']}")
        if result.get("model_artifact_sha256"):
            lines.append(f"Artifact SHA-256: {result['model_artifact_sha256']}")
        lines.append("Span support: unavailable for this ML model.")
        lines.append("Model output is experimental, not a verified label; accuracy has not been established.")
    else:
        lines.append("No category candidates generated.")
    pronunciations = result.get("pronunciations") or []
    if pronunciations:
        lines.append("Pronunciation evidence:")
        for variant in pronunciations:
            dialect = variant.get("dialect") or variant.get("variety")
            count = variant.get("syllable_count")
            syllables = f"; syllables: {count}" if count is not None else ""
            lines.append(
                f"  - {variant.get('id')}: {dialect}; {variant.get('transcription_system')} "
                f"{variant.get('transcription')}; source {variant.get('source_id')} "
                f"({variant.get('source_version')}){syllables}"
            )
    for warning in result.get("warnings") or []:
        lines.append(f"Warning: {warning}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="phonics-ml")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    split = commands.add_parser("split", help="Create reproducible grouped train/test or train/validation/test files.")
    split.add_argument("dataset", help="Reviewed JSONL dataset")
    split.add_argument("output_dir")
    split.add_argument("--mode", choices=("50-50", "50-25-25"), default="50-50")
    split.add_argument("--seed", type=int, default=42)
    split.add_argument("--allow-unverified", action="store_true", help="Exploratory only; output is not suitable for gold evaluation.")

    split_check = commands.add_parser("validate-split", help="Validate a saved split manifest against its dataset and leakage groups.")
    split_check.add_argument("dataset", help="Exact dataset file used to create the split")
    split_check.add_argument("manifest", help="Saved split_assignments.json")
    split_check.add_argument("--output", required=True, help="JSON validation report path")

    rule = commands.add_parser("predict-rules", help="Generate transparent rule-based candidate predictions from word JSONL.")
    rule.add_argument("input", help="JSONL records with word and optional pronunciation metadata")
    rule.add_argument("output", help="Output prediction JSONL")

    analyze_word = commands.add_parser("analyze-word", help="Analyze one English word without preparing a JSONL file.")
    analyze_word.add_argument("word", help="One ASCII English word (letters a-z)")
    analyze_word.add_argument("--backend", choices=("rules", "ml"), default="rules", help="Rules are the default; ML is experimental.")
    analyze_word.add_argument("--model", help="Saved ML artifact; required with --backend ml")
    analyze_word.add_argument("--format", choices=("text", "json"), default="text", help="Human-readable or machine-readable output")
    analyze_word.add_argument("--pronunciations-json", help="JSON file containing a pronunciation array or an object with a pronunciations array; rules backend only")

    search_build = commands.add_parser("build-search-index", help="Build a local SQLite word catalog and prefix trie from source candidates.")
    search_build.add_argument("catalog", help="Merged normalized source-candidate JSONL")
    search_build.add_argument("--registry", required=True, help="Source registry CSV used to check provenance")
    search_build.add_argument("--output", required=True, help="SQLite search index output path")

    search_verify = commands.add_parser("verify-search-index", help="Check a search index against its catalog and registry hashes.")
    search_verify.add_argument("index", help="SQLite search index")
    search_verify.add_argument("--catalog", required=True, help="Current merged candidate JSONL")
    search_verify.add_argument("--registry", required=True, help="Current source registry CSV")

    search_lookup = commands.add_parser("lookup-word", help="Look up candidate vocabulary provenance in a local search index.")
    search_lookup.add_argument("index", help="SQLite search index")
    search_lookup.add_argument("word", help="One source-catalog spelling")
    search_lookup.add_argument("--format", choices=("text", "json"), default="text")
    search_lookup.add_argument("--analyze", action="store_true", help="Also call the Phase 4 prediction API for this word")
    search_lookup.add_argument("--backend", choices=("rules", "ml"), default="rules", help="Prediction provider used with --analyze")
    search_lookup.add_argument("--model", help="Saved ML artifact; required with --analyze --backend ml")

    search_suggest = commands.add_parser("suggest", help="Autocomplete a word prefix from the disk-backed trie.")
    search_suggest.add_argument("index", help="SQLite search index")
    search_suggest.add_argument("prefix", help="Non-empty English spelling prefix")
    search_suggest.add_argument("--limit", type=int, default=10, help="Maximum suggestions (1–100)")
    search_suggest.add_argument("--format", choices=("text", "json"), default="text")

    search_query = commands.add_parser("search-words", help="Search candidate words by prefix, source metadata, frequency observations, or rule candidates.")
    search_query.add_argument("index", help="SQLite search index")
    search_query.add_argument("--prefix", help="Optional spelling prefix")
    search_query.add_argument("--source", dest="source_id", help="Exact source ID")
    search_query.add_argument("--grade-source", dest="grade_source_id", help="Exact source ID for a grade placement")
    search_query.add_argument("--grade-system", help="Exact source-native grade system")
    search_query.add_argument("--grade", dest="grade_value", help="Exact source-native grade or grade band")
    search_query.add_argument("--learner-source", dest="learner_source_id", help="Exact source ID for a learner level")
    search_query.add_argument("--learner-system", help="Exact learner-level system, such as CEFR")
    search_query.add_argument("--learner-level", help="Exact source-native learner level")
    search_query.add_argument("--frequency-source", dest="frequency_source_id", help="Exact source ID for a frequency observation")
    search_query.add_argument("--frequency-measure", help="Exact source-native frequency measure")
    search_query.add_argument("--frequency-context", help="Exact frequency context, such as POS")
    search_query.add_argument("--frequency-min", type=float, help="Minimum numeric frequency value")
    search_query.add_argument("--frequency-max", type=float, help="Maximum numeric frequency value")
    search_query.add_argument("--frequency-order", choices=("asc", "desc"), help="Order by one exact source/measure/context frequency (requires all three selectors)")
    search_query.add_argument("--category", help="Rule-generated candidate category ID")
    search_query.add_argument("--pattern", help="Exact rule-generated matched pattern")
    search_query.add_argument("--limit", type=int, default=50, help="Maximum results (1–100)")
    search_query.add_argument("--format", choices=("text", "json"), default="text")

    validate = commands.add_parser("validate-data", help="Validate JSONL structure and report data coverage/provenance counts.")
    validate.add_argument("dataset", help="Candidate or reviewed phonics JSONL")
    validate.add_argument("--registry", help="Optional source_registry.csv for source-reference checks")
    validate.add_argument("--output", required=True, help="JSON quality report path")

    agreement = commands.add_parser("agreement", help="Compare two completed reviewer JSONL files.")
    agreement.add_argument("reviewer_a", help="Completed Reviewer A JSONL")
    agreement.add_argument("reviewer_b", help="Completed Reviewer B JSONL")
    agreement.add_argument("--guide", default="annotation_guide.md", help="Guide version used by both reviewer files")
    agreement.add_argument("--output", required=True, help="JSON agreement report path")

    pilot_status = commands.add_parser("pilot-status", help="Check ten-category pilot file alignment and reviewer progress.")
    pilot_status.add_argument("candidate", help="Ten-category candidate pool JSONL")
    pilot_status.add_argument("reviewer_a", help="Reviewer A template or completed JSONL")
    pilot_status.add_argument("reviewer_b", help="Reviewer B template or completed JSONL")
    pilot_status.add_argument("--guide", default="annotation_guide.md", help="Guide version used by this review round")
    pilot_status.add_argument("--output", required=True, help="JSON pilot status report path")

    phase1_closeout = commands.add_parser("phase1-closeout", help="Aggregate Phase 1 review, agreement, and adjudicated-data completion gates.")
    phase1_closeout.add_argument("candidate", help="Ten-category pilot candidate JSONL")
    phase1_closeout.add_argument("reviewer_a", help="Reviewer A template or completed JSONL")
    phase1_closeout.add_argument("reviewer_b", help="Reviewer B template or completed JSONL")
    phase1_closeout.add_argument("--adjudicated", help="Optional adjudicated pilot JSONL to validate")
    phase1_closeout.add_argument("--reviewed-data", dest="adjudicated", help="Final single-reviewer or adjudicated pilot JSONL (alias for --adjudicated)")
    phase1_closeout.add_argument("--registry", help="Optional source registry for adjudicated-data provenance checks")
    phase1_closeout.add_argument("--guide", default="annotation_guide.md", help="Frozen annotation guide used for this review round")
    phase1_closeout.add_argument("--single-reviewer", choices=("reviewer_a", "reviewer_b"), help="Use the documented one-reviewer limitation protocol")
    phase1_closeout.add_argument("--limitation-note", help="Required written limitation when using --single-reviewer")
    phase1_closeout.add_argument("--output", required=True, help="JSON closeout report path")

    phase3_readiness = commands.add_parser("phase3-readiness", help="Check independent Phase 3 review, adjudication, and split gates.")
    phase3_readiness.add_argument("candidate", help="Frozen Phase 3 candidate JSONL")
    phase3_readiness.add_argument("reviewer_a", help="Reviewer A JSONL")
    phase3_readiness.add_argument("reviewer_b", help="Reviewer B JSONL")
    phase3_readiness.add_argument("--adjudicated", help="Optional adjudicated Phase 3 JSONL")
    phase3_readiness.add_argument("--split-manifest", help="Optional split assignment manifest")
    phase3_readiness.add_argument("--guide", default="annotation_guide.md")
    phase3_readiness.add_argument("--registry", help="Optional source registry CSV")
    phase3_readiness.add_argument("--output", required=True, help="JSON readiness report path")

    adjudicate = commands.add_parser("adjudication-sheet", help="Create a human-editable worksheet from two reviewer passes.")
    adjudicate.add_argument("reviewer_a", help="Completed Reviewer A JSONL")
    adjudicate.add_argument("reviewer_b", help="Completed Reviewer B JSONL")
    adjudicate.add_argument("--guide", default="annotation_guide.md", help="Guide version used by both reviewer files")
    adjudicate.add_argument("--output", required=True, help="Adjudication worksheet JSONL path")

    export_adjudicated = commands.add_parser("export-adjudicated", help="Export explicitly resolved worksheet rows to the canonical dataset schema.")
    export_adjudicated.add_argument("candidate", help="Original ten-category candidate pool JSONL")
    export_adjudicated.add_argument("worksheet", help="Human-edited adjudication worksheet JSONL")
    export_adjudicated.add_argument("--adjudicator", required=True, help="Adjudicator name or stable project ID")
    export_adjudicated.add_argument("--date", help="Adjudication date in YYYY-MM-DD format (defaults to today)")
    export_adjudicated.add_argument("--guide", default="annotation_guide.md", help="Frozen annotation guide used for adjudication")
    export_adjudicated.add_argument("--output", required=True, help="Canonical adjudicated dataset JSONL path")

    export_single_review = commands.add_parser("export-single-review", help="Export one fully reviewed pass with an explicit single-reviewer limitation.")
    export_single_review.add_argument("candidate", help="Original ten-category candidate pool JSONL")
    export_single_review.add_argument("reviewer", help="One completed reviewer JSONL")
    export_single_review.add_argument("--reviewer-id", required=True, help="Reviewer name or stable project ID")
    export_single_review.add_argument("--limitation-note", required=True, help="Document why independent review/adjudication was not available")
    export_single_review.add_argument("--date", help="Review date in YYYY-MM-DD format (defaults to today)")
    export_single_review.add_argument("--guide", default="annotation_guide.md", help="Frozen annotation guide used for this review")
    export_single_review.add_argument("--output", required=True, help="Human-reviewed dataset JSONL path")

    ingest = commands.add_parser("ingest-source", help="Import a local source file using explicit schema/field mappings.")
    ingest.add_argument("input", help="Local downloaded source file")
    ingest.add_argument("--format", choices=("csv", "tsv", "txt", "json", "jsonl"), required=True)
    ingest.add_argument("--source-id", required=True, help="source_id from data/source_registry.csv")
    ingest.add_argument("--registry", required=True, help="Source registry CSV")
    ingest.add_argument("--manifest", required=True, help="Verified data/raw/source_manifest.json acquisition manifest")
    ingest.add_argument("--word-field", default="word", help="Word field name/path for structured formats")
    ingest.add_argument("--records-path", help="Dot/index path to the records array in a JSON document")
    ingest.add_argument("--grade-field", help="Optional source-specific grade field/path")
    ingest.add_argument("--grade-system", help="Required label for the source's native grade system")
    ingest.add_argument("--include-grade", action="append", help="Keep only rows with this exact source-native grade value; may be repeated")
    ingest.add_argument("--learner-level-field", help="Optional learner-level field/path")
    ingest.add_argument("--learner-level-system", help="Required label, such as CEFR, when importing learner levels")
    ingest.add_argument("--frequency-field", help="Optional frequency field/path")
    ingest.add_argument("--frequency-measure", help="Required label for the source frequency measure")
    ingest.add_argument("--frequency-context-field", help="Optional field/path retained as frequency observation context")
    ingest.add_argument("--output", required=True, help="Normalized unreviewed candidate JSONL path")

    merge = commands.add_parser("merge-candidates", help="Merge unreviewed source candidate JSONL files with provenance preserved.")
    merge.add_argument("inputs", nargs="+", help="Normalized unreviewed candidate JSONL files")
    merge.add_argument("--registry", required=True, help="Source registry CSV; all word-source references must be registered")
    merge.add_argument("--output", required=True, help="Merged candidate JSONL path")

    validate_candidates = commands.add_parser("validate-source-candidates", help="Validate one imported unreviewed candidate file against the source registry.")
    validate_candidates.add_argument("input", help="Imported source candidate JSONL")
    validate_candidates.add_argument("--registry", required=True, help="Source registry CSV")
    validate_candidates.add_argument("--output", required=True, help="JSON validation report path")

    verify_sources = commands.add_parser("verify-source-manifest", help="Check local source files against their SHA-256 acquisition manifest.")
    verify_sources.add_argument("manifest", help="data/raw/source_manifest.json")
    verify_sources.add_argument("--registry", help="Optional source_registry.csv to check source IDs")
    verify_sources.add_argument("--output", required=True, help="JSON integrity report path")

    overlap = commands.add_parser("source-overlap", help="Report pairwise word overlap across source-specific candidate files.")
    overlap.add_argument("inputs", nargs="+", help="One normalized candidate JSONL per source ID")
    overlap.add_argument("--registry", required=True, help="Source registry CSV")
    overlap.add_argument("--output", required=True, help="JSON overlap report path")

    coverage = commands.add_parser("pilot-coverage", help="Report source/grade/level/frequency coverage of the blank pilot.")
    coverage.add_argument("pilot", help="Ten-category pilot candidate JSONL")
    coverage.add_argument("source_inputs", nargs="+", help="Imported or merged unreviewed source candidate JSONL")
    coverage.add_argument("--registry", required=True, help="Source registry CSV")
    coverage.add_argument("--output", required=True, help="JSON pilot-coverage report path")

    enrich_pilot = commands.add_parser("enrich-pilot-metadata", help="Attach verified source metadata to pilot candidates without adding phonics labels.")
    enrich_pilot.add_argument("pilot", help="Pilot candidate JSONL")
    enrich_pilot.add_argument("source_candidates", help="Validated merged source candidate JSONL")
    enrich_pilot.add_argument("--registry", required=True, help="Source registry CSV")
    enrich_pilot.add_argument("--output", required=True, help="Source-enriched pilot candidate JSONL")

    train = commands.add_parser("train-logistic", help="Fit TF-IDF/OvR logistic using train only; validation tunes thresholds; test is scored last.")
    train.add_argument("dataset")
    train.add_argument("split_manifest")
    train.add_argument("output_dir")
    train.add_argument("--seed", type=int, default=42)

    predict_ml = commands.add_parser("predict-logistic", help="Apply a saved word-level ML model to JSONL words.")
    predict_ml.add_argument("model", help="Saved tfidf_ovr_logistic.joblib model bundle")
    predict_ml.add_argument("input", help="JSONL records with unique IDs and non-empty word strings")
    predict_ml.add_argument("output", help="Output prediction JSONL")

    triage_ml = commands.add_parser("triage-logistic", help="Rank ML suggestions by distance to saved category thresholds.")
    triage_ml.add_argument("model", help="Saved tfidf_ovr_logistic.joblib model bundle")
    triage_ml.add_argument("input", help="Original candidate JSONL with metadata")
    triage_ml.add_argument("predictions", help="Matching predict-logistic output JSONL")
    triage_ml.add_argument("output", help="Review-priority CSV output")
    triage_ml.add_argument("--borderline-margin", type=float, default=0.01)

    compare = commands.add_parser("compare", help="Compare rule/ML/hybrid prediction JSONL on identical reviewed test IDs.")
    compare.add_argument("ground_truth")
    compare.add_argument("--rule", required=True)
    compare.add_argument("--ml", required=True)
    compare.add_argument("--hybrid", help="Optional hybrid prediction JSONL")
    compare.add_argument("--output", required=True)

    pseudo_compare = commands.add_parser("compare-pseudo", help="Report agreement with provisional machine-generated labels (not accuracy).")
    pseudo_compare.add_argument("pseudo_labels")
    pseudo_compare.add_argument("--rule", required=True)
    pseudo_compare.add_argument("--ml", required=True)
    pseudo_compare.add_argument("--output", required=True)

    args = parser.parse_args()
    if args.command == "split":
        manifest = create_split_files(
            args.dataset, args.output_dir, mode=args.mode, seed=args.seed,
            require_verified=not args.allow_unverified,
        )
        print(json.dumps({
            "mode": manifest["mode"],
            "seed": manifest["seed"],
            "split_record_counts": manifest["split_record_counts"],
            "category_distribution": manifest["category_distribution"],
            "grade_distribution": manifest["grade_distribution"],
            "coverage_warnings": manifest["coverage_warnings"],
        }, indent=2))
    elif args.command == "validate-split":
        report = validate_split_manifest(args.dataset, args.manifest)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        print(json.dumps({
            "valid": report["valid"],
            "error_count": report["error_count"],
            "eligible_record_count": report["eligible_record_count"],
            "split_record_counts": report["split_record_counts"],
            "output": args.output,
        }, indent=2))
        if report["error_count"]:
            raise SystemExit(1)
    elif args.command == "predict-rules":
        try:
            predictions = predict_records(_load_jsonl(args.input))
            _write_jsonl(args.output, predictions)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps({"prediction_count": len(predictions), "output": args.output}, indent=2))
    elif args.command == "analyze-word":
        try:
            pronunciations = None
            if args.pronunciations_json:
                raw_pronunciations = json.loads(Path(args.pronunciations_json).read_text(encoding="utf-8-sig"))
                if isinstance(raw_pronunciations, dict):
                    if "pronunciations" not in raw_pronunciations:
                        raise ValueError("Pronunciation JSON object must contain a 'pronunciations' list.")
                    raw_pronunciations = raw_pronunciations["pronunciations"]
                if not isinstance(raw_pronunciations, list):
                    raise ValueError("Pronunciation JSON must be a list or an object with a 'pronunciations' list.")
                pronunciations = raw_pronunciations
            result = predict_word(
                args.word,
                backend=args.backend,
                model_path=args.model,
                pronunciations=pronunciations,
            )
        except (ValueError, RuntimeError, OSError) as exc:
            parser.error(str(exc))
        if args.format == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        else:
            print(_format_word_prediction(result))
    elif args.command == "build-search-index":
        try:
            report = build_search_index(args.catalog, args.registry, args.output)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps({
            key: report[key]
            for key in (
                "input_record_count", "indexed_word_count", "analysis_unsupported_word_count",
                "frequency_observation_count",
                "catalog_sha256", "source_registry_sha256", "rule_engine_sha256", "index_builder_sha256",
                "index_sha256", "index_path", "manifest_path",
            )
        }, ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "verify-search-index":
        try:
            report = verify_search_index(args.index, args.catalog, args.registry)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        if not report["valid"]:
            raise SystemExit(1)
    elif args.command == "lookup-word":
        if args.model and not args.analyze:
            parser.error("--model is only valid with --analyze.")
        if args.analyze and args.backend == "ml" and not args.model:
            parser.error("--model is required with --analyze --backend ml.")
        try:
            result = lookup_word(args.index, args.word)
            if result is not None and args.analyze:
                if not result["analysis_supported"]:
                    raise ValueError(
                        "This catalog spelling is searchable but Phase 4 analysis accepts ASCII letters a-z only."
                    )
                result["analysis"] = predict_word(
                    result["word"], backend=args.backend, model_path=args.model
                )
                result["analysis"]["input_word"] = args.word
        except (ValueError, RuntimeError, OSError) as exc:
            parser.error(str(exc))
        if args.format == "json":
            print(json.dumps(
                {"found": result is not None, "result": result},
                ensure_ascii=False, indent=2, sort_keys=True,
            ))
        elif result is None:
            print("No candidate catalog record found.")
        else:
            print(f"Word: {result['word']}")
            print(f"Catalog status: {result['record_status']}")
            print("Rule candidate categories: " + (", ".join(result["rule_candidate_categories"]) or "none"))
            for field in (
                "word_source_refs", "original_forms", "grade_placements",
                "learner_levels", "frequency_observations",
            ):
                print(f"{field}: {json.dumps(result.get(field, []), ensure_ascii=False, sort_keys=True)}")
            for annotation in result["rule_candidate_annotations"]:
                spans = ", ".join(
                    f"{segment.get('text')} [{segment.get('start')}:{segment.get('end')})"
                    for segment in annotation.get("segments", [])
                )
                print(f"Rule candidate: {annotation.get('category')} / {annotation.get('matched_pattern')}: {spans}")
            if "analysis" in result:
                print("Phase 4 analysis:")
                print(_format_word_prediction(result["analysis"]))
    elif args.command == "suggest":
        try:
            suggestions = suggest_prefix(args.index, args.prefix, limit=args.limit)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        if args.format == "json":
            print(json.dumps({
                "prefix": args.prefix,
                "suggestions": suggestions,
                "count": len(suggestions),
            }, ensure_ascii=False, indent=2, sort_keys=True))
        elif suggestions:
            print("\n".join(suggestions))
        else:
            print("No suggestions found.")
    elif args.command == "search-words":
        try:
            results = search_words(
                args.index,
                prefix=args.prefix,
                source_id=args.source_id,
                grade_source_id=args.grade_source_id,
                grade_system=args.grade_system,
                grade_value=args.grade_value,
                learner_source_id=args.learner_source_id,
                learner_system=args.learner_system,
                learner_level=args.learner_level,
                frequency_source_id=args.frequency_source_id,
                frequency_measure=args.frequency_measure,
                frequency_context=args.frequency_context,
                frequency_min=args.frequency_min,
                frequency_max=args.frequency_max,
                frequency_order=args.frequency_order,
                category=args.category,
                pattern=args.pattern,
                limit=args.limit,
            )
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        if args.format == "json":
            print(json.dumps({
                "result_count": len(results),
                "results": results,
                "labels_are_candidates": True,
            }, ensure_ascii=False, indent=2, sort_keys=True))
        elif results:
            frequency_sort = results[0].get("frequency_sort")
            if frequency_sort is not None:
                print(
                    "Frequency order: "
                    f"{frequency_sort['direction']} by {frequency_sort['source_id']} / "
                    f"{frequency_sort['measure']} / {frequency_sort['context']}"
                )
            for result in results:
                sources = sorted({
                    str(reference.get("source_id", "unknown"))
                    for reference in result.get("word_source_refs", [])
                    if isinstance(reference, dict)
                })
                candidates = ", ".join(result["rule_candidate_categories"]) or "none"
                print(f"{result['word']} | sources: {', '.join(sources)} | rule candidates: {candidates}")
                for placement in result.get("grade_placements", []):
                    grade = placement.get("grade")
                    if grade is None or not str(grade).strip():
                        grade = placement.get("grade_band", "")
                    print(f"  grade [{placement.get('source_id', placement.get('id'))} / {placement.get('grade_system')}]: {grade}")
                for level in result.get("learner_levels", []):
                    print(f"  learner level [{level.get('source_id', level.get('id'))} / {level.get('system')}]: {level.get('level')}")
                frequency_observations = result.get(
                    "matched_frequency_observations", result.get("frequency_observations", [])
                )
                frequency_label = "matching frequency" if "matched_frequency_observations" in result else "frequency"
                for frequency in frequency_observations:
                    context = frequency.get("context")
                    context_text = f" / {context}" if context else ""
                    print(
                        f"  {frequency_label} [{frequency.get('source_id')} / {frequency.get('measure')}{context_text}]: "
                        f"{frequency.get('value')}"
                    )
                for annotation in result.get("rule_candidate_annotations", []):
                    spans = ", ".join(
                        f"{segment.get('text')} [{segment.get('start')}:{segment.get('end')})"
                        for segment in annotation.get("segments", [])
                    )
                    print(f"  candidate {annotation.get('category')} / {annotation.get('matched_pattern')}: {spans}")
        else:
            print("No candidate words matched.")
    elif args.command == "validate-data":
        report = validate_dataset(args.dataset, source_registry_path=args.registry)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_quality_report(report), encoding="utf-8")
        print(json.dumps({
            "word_count": report["word_count"],
            "error_count": report["error_count"],
            "warning_count": report["warning_count"],
            "output": args.output,
        }, indent=2))
        if report["error_count"]:
            raise SystemExit(1)
    elif args.command == "agreement":
        report = compare_reviewers(args.reviewer_a, args.reviewer_b, guide_path=args.guide)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_agreement_report(report), encoding="utf-8")
        print(json.dumps({
            "eligible_word_count": report["eligible_word_count"],
            "excluded_unreviewed_count": report["excluded_unreviewed_count"],
            "category_presence_agreement": report["category_presence_agreement"],
            "macro_cohen_kappa": report["macro_cohen_kappa"],
            "output": args.output,
        }, indent=2))
    elif args.command == "pilot-status":
        report = summarize_pilot(args.candidate, args.reviewer_a, args.reviewer_b, guide_path=args.guide)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_pilot_status(report), encoding="utf-8")
        print(json.dumps({
            "word_count": report["word_count"],
            "alignment_ok": report["alignment_ok"],
            "reviewer_status": {key: value["status"] for key, value in report["reviewers"].items()},
            "agreement_status": report["agreement_status"],
            "output": args.output,
        }, indent=2))
    elif args.command == "phase1-closeout":
        report = create_phase1_closeout_report(
            args.candidate,
            args.reviewer_a,
            args.reviewer_b,
            adjudicated_path=args.adjudicated,
            registry_path=args.registry,
            guide_path=args.guide,
            single_reviewer_id=args.single_reviewer,
            limitation_note=args.limitation_note,
        )
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_phase1_closeout_report(report), encoding="utf-8")
        print(json.dumps({
            "status": report["status"],
            "closeout_ready": report["closeout_ready"],
            "open_gates": [name for name, gate in report["gates"].items() if not gate["passed"]],
            "output": args.output,
        }, indent=2))
    elif args.command == "phase3-readiness":
        report = create_phase3_readiness_report(
            args.candidate, args.reviewer_a, args.reviewer_b,
            adjudicated_path=args.adjudicated,
            split_manifest_path=args.split_manifest,
            guide_path=args.guide,
            registry_path=args.registry,
        )
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_phase3_readiness_report(report), encoding="utf-8")
        print(json.dumps({"status": report["status"], "evaluation_ready": report["evaluation_ready"], "open_gates": [name for name, gate in report["gates"].items() if not gate["passed"]], "output": args.output}, indent=2))
    elif args.command == "adjudication-sheet":
        worksheet = create_adjudication_worksheet(args.reviewer_a, args.reviewer_b, guide_path=args.guide)
        _write_jsonl(args.output, worksheet)
        print(json.dumps({**worksheet_summary(worksheet), "output": args.output}, indent=2))
    elif args.command == "export-adjudicated":
        guide = annotation_guide_evidence(args.guide)
        records, summary = export_adjudicated_records(
            args.candidate,
            args.worksheet,
            adjudicator=args.adjudicator,
            adjudication_date=args.date,
            annotation_guide_version=guide["version"],
        )
        _write_jsonl(args.output, records)
        export_manifest = {
            "schema_version": 1,
            "candidate_file": args.candidate,
            "candidate_sha256": hashlib.sha256(Path(args.candidate).read_bytes()).hexdigest(),
            "worksheet_file": args.worksheet,
            "worksheet_sha256": hashlib.sha256(Path(args.worksheet).read_bytes()).hexdigest(),
            "output_file": args.output,
            "output_sha256": hashlib.sha256(Path(args.output).read_bytes()).hexdigest(),
            "adjudicator": args.adjudicator,
            "adjudication_date": records[0].get("adjudication", {}).get("date") if records else args.date,
            "annotation_guide_file": guide["path"],
            "annotation_guide_version": guide["version"],
            "annotation_guide_sha256": guide["sha256"],
            "counts": summary,
        }
        export_manifest_path = str(Path(args.output).with_suffix(".manifest.json"))
        Path(export_manifest_path).parent.mkdir(parents=True, exist_ok=True)
        _write_json(export_manifest_path, export_manifest)
        print(json.dumps({**summary, "output": args.output, "manifest": export_manifest_path}, indent=2))
    elif args.command == "export-single-review":
        records, manifest = export_single_review_records(
            args.candidate,
            args.reviewer,
            reviewer_id=args.reviewer_id,
            limitation_note=args.limitation_note,
            review_date=args.date,
            guide_path=args.guide,
        )
        _write_jsonl(args.output, records)
        manifest["output_file"] = args.output
        manifest["output_sha256"] = hashlib.sha256(Path(args.output).read_bytes()).hexdigest()
        manifest_path = str(Path(args.output).with_suffix(".manifest.json"))
        _write_json(manifest_path, manifest)
        print(json.dumps({
            "review_mode": manifest["review_mode"],
            "reviewer_id": manifest["reviewer_id"],
            "word_count": manifest["word_count"],
            "output": args.output,
            "manifest": manifest_path,
        }, indent=2))
    elif args.command == "ingest-source":
        records, manifest = import_vocabulary_source(
            args.input,
            file_format=args.format,
            source_id=args.source_id,
            registry_path=args.registry,
            manifest_path=args.manifest,
            word_field=args.word_field,
            records_path=args.records_path,
            grade_field=args.grade_field,
            grade_system=args.grade_system,
            include_grade_values=args.include_grade,
            learner_level_field=args.learner_level_field,
            learner_level_system=args.learner_level_system,
            frequency_field=args.frequency_field,
            frequency_measure=args.frequency_measure,
            frequency_context_field=args.frequency_context_field,
        )
        _write_jsonl(args.output, records)
        manifest["output_file"] = args.output
        manifest["output_sha256"] = hashlib.sha256(Path(args.output).read_bytes()).hexdigest()
        manifest_path = str(Path(args.output).with_suffix(".manifest.json"))
        Path(manifest_path).parent.mkdir(parents=True, exist_ok=True)
        _write_json(manifest_path, manifest)
        print(json.dumps({
            "unique_word_count": manifest["unique_word_count"],
            "skipped_missing_word_count": manifest["skipped_missing_word_count"],
            "skipped_invalid_or_non_single_word_count": manifest["skipped_invalid_or_non_single_word_count"],
            "skipped_grade_filter_count": manifest["skipped_grade_filter_count"],
            "output": args.output,
            "manifest": manifest_path,
        }, indent=2))
    elif args.command == "merge-candidates":
        records, report = merge_candidate_files(args.inputs, registry_path=args.registry)
        _write_jsonl(args.output, records)
        report["output_file"] = args.output
        report["output_sha256"] = hashlib.sha256(Path(args.output).read_bytes()).hexdigest()
        report_path = str(Path(args.output).with_suffix(".merge_report.json"))
        Path(report_path).parent.mkdir(parents=True, exist_ok=True)
        _write_json(report_path, report)
        print(json.dumps({
            "unique_word_count": report["unique_word_count"],
            "duplicate_normalized_records_merged": report["duplicate_normalized_records_merged"],
            "conflict_count": report["conflict_count"],
            "output": args.output,
            "report": report_path,
        }, indent=2))
    elif args.command == "validate-source-candidates":
        report = validate_source_candidate_file(args.input, registry_path=args.registry)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(
            "\n".join([
                "# Source candidate validation",
                "",
                f"- Input: `{report['file']}`",
                f"- SHA-256: `{report['file_sha256']}`",
                f"- Records: {report['record_count']}",
                f"- Valid records: {report['valid_record_count']}",
                f"- Unique words: {report['unique_word_count']}",
                f"- Duplicate normalized rows: {report['duplicate_normalized_record_count']}",
                f"- Errors: {report['error_count']}",
                "",
                "## Issues",
                "",
                *(f"- {item['message']}" for item in report["errors"]),
                "" if report["errors"] else "No structural errors.",
            ]),
            encoding="utf-8",
        )
        print(json.dumps({
            "valid": report["valid"],
            "record_count": report["record_count"],
            "unique_word_count": report["unique_word_count"],
            "error_count": report["error_count"],
            "output": args.output,
        }, indent=2))
        if report["error_count"]:
            raise SystemExit(1)
    elif args.command == "verify-source-manifest":
        report = verify_source_manifest(args.manifest, registry_path=args.registry)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_source_manifest_report(report), encoding="utf-8")
        print(json.dumps({
            "entry_count": report["entry_count"],
            "verified_count": report["verified_count"],
            "failed_count": report["failed_count"],
            "output": args.output,
        }, indent=2))
        if report["failed_count"]:
            raise SystemExit(1)
    elif args.command == "source-overlap":
        report, overlap_words = source_overlap_report(args.inputs, registry_path=args.registry)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_overlap_report(report), encoding="utf-8")
        overlap_csv = Path(args.output).with_suffix(".overlap_words.csv")
        with overlap_csv.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=("source_a", "source_b", "word"))
            writer.writeheader()
            writer.writerows(overlap_words)
        print(json.dumps({
            "source_count": report["source_count"],
            "pair_count": len(report["pairwise"]),
            "overlap_word_rows": report["overlap_word_rows"],
            "output": args.output,
            "overlap_words_csv": str(overlap_csv),
        }, indent=2))
    elif args.command == "pilot-coverage":
        report, per_word = pilot_source_coverage(
            args.pilot,
            args.source_inputs,
            registry_path=args.registry,
        )
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, report)
        Path(args.output).with_suffix(".md").write_text(markdown_coverage_report(report), encoding="utf-8")
        coverage_csv = Path(args.output).with_suffix(".words.csv")
        with coverage_csv.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=("word_id", "word", "source_ids", "grade_placements", "learner_levels", "frequency_observations"))
            writer.writeheader()
            for item in per_word:
                writer.writerow({
                    "word_id": item["word_id"],
                    "word": item["word"],
                    "source_ids": ";".join(item["source_ids"]),
                    "grade_placements": json.dumps(item["grade_placements"], ensure_ascii=False),
                    "learner_levels": json.dumps(item["learner_levels"], ensure_ascii=False),
                    "frequency_observations": json.dumps(item["frequency_observations"], ensure_ascii=False),
                })
        print(json.dumps({
            "pilot_word_count": report["pilot_word_count"],
            "words_found_in_any_source": report["words_found_in_any_source"],
            "words_without_source_match": report["words_without_source_match"],
            "output": args.output,
            "word_detail_csv": str(coverage_csv),
        }, indent=2))
    elif args.command == "enrich-pilot-metadata":
        records, report = enrich_pilot_metadata(
            args.pilot, args.source_candidates, registry_path=args.registry
        )
        _write_jsonl(args.output, records)
        report["output_file"] = args.output
        report["output_sha256"] = hashlib.sha256(Path(args.output).read_bytes()).hexdigest()
        report_path = str(Path(args.output).with_suffix(".enrichment_manifest.json"))
        _write_json(report_path, report)
        print(json.dumps({
            "pilot_word_count": report["pilot_word_count"],
            "matched_word_count": report["matched_word_count"],
            "unmatched_word_count": report["unmatched_word_count"],
            "phonics_labels_added": report["phonics_labels_added"],
            "output": args.output,
            "manifest": report_path,
        }, indent=2))
    elif args.command == "train-logistic":
        report = train_and_evaluate_logistic(
            args.dataset, args.split_manifest, args.output_dir, seed=args.seed
        )
        print(json.dumps(report["metrics"], indent=2))
    elif args.command == "predict-logistic":
        try:
            predictions = predict_with_logistic(args.model, args.input)
            _write_jsonl(args.output, predictions)
        except (ValueError, RuntimeError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps({
            "prediction_count": len(predictions),
            "model": args.model,
            "model_artifact_sha256": predictions[0]["model_artifact_sha256"] if predictions else None,
            "output": args.output,
            "span_metrics_supported": False,
        }, indent=2))
    elif args.command == "triage-logistic":
        report = create_logistic_review_queue(
            args.model, args.input, args.predictions, borderline_margin=args.borderline_margin
        )
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fields = (
            "review_rank", "review_priority", "threshold_margin", "word_id", "word", "nearest_category",
            "category_score", "category_threshold", "predicted_categories", "category_scores",
            "grade_placements", "learner_levels", "word_source_refs", "review_status",
            "reviewer_label", "review_notes",
        )
        with output_path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for item in report["items"]:
                row = dict(item)
                for field in (
                    "predicted_categories", "category_scores", "grade_placements",
                    "learner_levels", "word_source_refs",
                ):
                    row[field] = json.dumps(row[field], ensure_ascii=False)
                writer.writerow(row)
        summary_path = output_path.with_suffix(".summary.json")
        summary_path.write_text(
            json.dumps({key: value for key, value in report.items() if key != "items"}, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps({
            "record_count": report["record_count"],
            "borderline_count": report["borderline_count"],
            "lower_priority_count": report["lower_priority_count"],
            "borderline_margin": report["borderline_margin"],
            "output": args.output,
            "summary": str(summary_path),
        }, indent=2))
    elif args.command == "compare":
        ground_truth = _load_jsonl(args.ground_truth)
        predictions = {
            "rule_based": _load_jsonl(args.rule),
            "ml": _load_jsonl(args.ml),
        }
        if args.hybrid:
            predictions["hybrid"] = _load_jsonl(args.hybrid)
        result = compare_systems(ground_truth, predictions)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        _write_json(args.output, result)
        Path(args.output).with_suffix(".md").write_text(markdown_report(result), encoding="utf-8")
        print(json.dumps({name: metrics["exact_match_accuracy"] for name, metrics in result["systems"].items()}, indent=2))
    elif args.command == "compare-pseudo":
        pseudo_labels = _load_jsonl(args.pseudo_labels)
        result = compare_to_pseudo_labels(pseudo_labels, {
            "rule_based": _load_jsonl(args.rule),
            "ml": _load_jsonl(args.ml),
        })
        _write_json(args.output, result)
        pseudo_markdown = markdown_report(result).replace("# Classifier comparison", "# Agreement with provisional pseudo-labels", 1)
        Path(args.output).with_suffix(".md").write_text(pseudo_markdown + "\n" + result["interpretation"] + "\n", encoding="utf-8")
        print(json.dumps({"record_count": result["record_count"], "reference_kind": result["reference_kind"], "output": args.output}, indent=2))


if __name__ == "__main__":
    main()
