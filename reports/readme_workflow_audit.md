# README and review workflow audit

**Date:** 29 December 2026  
**README:** `README.md` (the single repository and package readme)

## Checks and corrections

| Item | Result |
|---|---|
| Current Phase 3 `pilot-status` command | Passed using the documented current candidate and two blind reviewer paths. Result: 300 rows, alignment true, both reviewers `not_started`. Output: `reports/release_human_review_status.json`. |
| Current Phase 3 `phase3-readiness` command | Passed in the previous Phase 6 check. The command writes to `reports/release_human_review_readiness.json`, preserving the separate AI-pass readiness report. |
| Installed CLI examples | `phonics-ml --version`, `analyze-word train --format json`, `search-words --help`, and a live prefix query passed in the isolated wheel check. See `reports/package_install_verification.md`. |
| Source overlap inputs | Updated the example to use the existing `lingevo_combined.jsonl`, `lumi_grades_1_10.jsonl`, and `esdb_en_US.jsonl` files. |
| Pilot coverage input | Updated the merged-candidate example to the existing `merged_candidates.jsonl`. |
| Reviewer commands | Replaced the nonexistent completed-review filename with explicit independent-review templates and added a warning that same-agent AI-assisted Phase 3 completed files cannot count as independent human reviews. |
| Independent accuracy workflow | Added ordered review, readiness/agreement, adjudication/export, validation/split, and train/test comparison gates with explicit stop conditions. The README explains that zero eligible agreement words and blocked worksheet rows mean later commands must not run yet. |

Commands with placeholder input paths are labeled as templates. Package/API/CLI instructions, source-attribution notes, and Phase 3 pool context are consolidated in root `README.md`. The Phase 3 pool generator no longer creates a nested README. The wheel must be rebuilt before distribution so its metadata uses the root README.

