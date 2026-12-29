# Pilot inter-annotator agreement

- Reviewer A file: `reports\review_fixtures\pron_order_a.jsonl`
- Reviewer B file: `reports\review_fixtures\pron_order_b.jsonl`
- Matched word IDs: 1
- Eligible reviewed pairs: 1
- Excluded unresolved/unreviewed pairs: 0
- Category presence agreement: 1.000
- Macro Cohen's kappa: —
- Exact full annotation-set agreement: 1.000

## Per-category agreement

| Category | Both + | A only | B only | Both − | Presence agreement | Cohen's κ | Exact span-set agreement |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cv` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `vc` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `cvc` | 1 | 0 | 0 | 0 | 1.000 | — | 1.000 |
| `cvcc` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `consonant_digraph` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `consonant_blend` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `magic_e` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `vowel_team` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `consonant_le` | 0 | 0 | 0 | 1 | 1.000 | — | — |
| `multisyllabic` | 0 | 0 | 0 | 1 | 1.000 | — | — |

## Exact span agreement

- Exact shared annotations: 1
- Reviewer A annotations: 1
- Reviewer B annotations: 1
- Precision: 1.000
- Recall: 1.000
- F1: 1.000

## Pronunciation record agreement

- Matching word records: 1 / 1
- Agreement: 1.000
- Words with pronunciation disagreements: 0

No pronunciation-record disagreements among eligible word pairs.

## Disagreements

No category-span disagreements among eligible word pairs.

## Interpretation

- Only word pairs marked reviewed, human_reviewed, adjudicated, or gold by both reviewers are included.
- Cohen's kappa is reported per category and can be undefined for constant marginals.
- Exact span comparison includes segment boundaries and pronunciation variant ID; rationales are not compared.
- Agreement statistics describe reviewer consistency, not linguistic correctness.
