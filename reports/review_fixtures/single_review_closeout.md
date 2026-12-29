# Phase 1 closeout report

- Status: **complete**
- Closeout ready: **yes**
- Candidate words: 3

- Annotation guide: `1.2`

## Input file evidence

| Input | Path | SHA-256 |
|---|---|---|
| `candidate` | `reports\review_fixtures\candidates.jsonl` | `50854173fff3f82a356a55a221895645a28fcc3fbb952cbd163615bc0c946c70` |
| `reviewer_a` | `reports\review_fixtures\reviewer_a.jsonl` | `0ec2619cd8c8386f35a0840be122c31b618a35234829c3b1b5b4a4a2bf19fa1d` |
| `reviewer_b` | `reports\review_fixtures\reviewer_b.jsonl` | `2caa0944324106ab28ec884e5a648a3fc4607de657953edd01e2bc5cbe1ae55f` |
| `annotation_guide` | `annotation_guide.md` | `0828b727fd5fdfa436969a2e38c739fec58549c1e2919b81015b8f13bb163082` |
| `adjudicated` | `reports\review_fixtures\single_review_export.jsonl` | `e9285f8337bb064d915295af218f429d927be341377918e3abce98de4c16f65c` |
| `adjudication_manifest` | `reports\review_fixtures\single_review_export.manifest.json` | `73c1bcc6e88ce2a8cc3bfccdd2b8571f42e9fb33fe88221a25f9628c6e2c057b` |

## Completion gates

| Gate | Result | Detail |
|---|---|---|
| `candidate_reviewer_alignment` | passed | Candidate and both reviewer files have matching IDs and spellings. |
| `review_protocol_satisfied` | passed | Both reviewers completed every word without unresolved status. |
| `agreement_report_available` | passed | Not applicable; the report records the single-reviewer limitation. |
| `adjudicated_dataset_validated` | passed | Adjudicated data matches candidate IDs/spellings/order, its export manifest matches candidate/output hashes, all records are adjudicated, and validation has zero issues. |

## Reviewer progress

| Reviewer | Status | Reviewed | Needs review | Unreviewed |
|---|---|---:|---:|---:|
| reviewer_a | complete | 3 | 0 | 0 |
| reviewer_b | complete | 3 | 0 | 0 |

## Agreement

Not calculated because both reviewer files are not complete.

## Review protocol

- Mode: `single_reviewer_with_documented_limitation`
- Single-reviewer limitation: Only one reviewer completed this synthetic fixture; independent agreement is unavailable.

## Final reviewed-data quality

- Words: 3
- Errors: 0
- Warnings: 0
- Review states: `{'human_reviewed': 3}`

- Export manifest present and hash-matched: yes
- Export manifest matches annotation guide: yes
- Candidate IDs/spellings/order match: yes
- Record-level reviewer/date/limitation matches manifest: yes

> A passed structural quality report does not establish linguistic correctness. Review protocol and any documented limitation are reported separately; single-reviewer mode never implies independent agreement.
