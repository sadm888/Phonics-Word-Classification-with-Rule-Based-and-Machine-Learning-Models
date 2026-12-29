# Testing, evaluation, and release status

**Updated:** 28 December 2026  
**Status:** **Local testing and release closeout complete; independent evaluation remains blocked**

This ledger records completed local testing and release checks against the documented criteria: planned checks have outcomes, limits and blocked evidence are explicit, and claims match the evidence. Software checks and agreement with the single-review pilot are not proof of phonics accuracy.

The command-by-command inventory, code hashes, data/model hashes, and expected/actual outcomes are in `reports/verification_evidence_inventory.md`.

## Gate ledger

| Area | Status | Evidence and remaining limit |
|---|---|---|
| Evidence inventory | Passed | Commands, environment, data/model hashes, artifacts, and evidence limits are recorded in the project verification reports linked below. |
| Category and provider behavior | Passed | `scripts/verify_category_provider_behavior.py`: 28/28 focused checks against annotation guide v1.2, including all listed CV/VC/CVC/CVCC examples, all seven digraphs, and all 18 vowel-team spellings. It exercises Cambridge UK/US pronunciation records for eight pilot words, including sourced two- and three-syllable cases; synthetic fixtures cover conflicting counts and `banana`. It remains a software contract check, not independent phonics review. |
| Category boundary assumptions | Documented; not linguistically settled | Decision-register items D2 (the letter `y` in structural templates), D5 (blend boundaries/inventory), D6 (Magic E boundaries and exceptions), and D7 (Consonant-le patterns) remain bounded assumptions. The checks confirm current behavior against guide v1.2; they do not settle those broader category questions. |
| Pilot data and split structure | Passed, structural only | The 150-word pilot validates with 0 errors and 0 warnings; the grouped split validates with 75 train / 75 test and 150 leakage groups. It is still a single-review dataset. |
| Same-ID rule/ML comparison | Passed, exploratory only | Rule baseline, Logistic Regression, and the second ML baseline were compared on the same 75 test IDs. The report includes exact-set, per-category, micro/macro, span (where supported), test-ID coverage, nonempty-label coverage, disagreement counts, and representative examples. Scores and examples describe agreement with pilot labels only; both ML baselines use fixed 0.5 thresholds without a validation partition. |
| Second ML baseline | Passed, exploratory only | Character n-gram TF-IDF / One-vs-Rest Multinomial Naive Bayes was fit on the frozen train split and evaluated on the same 75 test IDs. At fixed 0.5 thresholds it predicted no categories. No model is selected from these single-review results. |
| Unseen-word inference | Passed, inference contract only | The saved model emitted candidate predictions for 2,020 supported Lumi spellings absent from training. Twenty-eight spellings were unsupported and 32 overlapped training. No reviewed labels exist, so accuracy was not measured. |
| Independent held-out evaluation | **Blocked** | Both current 300-word blind files are unreviewed; the latest readiness check found no qualifying completed review pair. Independent agreement, adjudication, and a validated grouped split for adjudicated labels are unavailable. |
| Independent-review handoff | Prepared; awaiting reviewers | Both blind files align with all 300 candidates and contain no completed labels or structural issues. The shareable assignments and submission requirements are in `reports/independent_review_handoff.md`. |
| Second-baseline reproducibility | Passed | Repeated training produced identical SHA-256 hashes for the model artifact, prediction JSONL, and evaluation report. |
| Same-ID report reproducibility | Passed | A repeat comparison produced byte-identical JSON (`2812dc5fd8bc6c6a6f96cea7930a53a5d36d0c8e47fdfd2544beed2be21e7c57`) and Markdown (`f555cf3b8292e4cd6522b775610bd8ade8bc333b9b75c3d52a3b585a1f4f539c`) reports. |
| Search/index runtime and reproducibility | Passed | search/index runtime acceptance passed 21/21; the schema 6 index passed integrity and repeat-build hash checks. See `reports/search_index_verification.md`. |
| Package and local release checks | Passed within current boundary | A fresh Python 3.14 wheel built and installed in isolation. Version, one-word analysis, search help/query, and installed schemas passed. README paths and reviewer guidance were audited; the current blind-file status example passed. The wheel does not bundle the generated vocabulary index or source-derived datasets. See `reports/package_install_verification.md` and `reports/readme_workflow_audit.md`. |
| Closeout | **Complete within documented scope** | The documented testing and release closeout is complete for the documented local software, data, model-baseline, search/index, and package checks. The independent held-out evaluation gate remains blocked and is a required follow-up before any ground-truth accuracy, model-selection, or superiority claim. The pilot comparison is exploratory only. |

## Follow-up required before accuracy or model-selection claims

1. Have two genuinely independent human reviewers label the same frozen candidate set using `annotation_guide.md` v1.2. The current blind files are prepared and aligned, but have no completed labels.
2. Calculate reviewer agreement, resolve disagreements with an identified adjudicator, and export and validate the adjudicated dataset.
3. Freeze a leakage-grouped train/validation/test split for that dataset before model selection. Keep the test partition untouched.
4. Train and select the ML approach using only train/validation data, then compare rules and ML on exactly the same test IDs. Report category support, precision, recall, F1, exact-set match, and span metrics only for span-producing systems.
5. After independent held-out results exist, select or reject the evaluated ML baselines and decide whether a hybrid is warranted. Support any selection or superiority claim with those frozen test results.

## Detailed evidence

- `reports/category_behavior_verification.md` — category/provider software behavior.
- `reports/pilot_evaluation_evidence.md` — pilot quality, grouped split, exploratory comparison, and unseen inference.
- `reports/exploratory_baseline_comparison.md` and `.json` — rule, Logistic Regression, and Multinomial Naive Bayes on identical test IDs.
- `scripts/train_naive_bayes_baseline.py` — reproducible second-baseline training command; model and predictions are in `artifacts/pilot_baselines/`.
- `reports/adjudication_readiness.md` — precise independent-review and adjudication blockers.
- `reports/reviewer_readiness.md` and `.json` — current 300-word blind-file alignment/status check.
- `reports/independent_review_handoff.md` — reviewer assignments and submission requirements.
- `reports/search_index_verification.md` — search/index and packaged CLI evidence.
- `reports/api_cli_verification.md` — local API/CLI and package evidence.
- `reports/package_install_verification.md` — fresh wheel build, isolated install, installed CLI, and schema checks.
- `reports/readme_workflow_audit.md` — current README path, CLI, and reviewer-workflow audit.
- `reports/verification_evidence_inventory.md` — consolidated commands, environments, outcomes, artifact hashes, and code hashes.

