# Verification test inventory and evidence manifest

**Updated:** 28 December 2026  
**Project package:** `giftolexia-phonics` 0.2.0  
**Runtime:** Python 3.14.2 (`.venv-phase2` for behavior/data/model commands; isolated temporary venv for wheel install)  
**Annotation guide:** v1.2, SHA-256 `0828b727fd5fdfa436969a2e38c739fec58549c1e2919b81015b8f13bb163082`

This inventory records commands and outcomes separately from the evidence level. The 150-word pilot has one review pass, so every metric against it is exploratory agreement, not independent accuracy.

## Executed checks

| Gate | Command / procedure | Expected | Actual | Status / artifact |
|---|---|---|---|---|
| Category/provider behavior | `.venv-phase2\Scripts\python.exe scripts\verify_category_provider_behavior.py` | Category patterns/spans, pronunciation gating, input errors, and provider contracts follow guide v1.2. | 28/28 passed, including all listed CV/VC/CVC/CVCC examples, all seven digraphs, and all 18 vowel-team spellings. Uses Cambridge UK/US variants for eight pilot words; synthetic fixtures cover conflicting counts and `banana`. | **Passed** — `reports/category_behavior_verification.md`; checked model SHA-256 `8937c0befbde2e9f53be28545cd2f3e8d8a8940e70c5d8ea6c0088046ca6deeb`. |
| Pilot data quality | `.venv-phase2\Scripts\python.exe -m phonics_ml.cli validate-data data\pilot_single_reviewed.jsonl --registry data\source_registry.csv --output reports\exploratory_pilot_quality.json` | Structural/provenance validation; no errors or warnings expected for this frozen export. | 150 words, 251 annotations, 0 errors, 0 warnings. Dataset SHA-256 `4adc3c8d7ae01ba347ca3c7de9efdd0e4d64eee46cf52aa2ce8696c64a54be15`. | **Passed, structural only** — `reports/exploratory_pilot_quality.json` and `.md`. |
| Pilot split validation | `.venv-phase2\Scripts\python.exe -m phonics_ml.cli validate-split data\pilot_single_reviewed.jsonl data\splits\pilot_50_50\split_assignments.json --output reports\exploratory_pilot_split_validation.json` | Every eligible ID assigned once; no leakage groups cross splits. | Valid; 150 records / 150 groups, 75 train / 75 test. Split manifest SHA-256 `5921fcdee2ddcc96f6f4e096872392dc817f392d434ffacb26ecef1568b3cac0`. | **Passed, structural only** — `reports/exploratory_pilot_split_validation.json`. |
| Second ML baseline | `.venv-phase2\Scripts\python.exe scripts\train_naive_bayes_baseline.py data\pilot_single_reviewed.jsonl data\splits\pilot_50_50\split_assignments.json artifacts\pilot_baselines` | Fit on train only; use fixed 0.5 threshold because no validation partition exists. | 75 train / 75 test; 4.0% exact-set match, 0 micro F1, 0 macro F1, no predicted categories. Repeated run produced identical model/prediction/report hashes. | **Passed, exploratory only** — artifacts under `artifacts/pilot_baselines/`; model SHA-256 `67ee6ddb23b92ee2454e1aa260f174198791d7b1240688bf1e0e7e341a3b56d5`. |
| Same-ID comparison | `.venv-phase2\Scripts\python.exe scripts\compare_baselines.py data\pilot_single_reviewed.jsonl data\splits\pilot_50_50\split_assignments.json artifacts\pilot_test\rule_test_predictions.jsonl artifacts\pilot_baseline\ml_test_predictions.jsonl artifacts\pilot_baselines\nb_test_predictions.jsonl reports\release_all_baselines.json` | Exact same test IDs; report category metrics, coverage, and disagreements. | 75/75 IDs for all systems; nonempty category rates: rules 96.0%, Logistic Regression 58.7%, Naive Bayes 0%. Word disagreement counts: 5, 61, 72. Repeat comparison produced identical JSON/Markdown hashes. | **Passed, exploratory only** — `reports/exploratory_baseline_comparison.md` and `.json`; report hashes JSON `2812dc5fd8bc6c6a6f96cea7930a53a5d36d0c8e47fdfd2544beed2be21e7c57`, Markdown `f555cf3b8292e4cd6522b775610bd8ade8bc333b9b75c3d52a3b585a1f4f539c`. Disagreements are not verified errors. |
| Unseen-word inference | `.venv-phase2\Scripts\python.exe scripts\verify_unseen_word_inference.py` | Emit candidate predictions for supported words not in training and preserve provenance. | 2,020 predictions; 28 unsupported spellings; 32 training overlaps. No reviewed labels, so accuracy not measured. Output SHA-256 `eb8df8a79e6a685a6ab805c74d9116c7c6020b24419631985d7723f6783956e3`. | **Passed, inference contract only** — `artifacts/external_words/` manifest records model/source/train hashes. |
| Independent review readiness | `.venv-phase2\Scripts\python.exe -m phonics_ml.cli phase3-readiness data\independent_review\candidates.jsonl data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --registry data\source_registry.csv --output reports\release_human_review_readiness.json` | Alignment passes; independent-review, agreement, adjudication, and adjudicated split gates remain open until humans return labels. | 300 aligned rows in each blind file; both reviewers not started; independent evaluation not ready. | **Blocked pending reviewers** — `reports/reviewer_readiness.md` and `.json`; see `reports/independent_review_handoff.md`. |
| Current reviewer status | `.venv-phase2\Scripts\python.exe -m phonics_ml.cli pilot-status data\independent_review\candidates.jsonl data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --output reports\release_human_review_status.json` | Candidate and reviewer files align; no labels are changed. | 300 rows; alignment true; both not started. | **Passed status check; review work pending** — `reports/release_human_review_status.json`. |
| Search/index runtime | `.venv-phase2\Scripts\python.exe scripts\verify_search_index_runtime.py` | Query, filters, errors, provenance, and integrity checks pass against current schema 6 index. | 21/21 passed; index SHA-256 `1592345d23e315ca483944376707788755884e8fa940c6b17a7a513ef65e3ce5`. | **Passed** — `reports/search_index_verification.md`. |
| Wheel/package | `python -m pip wheel . --no-deps --wheel-dir artifacts\package_check`, then isolated install and CLI/schema checks. | Wheel builds, installs, exposes CLI and schemas, and excludes unlicensed source data/index. | Build/install passed; version, `analyze-word`, `search-words` help/query, both schemas, and updated README metadata passed. | **Passed within local package boundary** — wheel SHA-256 `ea09a78fa0d9ad3a10c99b190fe4fe1936cf4506c9b58e2930b00b70103128b9`; `reports/package_install_verification.md`. |
| README command audit | Run documented current `pilot-status` command; inspect data paths and CLI names. | Current workspace paths and review caveats match behavior. | Pilot status command passed; stale source paths corrected; workflow placeholders labeled; AI-assisted completed files explicitly excluded as independent reviews. | **Passed** — `reports/readme_workflow_audit.md`. |

## Source/code hashes

The workspace has no Git repository metadata available for a commit identifier. The following SHA-256 values bind the current check implementation and product modules instead:

| File | SHA-256 |
|---|---|
| `pyproject.toml` | `bf67e4a899d235ffe4b7d4e519372de0d53866edd0f512096d77a58f7695bacc` |
| `phonics_ml/cli.py` | `508cd28df1a681167085ecaafebfef66f6d4a44e58330aba1dac0ad093b56cec` |
| `phonics_ml/predictor.py` | `7795188d1d51e5cf91899eeabbd7f7bad32375d1065ccbd89a6f162518991572` |
| `phonics_ml/rule_based.py` | `52180c8c9e99ddf3c3229d25c453a0bdab41cd5a8027c83357b4c04dc137e345` |
| `phonics_ml/training.py` | `48954fe5094b6a3af0f175865d5b2f55cf107e05f9540e7cb40df0c8484ce1e2` |
| `phonics_ml/evaluation.py` | `121018a5894538fbcd9243c46e57cdcc4dcd9d66dc870eb4a54cfbe0ca3c1ae7` |
| `scripts/verify_category_provider_behavior.py` | `797bc5792c34c4e5a62aefbc8e547ff33625213837761f8bca2c95af811d94fc` |
| `scripts/train_naive_bayes_baseline.py` | `0ed201c92eaeb2b34f6732ae13465af4f5a3d0e264ca46f5875039174a9d96f8` |
| `scripts/compare_baselines.py` | `0ba0d55e9ed2c00636512100f75caf746ff0af2379c45b4bdf9b24f07a9a4c1d` |
| `scripts/verify_unseen_word_inference.py` | `0c2af1e27ed980d7cf6070a48e6a36103a2875061e67d995d827fb68cc832a56` |
| `scripts/verify_search_index_runtime.py` | `9c2b08a3e4698d02f3054fa3f2d50d4553b772b77da4fbbee41def78eee37d85` |

## Closeout boundary

All currently executable software, data-structure, report, and package checks have recorded outcomes. Independent accuracy/model-selection work is **blocked**, not passed: it requires two independent human reviews, agreement, adjudication, and a validated grouped split. Do not treat the exploratory pilot metrics as ground-truth accuracy or superiority evidence.

