# Independent reviewer handoff

**Status:** reviewer files are prepared and aligned; neither review has started.  
**Candidate set:** 300 words, frozen candidate SHA-256 `0eb243142ddc36f034cd1f93c49f82f40f6cdf4c6f37ea27b22307cff4c757b6`  
**Guide:** `annotation_guide.md`, version 1.2

## Assignments

- Reviewer A: edit only `data/independent_review/reviewer_a_blind.jsonl`.
- Reviewer B: edit only `data/independent_review/reviewer_b_blind.jsonl`.
- Both reviewers must work independently and must not see the other review, rule predictions, ML predictions, or one another's annotations.
- Share `annotation_guide.md` and `data/independent_review/REVIEW_INSTRUCTIONS.md` with both reviewers. Send each reviewer only their assigned JSONL file.

## Submission requirements

Return each completed JSONL under its assigned filename. Preserve all 300 rows, their order, word IDs, spellings, reviewer ID, guide version, and source metadata. Review all ten categories. A completed negative row uses `annotations: []`; an unresolved row uses `review_status: "needs_review"` with a note. Every annotation needs exact zero-based, end-exclusive spans and the required manual-review provenance. Do not infer pronunciation from spelling; the guide explains when pronunciation-dependent categories must remain unresolved.

Do not change the candidate file or either reviewer's assigned file while annotating. Do not convert a rule or ML suggestion into a reviewed label.

## Current readiness evidence

The readiness command was run against the two blind files. Their IDs, spellings, and order align with all 300 candidates; both contain 300 unreviewed rows and no structural issues. Readiness correctly remains blocked because no human reviews, agreement, adjudication, or adjudicated-data split exist. See `reports/reviewer_readiness.md` and `.json`.

After both completed files are returned, rerun the documented readiness command in `data/independent_review/REVIEW_INSTRUCTIONS.md`. Then calculate agreement, adjudicate disagreements in a separate worksheet, validate the adjudicated export, and create a grouped train/validation/test split before training or model selection.

