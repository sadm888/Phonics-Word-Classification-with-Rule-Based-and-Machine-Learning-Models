# Phase 1 closeout report

- Status: **in_progress**
- Closeout ready: **no**
- Candidate words: 150

## Input file evidence

| Input | Path | SHA-256 |
|---|---|---|
| `candidate` | `data\pilot_ten_category_candidates.jsonl` | `9d98dbd1b58c8ac1126a69baf7ae6d743907b07359f503fc68f744d4d1d05593` |
| `reviewer_a` | `data\pilot_reviewer_a_blind.jsonl` | `13965f12ff6ff5746939400ab65836ca4f3e6803883106d90a81d20c3ddf7e2a` |
| `reviewer_b` | `data\pilot_reviewer_b_ten_category_blind.jsonl` | `428540573f805b34a65f91e5e1af64652ae82702dd47d4d4a0534baac81d6ba7` |
| `adjudicated` | `reports\review_fixtures\confirm_agreement_export.jsonl` | `1e90fa1da2f5681354840ff933a6d1154a16925b8ada790c6b2973b28f08381b` |

## Completion gates

| Gate | Result | Detail |
|---|---|---|
| `candidate_reviewer_alignment` | passed | Candidate and both reviewer files have matching IDs and spellings. |
| `two_complete_independent_reviews` | open | Reviewer states: {'reviewer_a': 'not_started', 'reviewer_b': 'not_started'}. |
| `agreement_report_available` | open | Agreement is unavailable until both review files are complete. |
| `adjudicated_dataset_validated` | open | A fully adjudicated dataset with exact pilot alignment, a matching export manifest, and zero validation issues has not been supplied. |

## Reviewer progress

| Reviewer | Status | Reviewed | Needs review | Unreviewed |
|---|---|---:|---:|---:|
| reviewer_a | not_started | 0 | 0 | 150 |
| reviewer_b | not_started | 0 | 0 | 150 |

## Agreement

Not calculated because both reviewer files are not complete.

## Adjudicated dataset quality

- Words: 3
- Errors: 0
- Warnings: 2
- Review states: `{'adjudicated': 2, 'needs_review': 1}`

- Export manifest present and hash-matched: no
- Candidate IDs/spellings/order match: no

> A passed structural quality report does not establish linguistic correctness; human review and adjudication remain required.
