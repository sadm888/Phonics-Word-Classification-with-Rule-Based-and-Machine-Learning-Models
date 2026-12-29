# Pilot inter-annotator agreement

- Reviewer A file: `reports\review_fixtures\reviewer_a.jsonl`
- Reviewer B file: `reports\review_fixtures\reviewer_b.jsonl`
- Matched word IDs: 3
- Eligible reviewed pairs: 3
- Excluded unresolved/unreviewed pairs: 0
- Category presence agreement: 0.967
- Macro Cohen's kappa: 0.667
- Exact full annotation-set agreement: 0.667

## Per-category agreement

| Category | Both + | A only | B only | Both − | Presence agreement | Cohen's κ | Exact span-set agreement |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cv` | 0 | 0 | 0 | 3 | 1.000 | — | — |
| `vc` | 0 | 0 | 0 | 3 | 1.000 | — | — |
| `cvc` | 1 | 0 | 0 | 2 | 1.000 | 1.000 | 1.000 |
| `cvcc` | 0 | 0 | 0 | 3 | 1.000 | — | — |
| `consonant_digraph` | 1 | 0 | 0 | 2 | 1.000 | 1.000 | 1.000 |
| `consonant_blend` | 0 | 0 | 0 | 3 | 1.000 | — | — |
| `magic_e` | 0 | 1 | 0 | 2 | 0.667 | 0.000 | 0.000 |
| `vowel_team` | 0 | 0 | 0 | 3 | 1.000 | — | — |
| `consonant_le` | 0 | 0 | 0 | 3 | 1.000 | — | — |
| `multisyllabic` | 0 | 0 | 0 | 3 | 1.000 | — | — |

## Exact span agreement

- Exact shared annotations: 2
- Reviewer A annotations: 3
- Reviewer B annotations: 2
- Precision: 0.667
- Recall: 1.000
- F1: 0.800

## Pronunciation record agreement

- Matching word records: 3 / 3
- Agreement: 1.000
- Words with pronunciation disagreements: 0

No pronunciation-record disagreements among eligible word pairs.

## Disagreements

| Word ID | Word | Category | Reviewer A segments | Reviewer B segments |
|---|---|---|---|---|
| `pilot10-032` | `cake` | `magic_e` | [(1, 2, 'a'), (3, 4, 'e')] | — |

## Interpretation

- Only word pairs marked reviewed, human_reviewed, adjudicated, or gold by both reviewers are included.
- Cohen's kappa is reported per category and can be undefined for constant marginals.
- Exact span comparison includes segment boundaries and pronunciation variant ID; rationales are not compared.
- Agreement statistics describe reviewer consistency, not linguistic correctness.
