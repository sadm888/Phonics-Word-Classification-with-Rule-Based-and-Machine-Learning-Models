# Rule and ML baseline comparison

**Test words:** 75  
**Python:** 3.14.2  
**Evidence level:** single-review exploratory agreement only

**Compare command:** `python scripts/compare_baselines.py data/pilot_single_reviewed.jsonl data/splits/pilot_50_50/split_assignments.json artifacts/pilot_test/rule_test_predictions.jsonl artifacts/pilot_baseline/ml_test_predictions.jsonl artifacts/pilot_baselines/nb_test_predictions.jsonl reports/release_all_baselines.json`

| System | ID coverage | Words with any category | Exact match | Micro F1 | Macro F1 | Span F1 |
|---|---:|---:|---:|---:|---:|---:|
| rule_based | 100.0% | 72/75 (96.0%) | 93.333% | 97.512% | 98.649% | 97.537% |
| tfidf_ovr_logistic_regression | 100.0% | 44/75 (58.7%) | 18.667% | 39.752% | 35.717% | N/A |
| tfidf_ovr_multinomial_nb | 100.0% | 0/75 (0.0%) | 4.000% | 0.000% | 0.000% | N/A |

## Sample disagreements with the single-review labels

### rule_based

Total words with a category-set disagreement: 5. Showing up to 10 examples, ordered by word ID.

- `handle` (`pilot10-132`): label categories `consonant_blend, consonant_le, multisyllabic`; predicted categories `consonant_le, multisyllabic`.
- `simple` (`pilot10-133`): label categories `consonant_blend, consonant_le, multisyllabic`; predicted categories `consonant_le, multisyllabic`.
- `bundle` (`pilot10-136`): label categories `consonant_blend, consonant_le, multisyllabic`; predicted categories `consonant_le, multisyllabic`.
- `basket` (`pilot10-141`): label categories `consonant_blend, multisyllabic`; predicted categories `multisyllabic`.
- `window` (`pilot10-143`): label categories `consonant_blend, multisyllabic, vowel_team`; predicted categories `multisyllabic, vowel_team`.

### tfidf_ovr_logistic_regression

Total words with a category-set disagreement: 61. Showing up to 10 examples, ordered by word ID.

- `am` (`pilot10-001`): label categories `vc`; predicted categories `consonant_blend`.
- `as` (`pilot10-003`): label categories `vc`; predicted categories `(none)`.
- `at` (`pilot10-004`): label categories `vc`; predicted categories `cvc`.
- `do` (`pilot10-007`): label categories `cv`; predicted categories `cvc`.
- `he` (`pilot10-009`): label categories `cv`; predicted categories `cvc`.
- `in` (`pilot10-011`): label categories `vc`; predicted categories `cvc`.
- `me` (`pilot10-014`): label categories `cv`; predicted categories `(none)`.
- `on` (`pilot10-017`): label categories `vc`; predicted categories `(none)`.
- `or` (`pilot10-018`): label categories `vc, vowel_team`; predicted categories `(none)`.
- `we` (`pilot10-023`): label categories `cv`; predicted categories `cvc`.

### tfidf_ovr_multinomial_nb

Total words with a category-set disagreement: 72. Showing up to 10 examples, ordered by word ID.

- `am` (`pilot10-001`): label categories `vc`; predicted categories `(none)`.
- `as` (`pilot10-003`): label categories `vc`; predicted categories `(none)`.
- `at` (`pilot10-004`): label categories `vc`; predicted categories `(none)`.
- `do` (`pilot10-007`): label categories `cv`; predicted categories `(none)`.
- `he` (`pilot10-009`): label categories `cv`; predicted categories `(none)`.
- `in` (`pilot10-011`): label categories `vc`; predicted categories `(none)`.
- `me` (`pilot10-014`): label categories `cv`; predicted categories `(none)`.
- `on` (`pilot10-017`): label categories `vc`; predicted categories `(none)`.
- `or` (`pilot10-018`): label categories `vc, vowel_team`; predicted categories `(none)`.
- `we` (`pilot10-023`): label categories `cv`; predicted categories `(none)`.


The test IDs are identical across systems. Span F1 is not applicable to either word-level ML model.
The Naive Bayes model produced no categories at its fixed 0.5 threshold. The split has no validation partition, so thresholds were not tuned.

These values and examples measure agreement with a single-review pilot, not independent accuracy or system superiority. A disagreement is not a verified error. See the JSON sidecar for per-category metrics, IDs, hashes, and structured examples.
