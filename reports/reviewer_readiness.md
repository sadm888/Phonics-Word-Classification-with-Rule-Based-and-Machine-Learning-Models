# Independent reviewer readiness

- Status: **blocked_on_review_or_adjudication**
- Evaluation ready: **no**
- Annotation guide: `1.2`

## Gates

| Gate | Result | Detail |
|---|---|---|
| `reviewer_alignment` | passed | Both reviewer files must match the candidate IDs, spellings, and order. |
| `two_independent_reviews_complete` | open | Reviewer states: {'reviewer_a': 'not_started', 'reviewer_b': 'not_started'}. |
| `ai_two_pass_review_complete` | open | No complete, structurally valid same-agent AI pass pair detected. |
| `agreement_calculated` | open | Agreement requires both complete, structurally valid reviewer files. |
| `adjudicated_data_validated` | open | Supply a validated adjudicated export aligned to the candidate pool. |
| `grouped_split_validated` | open | A split manifest for the adjudicated dataset must pass leakage and hash validation. |

## Reviewer progress

| Reviewer | Status | Reviewed | Needs review | Unreviewed |
|---|---|---:|---:|---:|
| reviewer_a | not_started | 0 | 0 | 300 |
| reviewer_b | not_started | 0 | 0 | 300 |

## Limitations

- This readiness report does not establish linguistic correctness or population representativeness.
- The current Phase 2 ML artifact was trained on a small, single-review pilot and is not a credible final comparator without an expanded development protocol.
- A category absent from the test partition has no meaningful category-specific performance estimate.
