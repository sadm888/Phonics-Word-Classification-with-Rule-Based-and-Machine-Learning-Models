# Phase 1 closeout report

- Status: **complete**
- Closeout ready: **yes**
- Candidate words: 3

- Annotation guide: `1.2`

## Input file evidence

| Input | Path | SHA-256 |
|---|---|---|
| `candidate` | `reports\review_fixtures\candidates.jsonl` | `50854173fff3f82a356a55a221895645a28fcc3fbb952cbd163615bc0c946c70` |
| `reviewer_a` | `reports\review_fixtures\reviewer_a.jsonl` | `7ee7e861111b02d4dbe7ebf0f8165bc18184752a3a3822e8e92ca99bc90f55cf` |
| `reviewer_b` | `reports\review_fixtures\reviewer_b.jsonl` | `7fd37480012e60a75cb1c7125096b652a3f9c70287dea0a2cf8be5f3244f271c` |
| `annotation_guide` | `annotation_guide.md` | `0828b727fd5fdfa436969a2e38c739fec58549c1e2919b81015b8f13bb163082` |
| `adjudicated` | `reports\review_fixtures\adjudicated_v1_2.jsonl` | `7d9a79f862622cbc60446921add7ea15ea4840a45cb4d3bd13402f8245577596` |
| `adjudication_manifest` | `reports\review_fixtures\adjudicated_v1_2.manifest.json` | `415cb1ebd791ea321e265f20deec7fe6c57340fe4e59e351dd84c2c7e35fb559` |

## Completion gates

| Gate | Result | Detail |
|---|---|---|
| `candidate_reviewer_alignment` | passed | Candidate and both reviewer files have matching IDs and spellings. |
| `review_protocol_satisfied` | passed | Both reviewers completed every word without unresolved status. |
| `agreement_report_available` | passed | Agreement was calculated on eligible completed review pairs. |
| `adjudicated_dataset_validated` | passed | Adjudicated data matches candidate IDs/spellings/order, its export manifest matches candidate/output hashes, all records are adjudicated, and validation has zero issues. |

## Reviewer progress

| Reviewer | Status | Reviewed | Needs review | Unreviewed |
|---|---|---:|---:|---:|
| reviewer_a | complete | 3 | 0 | 0 |
| reviewer_b | complete | 3 | 0 | 0 |

## Agreement

- Eligible word pairs: 3
- Excluded word pairs: 0
- Category presence agreement: 0.9666666666666667

## Review protocol

- Mode: `two_independent_reviewers`

## Final reviewed-data quality

- Words: 3
- Errors: 0
- Warnings: 0
- Review states: `{'adjudicated': 3}`

- Export manifest present and hash-matched: yes
- Export manifest matches annotation guide: yes
- Candidate IDs/spellings/order match: yes
- Record-level reviewer/date/limitation matches manifest: yes

> A passed structural quality report does not establish linguistic correctness. Review protocol and any documented limitation are reported separately; single-reviewer mode never implies independent agreement.
