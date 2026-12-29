# Phonics Word Classification with Rule-Based and Machine Learning Models

A Python package and local CLI that identifies phonics categories in English words. The rule provider returns candidate categories with exact spelling spans. The optional TF-IDF/One-vs-Rest Logistic Regression provider predicts word-level categories and does not produce spans.

## Project status and evidence

The documented local behavior, search/index, and package checks have passed. Focused category/provider checks passed 28/28, and search/index runtime checks passed 21/21. Pilot model comparisons use a small single-review dataset and are exploratory agreement only. Both independent 300-word review files remain unreviewed, so there is no established ground-truth accuracy or evidence that ML outperforms the rules. See the [verification status](reports/testing_and_release_status.md) and [test inventory](reports/verification_evidence_inventory.md).

This checkout contains source code and documentation. Downloaded source corpora, generated datasets, model artifacts, and the local SQLite search index are not included in the repository.

## Data, attribution, and review set

The source registry at `data/source_registry.csv` records the selected data sources and their terms. Before redistributing any source-derived data or artifact, preserve the applicable notices and confirm that the intended use is allowed:

- Lingevo/OANC attribution: ?Word lists by Lingevo (lingevo.com). Contains data derived from the Open American National Corpus (OANC), https://anc.org/data/oanc/?.
- Lumi Academy: credit Lumi Academy and link to [its open spelling word lists](https://lumi-academy.org/open-spelling-word-lists); the downloaded source identifies CC BY 4.0.
- ESDB: retain the applicable `esdb_Copyright.txt` notice with redistributed or derived wordlist data.
- Cambridge pronunciation evidence is marked restricted internal evidence in the source registry; no reuse license was identified. Do not redistribute those source records or audio.

The independent review pool contains 300 source-backed candidate spellings, excludes words from the initial 150-word pilot, and is not representative of all English words. It has no reviewed phonics labels. Two independent reviewers must complete the separate files described in [the review instructions](data/independent_review/REVIEW_INSTRUCTIONS.md); do not give both reviewers access to each other's blind file.

## Project documentation

- [Annotation guide](annotation_guide.md)
- [Independent review instructions](data/independent_review/REVIEW_INSTRUCTIONS.md)
- [Verification status and evidence limits](reports/testing_and_release_status.md)

## Requirements

Splitting and metric code use the Python standard library. Logistic training requires the packages in the repository-root `requirements.txt`.

Install the local package and `phonics-ml` command from the project root:

```powershell
python -m pip install -e .
phonics-ml analyze-word train
```

For a non-editable install directly from this checkout, run
`python -m pip install .` from the project root.

Without installing the console entry point, run the same command with `python -m phonics_ml analyze-word train`.

Install the optional ML dependencies when training or loading an ML artifact:

```powershell
python -m pip install -e ".[ml]"
```

For a non-editable install from this checkout, use
`python -m pip install ".[ml]"` instead.

The rule-based one-word command does not require scikit-learn or joblib.

## Input expectations

Input is JSONL with one object per normalized word. Each record needs a unique string `word_id` (or `id`/`word`), a string `word`, reviewed annotations, and ideally `grade_placements`. Prediction APIs trim and case-fold string words; non-string words and non-string explicit IDs are rejected. Annotation objects use `category`, `segments` with `start`/`end`/`text`, and `verification_status`. The record or its annotations must be human-reviewed/adjudicated for the default split command. Records with no categories need an explicit completed word-level review status and `annotations: []` so they are not confused with unreviewed rows. All populated word-level status aliases must agree. A completed word-level status does not override missing annotations or incomplete annotation statuses; those rows are excluded from training/splitting. Malformed annotation objects cause a clear input error.

For leakage control, provide `leakage_group`, `word_family_id`, `morphology_group`, `lemma`, or `base_word`. Rows connected by any shared explicit family key or identical normalized spelling stay together, including transitive connections across multiple keys. Without family metadata, identical normalized spellings still stay together; the manifest reports how many rows lacked family metadata.

Grade placements are stratified separately by their curriculum/source and grade band. Conflicting curriculum assignments remain separate strata rather than being merged.

## Commands

From the workspace root:

```powershell
python -m phonics_ml.cli predict-rules data\words.jsonl artifacts\rule_predictions.jsonl
python -m phonics_ml.cli validate-data data\candidate.jsonl --registry data\source_registry.csv --output reports\data_quality.json
python -m phonics_ml.cli agreement path\to\independent_reviewer_a_completed.jsonl path\to\independent_reviewer_b_completed.jsonl --guide annotation_guide.md --output reports\independent_review_agreement.json
python -m phonics_ml.cli pilot-status data\independent_review\candidates.jsonl data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --output reports\release_human_review_status.json
python -m phonics_ml.cli adjudication-sheet path\to\independent_reviewer_a_completed.jsonl path\to\independent_reviewer_b_completed.jsonl --guide annotation_guide.md --output data\independent_review\adjudication_worksheet.jsonl
python -m phonics_ml.cli export-adjudicated data\independent_review\candidates.jsonl data\independent_review\adjudication_worksheet.jsonl --adjudicator "reviewer-name-or-id" --output data\independent_review\adjudicated.jsonl
python -m phonics_ml.cli validate-data data\independent_review\adjudicated.jsonl --registry data\source_registry.csv --output reports\independent_adjudicated_quality.json
python -m phonics_ml.cli export-single-review data\pilot_ten_category_candidates.jsonl data\pilot_reviewer_a_completed.jsonl --reviewer-id reviewer_a --limitation-note "Independent second review was unavailable for this pilot round." --output data\pilot_single_reviewed.jsonl
python -m phonics_ml.cli validate-data data\pilot_single_reviewed.jsonl --registry data\source_registry.csv --output reports\pilot_single_review_quality.json
python -m phonics_ml.cli phase1-closeout data\pilot_ten_category_candidates.jsonl data\pilot_reviewer_a_completed.jsonl data\pilot_reviewer_b_ten_category_blind.jsonl --reviewed-data data\pilot_single_reviewed.jsonl --registry data\source_registry.csv --single-reviewer reviewer_a --limitation-note "Independent second review was unavailable for this pilot round." --output reports\closeout.json
python -m phonics_ml.cli phase3-readiness data\independent_review\candidates.jsonl data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --registry data\source_registry.csv --output reports\release_human_review_readiness.json
python -m phonics_ml.cli compare-pseudo data\independent_review\reviewer_a_completed.jsonl --rule artifacts\independent_rule_predictions.jsonl --ml artifacts\independent_ml_predictions.jsonl --output reports\independent_pseudo_agreement.json
python -m phonics_ml.cli ingest-source path\to\locally-reviewed-source.csv --format csv --source-id source_id_from_registry --registry data\source_registry.csv --manifest data\raw\source_manifest.json --word-field inspected_word_column --output data\normalized\source_candidates.jsonl
python -m phonics_ml.cli ingest-source data\raw\lumi_spelling_word_lists.json --format json --source-id lumi_spelling_lists --registry data\source_registry.csv --manifest data\raw\source_manifest.json --records-path rows --word-field word --grade-field grade --grade-system "Lumi published grade" --include-grade "1st Grade" --include-grade "2nd Grade" --include-grade "3rd Grade" --include-grade "4th Grade" --include-grade "5th Grade" --include-grade "6th Grade" --include-grade "7th Grade" --include-grade "8th Grade" --include-grade "9th Grade" --include-grade "10th Grade" --output data\normalized\lumi_grades_1_10.jsonl
python -m phonics_ml.cli ingest-source data\raw\lingevo_oanc_wordfreq_written.csv --format csv --source-id lingevo_oanc_frequency --registry data\source_registry.csv --manifest data\raw\source_manifest.json --word-field lemma --frequency-field per_million --frequency-measure "OANC written tokens per million" --frequency-context-field pos --output data\normalized\lingevo_written.jsonl
python -m phonics_ml.cli merge-candidates data\normalized\source_a.jsonl data\normalized\source_b.jsonl --registry data\source_registry.csv --output data\normalized\merged_candidates.jsonl
python -m phonics_ml.cli verify-source-manifest data\raw\source_manifest.json --registry data\source_registry.csv --output reports\source_integrity.json
python -m phonics_ml.cli source-overlap data\normalized\lingevo_combined.jsonl data\normalized\lumi_grades_1_10.jsonl data\normalized\esdb_en_US.jsonl --registry data\source_registry.csv --output reports\source_overlap.json
python -m phonics_ml.cli pilot-coverage data\pilot_ten_category_candidates.jsonl data\normalized\merged_candidates.jsonl --registry data\source_registry.csv --output reports\pilot_source_coverage.json
python -m phonics_ml.cli enrich-pilot-metadata data\pilot_ten_category_candidates.jsonl data\normalized\merged_candidates.jsonl --registry data\source_registry.csv --output data\pilot_ten_category_candidates_enriched.jsonl
python -m phonics_ml.cli split path\to\adjudicated.jsonl data\splits
python -m phonics_ml.cli split path\to\adjudicated.jsonl data\splits_3way --mode 50-25-25 --seed 42
python -m phonics_ml.cli validate-split path\to\adjudicated.jsonl data\splits\split_assignments.json --output reports\split_validation.json
.venv-phase2\Scripts\python.exe -m phonics_ml.cli train-logistic path\to\adjudicated.jsonl data\splits\split_assignments.json artifacts\baseline
.venv-phase2\Scripts\python.exe -m phonics_ml.cli predict-logistic artifacts\baseline\tfidf_ovr_logistic.joblib data\new_words.jsonl artifacts\baseline\new_word_predictions.jsonl
.venv-phase2\Scripts\python.exe -m phonics_ml.cli triage-logistic artifacts\baseline\tfidf_ovr_logistic.joblib data\new_words.jsonl artifacts\baseline\new_word_predictions.jsonl artifacts\baseline\review_queue.csv --borderline-margin 0.01
python -m phonics_ml.cli compare path\to\test_ground_truth.jsonl --rule rule_predictions.jsonl --ml artifacts\baseline\ml_test_predictions.jsonl --hybrid hybrid_predictions.jsonl --output reports\comparison.json
```

This block is a command reference, not one batch to paste and run. Replace `path\to\...`, `data\words.jsonl`, `data\candidate.jsonl`, `source_a.jsonl`, `source_b.jsonl`, `data\new_words.jsonl`, and similar example-only inputs with files you actually have. Commands can write or replace the output paths shown. For the current independent review, use `data/independent_review/reviewer_a_blind.jsonl` and `data/independent_review/reviewer_b_blind.jsonl`; both are still unreviewed. The existing `data/independent_review/reviewer_*_completed.jsonl` files are same-agent AI-assisted passes and must not be used as independent human reviews. Run `agreement`, `adjudication-sheet`, or adjudicated export only after two independent reviewers return their assigned blind files.

## Independent accuracy evaluation: run each gate in order

The commands above are examples, not a batch. Do not run a later step when an earlier gate has not passed. The current `data/independent_review/reviewer_a_blind.jsonl` and `reviewer_b_blind.jsonl` files are unreviewed. With those files, `agreement` correctly reports zero eligible words, and `adjudication-sheet` correctly marks all rows blocked. Do not export or split that worksheet; the later missing-file errors are consequences of stopping before adjudication.

1. Two independent human reviewers each complete only their assigned blind file, using `data/independent_review/REVIEW_INSTRUCTIONS.md` and `annotation_guide.md` v1.2. They must not see each other's labels or any rule/ML predictions.
2. After both files are returned, run the readiness and agreement checks:

   ```powershell
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli phase3-readiness data\independent_review\candidates.jsonl data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --registry data\source_registry.csv --output reports\independent_readiness.json
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli agreement data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --output reports\independent_agreement.json
   ```

   Continue only when both reviews are complete and readiness confirms the reviewer gate. If agreement reports `eligible_word_count: 0`, stop: the files are not complete enough to compare. Agreement measures consistency between reviewers, not correctness.

3. Create the adjudication worksheet only after both reviews are complete:

   ```powershell
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli adjudication-sheet data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --output data\independent_review\adjudication_worksheet.jsonl
   ```

   A designated adjudicator must edit the worksheet, resolve each disagreement, and mark every row `confirm_agreement`, `resolved`, or `needs_review`. Do not edit either reviewer file. Export only after the worksheet has no blocked rows, using the adjudicator's real name or stable ID in place of `ADJUDICATOR_ID`:

   ```powershell
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli export-adjudicated data\independent_review\candidates.jsonl data\independent_review\adjudication_worksheet.jsonl --adjudicator "ADJUDICATOR_ID" --guide annotation_guide.md --output data\independent_review\adjudicated.jsonl
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli validate-data data\independent_review\adjudicated.jsonl --registry data\source_registry.csv --output reports\independent_adjudicated_quality.json
   ```

4. Inspect category counts in the validated data. If important categories have too few examples, add and review more candidates before freezing the split. Otherwise create a grouped 50/25/25 split and validate it:

   ```powershell
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli split data\independent_review\adjudicated.jsonl data\splits\adjudicated_review --mode 50-25-25 --seed 42
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli validate-split data\independent_review\adjudicated.jsonl data\splits\adjudicated_review\split_assignments.json --output reports\independent_split_validation.json
   ```

5. Train only after the split validates. The train partition fits the model, validation selects thresholds, and test is scored once. Generate rules on the same test file and compare both systems on those exact IDs:

   ```powershell
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli train-logistic data\independent_review\adjudicated.jsonl data\splits\adjudicated_review\split_assignments.json artifacts\independent_evaluation --seed 42
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli predict-rules data\splits\adjudicated_review\test.jsonl artifacts\independent_evaluation\rule_test_predictions.jsonl
   .venv-phase2\Scripts\python.exe -m phonics_ml.cli compare data\splits\adjudicated_review\test.jsonl --rule artifacts\independent_evaluation\rule_test_predictions.jsonl --ml artifacts\independent_evaluation\ml_test_predictions.jsonl --output reports\independent_rule_ml_comparison.json
   ```

   Report per-category support, precision, recall, and F1, plus micro/macro F1 and exact-set match. A category with too few test examples is inconclusive; ML span metrics are not applicable because this classifier predicts categories, not spans. Do not use test results to revise thresholds or choose a model.

`predict-rules` accepts JSONL records with `word` and optional `word_id`/`id`. Optional source-backed `pronunciations` entries follow the prediction schema; the legacy single `pronunciation` field is also accepted, but the two forms cannot be supplied together. The rule detector emits candidate annotations for written-letter shapes and listed spelling patterns. Without pronunciation records, Magic E is shown as a spelling candidate needing pronunciation confirmation; Consonant-le and Multisyllabic are omitted because the rule detector does not guess syllable counts from spelling. If pronunciation records lack `syllable_count`, the output names those variants in a warning and omits both syllable-dependent categories for them. Invalid input and output-file errors exit through a concise command-line error.

### In-process prediction API

```python
from phonics_ml import predict_word, predict_many

rule_result = predict_word("train")
ml_result = predict_word(
    "train",
    backend="ml",
    model_path="artifacts/pilot_baseline/tfidf_ovr_logistic.joblib",
)
batch = predict_many([{"word_id": "w1", "word": "train"}, {"word": "night"}])
```

Use `backend="rules"` for exact-span candidate annotations. Use `backend="ml"` with the saved artifact for word-level categories and scores; ML output has `span_metrics_supported: false`. Both return schema version, input and normalized word, prediction source, category list, and candidate status. ML output also carries the artifact path, SHA-256 digest, and saved category thresholds. `predict_many` requires an iterable of records; use `predict_word` for a single word. For the API, supply pronunciation data through either `pronunciations=[...]` or the legacy single `pronunciation={...}` field on a batch record; do not supply both. The pilot-trained model is exploratory and its output should not be presented as verified classification.

`phonics_ml.CATEGORY_IDS` and `phonics_ml.PREDICTION_SCHEMA_VERSION` expose the shared category order and output contract version.

### Local vocabulary search

The first search implementation builds a SQLite catalog and disk-backed prefix trie from normalized, unreviewed source candidates:

```powershell
python -m phonics_ml build-search-index data\normalized\merged_candidates.jsonl --registry data\source_registry.csv --output data\index\phonics_catalog.sqlite3
python -m phonics_ml verify-search-index data\index\phonics_catalog.sqlite3 --catalog data\normalized\merged_candidates.jsonl --registry data\source_registry.csv
python -m phonics_ml suggest data\index\phonics_catalog.sqlite3 tr --limit 10
python -m phonics_ml lookup-word data\index\phonics_catalog.sqlite3 train --analyze
python -m phonics_ml search-words data\index\phonics_catalog.sqlite3 --prefix tr --category consonant_blend --limit 20
python -m phonics_ml search-words data\index\phonics_catalog.sqlite3 --grade-source lumi_spelling_lists --grade-system "Lumi published grade" --grade "1st Grade"
python -m phonics_ml search-words data\index\phonics_catalog.sqlite3 --frequency-source lingevo_oanc_frequency --frequency-measure "OANC written tokens per million" --frequency-context VERB --frequency-min 70 --frequency-max 80
python -m phonics_ml search-words data\index\phonics_catalog.sqlite3 --frequency-source lingevo_oanc_frequency --frequency-measure "OANC written tokens per million" --frequency-context VERB --frequency-order desc --limit 20
python scripts/verify_search_index_runtime.py
```

`build-search-index` streams the catalog, checks candidate/source provenance against the registry, keeps each stable `word_id`, source-specific grades, learner levels, frequency observations, original forms, and artifact references, and records catalog/registry/rule-code/index-builder hashes in the index and sidecar manifest. It omits volatile timestamps to support byte-for-byte reproducible builds. The sidecar also stores the SQLite file hash. Its schema v6 trie stores one-character nodes with parent IDs, instead of repeating full prefixes at each node, and its frequency table supports exact source/measure/context and numeric range filters. All source-valid spellings remain searchable; `analysis_supported` identifies words outside the analyzer's stricter ASCII-letter contract. `verify-search-index` checks source/rule/builder/index/sidecar hashes, word/trie/root/analysis-support/frequency counts, and SQLite quick integrity. `suggest` returns bounded lexical spelling suggestions without assigning categories. `lookup-word` shows the source record and optionally calls the word analyzer with `--analyze` (only for analyzer-supported spellings); results stay marked as unreviewed candidate vocabulary. `search-words` filters by prefix, exact source ID, exact source-native grade or learner level, source-specific frequency observations, and rule-generated candidate category or pattern. Frequency results retain all source observations and include `matched_frequency_observations` to identify the exact observations satisfying a filter. With `--frequency-order asc|desc`, results sort by one exact source, measure, and context; words without that observation sort last and ties are alphabetical. Observations are never combined across contexts or measures. Category results are not reviewed labels. Local search/index verification results are in `reports/search_index_verification.md`.

### One-word CLI

```powershell
python -m phonics_ml analyze-word train
python -m phonics_ml analyze-word train --format json
python -m phonics_ml analyze-word train --backend ml --model artifacts\pilot_baseline\tfidf_ovr_logistic.joblib
python -m phonics_ml analyze-word rabbit --pronunciations-json path\to\pronunciations.json
```

After package installation, `phonics-ml` can be used in place of `python -m phonics_ml`.

The default rules mode prints candidate categories, exact spans, rationales, uncertainty notes, and pronunciation variant IDs beside annotations that use them. For Vowel Team results, it explains that category membership follows the project spelling inventory and does not claim the patterns all have one sound. JSON mode prints `input_word` and normalized `word` alongside the prediction record. ML mode is opt-in, prints category scores, saved thresholds, artifact path, and artifact SHA-256, and states that spans are unavailable and accuracy has not been established. `--pronunciations-json` accepts either a JSON list of pronunciation records or an object with a `pronunciations` list; any other JSON shape is rejected. Each variant must carry dialect/variety, transcription system/text, source ID/version, and syllable-count method when a count is supplied. Pronunciations are not used by ML mode. Input must be one ASCII English word containing only letters `a-z` after trimming and case folding; invalid input returns a command-line error. `phonics-ml --version` prints the installed package version.

`validate-data` checks record IDs, normalized spelling, categories, annotation fields, exact span boundaries/text, matched-pattern/span consistency, review notes/statuses, word-level versus annotation-level status consistency, adjudicator/date provenance, duplicate records/annotations, pronunciation references, source-specific level/frequency metadata, exact artifact provenance, and optional source-registry references. Consonant blends must use consonant-only spans without an embedded listed digraph. Populated pronunciation records need stable IDs, dialect/variety, transcription system/text, source ID/version, and a method for any supplied syllable count. The shared registry loader rejects duplicate IDs/columns and rows without source name, artifact URL, or license/terms. Reviewed `consonant_le` and `multisyllabic` annotations require a linked pronunciation record with a syllable count of at least two. A word-level `needs_review` record is not a verified training example. Prediction records may use `annotations: []` to mean no predicted categories; this is not treated as a reviewed negative. JSON and Markdown quality reports include category and source coverage, review/annotation verification counts, field missingness, duplicate counts, review-status conflict counts, and annotations with ambiguity notes. A clean report means structurally valid data, not linguistically accurate labels.

`agreement` structurally validates both reviewer files and checks each row's guide version against `--guide` before comparing them. It requires the same unique word IDs and spellings. It reports only word pairs marked reviewed by both reviewers, lists excluded unresolved/unreviewed words, and writes category-presence agreement, per-category Cohen's kappa, exact span-set agreement, micro exact-span precision/recall/F1, pronunciation-record agreement, and disagreement details. Pronunciation arrays are compared independent of list order; differences are shown because they can affect pronunciation-dependent annotations. Kappa is undefined for some constant category marginals. Agreement measures reviewer consistency, not correctness.

`pilot-status` structurally validates reviewer records and requires each row's `annotation_guide_version` to match the supplied guide (v1.2 by default). It checks that a candidate pool and both reviewer files have matching unique IDs and spellings, then counts reviewed, unresolved, in-progress, untouched, and conflicting records for each reviewer. Structurally invalid or stale-guide words cannot count as complete; their word IDs and issue codes are listed without exposing annotation contents. It writes a live process report; it does not assess labels or overwrite the hand-maintained `data/pilot_ten_category_status.json` tracker.

`phase1-closeout` combines candidate/reviewer alignment, per-reviewer progress, agreement eligibility/results when both reviews are complete, and final dataset validation. It writes JSON and Markdown with each completion gate, an overall `closeout_ready` value, the detected annotation guide version, and SHA-256 hashes for all evidence files. The final-data gate checks exact candidate ID/spelling/order coverage and the export sidecar's candidate/output hashes and paths. In single-reviewer mode, it also checks every record's reviewer ID, date, and limitation against the manifest. The standard path requires two completed reviews and an adjudicated dataset. The documented one-reviewer path requires `--single-reviewer`, a non-empty `--limitation-note`, a completed selected review, and a matching `export-single-review` dataset; agreement is marked not applicable. This command does not label words or convert rule predictions into gold data.

`phase3-readiness` aggregates reviewer alignment/status, two-review agreement availability, adjudicated-data quality/alignment, and optional split-manifest validation into JSON and Markdown gates. It never creates labels or predictions. It reports readiness only after all supplied gates pass; reviewer agreement does not establish correctness. The independent review candidate pool is in `data/independent_review/`, and predictions must stay separate from its blind reviewer files.

`compare-pseudo` accepts provisional machine-generated labels and reports ID-aligned category/span agreement. It deliberately does not require human-reviewed ground truth. The result is never an accuracy report, and comparison against a rule-generated reference is circular for the rule system. The current pseudo-label output is `reports/pseudo_label_agreement.md`; its pseudo-label source is the rule-generated preliminary file, and its ML comparator is the pilot-trained model.

`enrich-pilot-metadata` validates one merged source-candidate input and attaches its original forms, exact artifact references, source-native grade/learner/frequency metadata, pronunciations, and merge lineage to matching pilot candidate records. It preserves the pilot annotations field and does not add phonics labels. Unmatched pilot spellings remain in the output and are listed in a sidecar enrichment manifest with input, registry, and output hashes. Keep enriched candidate data separate from blind reviewer files so source metadata does not affect independent annotation.

`adjudication-sheet` structurally validates both reviewer files and their guide versions, preserves their complete annotation arrays, and lists category/span differences per word. Different pronunciation records also count as a disagreement, since they can affect pronunciation-dependent labels; equivalent records compare equal regardless of list order, matching the agreement report. It marks each word as blocked, ready to resolve disagreements, or ready to confirm agreement. Matching annotations and pronunciations are prefilled as proposals for confirmation; disagreement rows need an adjudicator's final labels and pronunciation choice. The worksheet is not a gold dataset.

`export-adjudicated` requires every worksheet row to be explicitly marked `confirm_agreement`, `resolved`, or `needs_review`. A confirmed row is accepted only when both reviewers are complete and the worksheet's final annotation and pronunciation signatures still match both passes. A manually resolved row is accepted only when both reviewer statuses are complete. Resolved rows need `adjudicated_annotations` (use `[]` for a reviewed negative); unresolved rows need a written note. The command copies the original candidate records, adds adjudicated annotations/pronunciations and adjudicator/date provenance, and retains unresolved words as `needs_review` so the default splitter excludes them. Annotation statuses are `adjudicated` only for resolved rows and `needs_review` for unresolved rows. It writes a sidecar manifest with candidate, worksheet, annotation-guide version/hash, and output hashes. Run `validate-data` on the exported file before splitting.

`export-single-review` supports the plan's documented single-reviewer limitation. It requires one structurally valid reviewer file with every candidate word explicitly marked `reviewed`, exact candidate ID/order/spelling alignment, a reviewer ID, and a written limitation note. It preserves the neutral `reviewed` status on output words and annotations, records reviewer/date/limitation and guide-version provenance, and writes candidate/reviewer/guide/output hashes. It does not calculate agreement or label the data adjudicated. Validate the output and pass it to `phase1-closeout` with the same reviewer ID, guide, and limitation note.

`ingest-source` imports a local CSV, TSV, TXT, JSON, or JSONL file with explicit word/metadata field mappings, a mandatory source-registry entry, and a verified acquisition manifest that names the exact local file for that source. Repeat `--include-grade` to retain exact source-native grade values; this requires `--grade-field`, and skipped rows are counted in the sidecar manifest. `--frequency-context-field` preserves a contextual value such as part of speech alongside each frequency observation. It normalizes and deduplicates spellings within that source, records input, acquisition-manifest, registry, and output SHA-256 hashes plus the field mapping/filter in a sidecar manifest, and emits only unreviewed candidate words. Each word source reference records the exact acquired artifact ID, URL, revision, hash, and byte count. Grade systems, learner levels, and frequency measures remain separate. Inspect each source's real schema and license before choosing field mappings; the command example uses placeholders, not claims about any source's columns.

`merge-candidates` combines normalized unreviewed candidate files by spelling. It uses the shared source-candidate schema validator: each row must have an unreviewed status, explicit `annotations: null`, a registered word-source reference with exact artifact ID/URL/revision/hash/size, normalized original forms, and metadata whose source is also cited for the word. It preserves every distinct source reference, original form, grade placement, learner level, frequency observation, pronunciation record, and per-word input lineage (file/hash, input ID, record hash, source IDs). Same-source grade/frequency disagreements are retained and listed in the merge report, which records input and output hashes. `source-overlap` and `pilot-coverage` apply the same candidate validation before analysis.

`verify-source-manifest` checks the local files listed in the acquisition manifest for safe in-directory paths, unique artifact IDs, registered source IDs and artifact URLs, recorded revisions, required nonnegative byte sizes, and SHA-256 hashes. It performs no network access and exits with an error after writing its report if any entry fails.

`source-overlap` compares normalized spellings across source-specific candidate files. Each input must contain exactly one registered source ID. The JSON/Markdown reports show shared, source-only, and Jaccard counts; a companion CSV lists every shared spelling for review. It does not merge sources or assign a universal grade/frequency rank.

`pilot-coverage` compares the 150-word pilot against imported or merged candidate files and reports source hits, source-native grade placements, learner levels, and frequency observations per word. Its JSON/Markdown summary and companion CSV keep all level systems distinct; it never assigns a class from a CEFR or foreign-grade value.

The blend detector currently uses a conservative starter inventory of common initial and final clusters. It will miss valid clusters outside that list by design; expand it only with documented examples and reviewed behavior.

The default split is 50% train / 50% test. The optional mode is 50% train / 25% validation / 25% test. Splits are grouped and approximately stratified using category and grade signals; family groups can make exact percentages impossible. The seed, per-word assignment, group assignment, counts, category distribution, grade distribution, and coverage warnings are stored in `split_assignments.json`. Reuse this manifest across experiments rather than re-splitting.

`validate-split` checks the saved manifest's required algorithm version and dataset hash, validates that every eligible word has exactly one valid assignment, checks declared split counts, and rebuilds leakage groups to ensure connected spellings/family keys never cross splits. `train-logistic` runs the same validation before using any split IDs.

The 50-25-25 training mode requires a nonempty validation split for threshold selection. If group constraints and a tiny dataset leave validation empty, training stops and asks for a larger reviewed dataset or a different split mode; it does not silently change the threshold policy.

`train-logistic` fits TF-IDF and Logistic Regression on train only. The three-way mode uses validation only to choose per-category thresholds. The two-way mode keeps thresholds at 0.5. Test words are accessed only for final scoring after fitting and threshold decisions. The command also writes JSON and Markdown reports listing category and word-level differences from the supplied pilot labels, with per-category model scores where available. These are label disagreements, not verified model errors. The ML baseline predicts word-level categories, not spans; its span metrics are reported as not applicable. Span-capable rule and hybrid outputs are evaluated with category-aware exact boundary metrics by `compare`.

`predict-logistic` loads a saved training artifact and applies its fitted vectorizer, classifier, category order, and thresholds to JSONL words. Inputs need a unique `word_id`, `id`, or `word` and a non-empty string `word`; spellings are trimmed and case-folded before inference, while `input_word` preserves the supplied form. Review labels are not read. Outputs contain word-level categories and per-category scores, `annotations: []`, `span_metrics_supported: false`, and `prediction_source: "ml_tfidf_logistic"`. Invalid input, artifacts, or output-file errors exit through a concise command-line error. This command does not produce spans or evaluate predictions.

`triage-logistic` requires the original candidate JSONL and matching `predict-logistic` output. It checks complete ID and spelling parity, then writes a CSV with candidate source/grade metadata, category scores, blank review fields, and rows sorted by minimum distance to the model's saved category thresholds. The default 0.01 margin flags scores within one percentage point of a threshold. This is a relative review-priority heuristic, not calibrated confidence or evidence that the closest category is wrong. A JSON summary records the margin and counts; the command does not add or approve labels.

`compare` requires reviewed ground-truth records and exact ID and spelling matches for every prediction system. Malformed annotation or span structures fail with a record-specific error instead of being ignored.

The current workspace does not yet contain an independently adjudicated ten-category evaluation set. The rule-based detector provides a baseline candidate predictor. Magic E remains an orthographic candidate until its pronunciation-dependent behavior is confirmed; Consonant-le and Multisyllabic require supplied pronunciation-specific syllable counts. Comparison reports require prediction files from the rule detector, ML provider, and (when implemented) hybrid. `--allow-unverified` is for exploratory splitting only and must not be used to claim model accuracy.


