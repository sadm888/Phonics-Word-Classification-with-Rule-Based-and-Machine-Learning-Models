# Exploratory pilot and model comparison evidence

**Date:** 28 December 2026  
**Evidence level:** single-review exploratory only  
**Dataset:** `data/pilot_single_reviewed.jsonl`  
**Dataset SHA-256:** `4adc3c8d7ae01ba347ca3c7de9efdd0e4d64eee46cf52aa2ce8696c64a54be15`

## Data and split checks

- `validate-data data/pilot_single_reviewed.jsonl --registry data/source_registry.csv` passed: **150 words, 251 annotations, 0 errors, 0 warnings**.
- All ten categories have positive support in the 150-word pilot. The smallest category support is CVCC with 5 words; other categories also have small supports.
- `validate-split` passed for the frozen grouped 50/50 split: **75 train / 75 test**, 150 eligible records, 150 leakage groups checked, 0 errors.
- The pilot was completed by one reviewer. The guide version `1.2`, reviewer, date, and single-review limitation are recorded in each record's `single_reviewer_review` object and the export manifest. The quality report counts the absent top-level `annotation_guide_version` field as missing; the authoritative version is present in the nested review provenance and manifest.

## Same-ID exploratory comparison

Rule predictions and two word-level ML baselines were compared on the same 75 frozen test IDs. The Logistic Regression artifact was trained on the 75 train words. The additional character n-gram TF-IDF / One-vs-Rest Multinomial Naive Bayes baseline was also fit on train only. Both ML baselines used fixed `0.5` thresholds because this split has no validation set.

The second baseline was run with `.venv-phase2\Scripts\python.exe scripts\train_naive_bayes_baseline.py data\pilot_single_reviewed.jsonl data\splits\pilot_50_50\split_assignments.json artifacts\pilot_baselines`. Its model, test predictions, and metrics are in `artifacts/pilot_baselines/`.

| System | Test-ID coverage | Words with any category | Exact category-set match | Micro F1 | Macro F1 | Span F1 |
|---|---:|---:|---:|---:|---:|---:|
| Rule baseline | 100% | 72/75 (96.0%) | 93.333% | 97.512% | 98.649% | 97.537% |
| TF-IDF/OvR Logistic Regression | 100% | 44/75 (58.7%) | 18.667% | 39.752% | 35.717% | N/A |
| TF-IDF/OvR Multinomial Naive Bayes | 100% | 0/75 (0.0%) | 4.000% | 0.000% | 0.000% | N/A |

All systems returned predictions for 100% of test IDs. The separate nonempty-label coverage shows how often each system produced at least one category. The report counts word-level label disagreements and lists up to ten examples per system (all five for rules). The counts are 5 for rules, 61 for Logistic Regression, and 72 for Naive Bayes. These are disagreements with the single-review labels, not verified errors. Span F1 is not applicable to the word-level ML models. At the fixed 0.5 threshold, the Naive Bayes baseline predicted no categories. The detailed three-system, same-ID comparison, per-category support, coverage, examples, IDs, and hashes are in `reports/release_all_baselines.json` and `reports/exploratory_baseline_comparison.md`. The earlier two-system report remains in `reports/exploratory_pilot_exploratory_comparison.json`.

## Unseen-word inference

The current saved model was applied to the normalized 2,080-word Lumi Grades 1–10 candidate file. After enforcing the model's ASCII-letter input contract and excluding training spellings, inference completed for **2,020 words not present in training**. Twenty-eight source spellings were outside the model input contract, and 32 supported spellings overlapped training. Candidate predictions and a hash/count manifest are saved in `artifacts/external_words/ml_lumi_unseen_predictions.jsonl` and its `.manifest.json` sidecar. No reviewed labels exist for these words, so no accuracy metric was computed.

## Interpretation and open gate

These are comparisons against the single-review pilot labels, not independent accuracy evidence. They do not establish that the rule system is correct or superior, nor that either ML model is generally poor. The small test set, low category supports, single reviewer, and lack of validation data limit interpretation. The high rule agreement can reflect how these pilot labels and rules align; it is not a substitute for independent review. The Naive Bayes result is especially limited by the fixed threshold and should not be used to select a model without a valid development protocol.

The Phase 3 readiness check was rerun and remains `blocked_on_review_or_adjudication`. Independent reviews, agreement calculation, an adjudicated export, and a grouped split for that adjudicated data are still open. A reliable final comparison requires those gates before retraining/model selection and evaluation on a frozen untouched test set.
