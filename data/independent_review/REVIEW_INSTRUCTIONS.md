# Phase 3 review instructions

> **Plan update:** The owner selected a time-limited pseudo-label route. The current `reviewer_*_completed.jsonl` files are rule-generated candidates; they are not human reviews and should not be manually relabeled as `reviewed`. Use `reports/pseudo_label_agreement.md` for the fast exploratory result. The instructions below apply only if the project later chooses the independent human-review route.

## What this review is for

This is a new, independent evaluation candidate set of 300 words. Two people must label it independently. Their files must be separate and must not include model or rule suggestions. The review process does not measure model accuracy yet; after the two passes, differences are checked and adjudicated.

## Files

- Read the frozen guide: [`../../annotation_guide.md`](../../annotation_guide.md), version 1.2.
- Reviewer A edits only `reviewer_a_blind.jsonl`.
- Reviewer B edits only `reviewer_b_blind.jsonl`.
- Keep `candidates.jsonl` unchanged.
- Do not open or compare the other reviewer’s file until both reviews have been submitted.
- Do not open `artifacts/independent_rule_predictions.jsonl` or any ML output while annotating.

## How to edit a reviewer file

The file is JSON Lines: each physical line is one complete JSON object. Use a JSONL-aware editor or a small script/UI that parses and writes one JSON object per line. Do not paste the whole file into a spreadsheet and save it as CSV. Preserve exactly 300 lines and their order.

For every row, keep these fields unchanged:

- `word_id`
- `word`
- `annotation_guide_version`
- `word_source_refs` and `candidate_input_refs`
- source-backed metadata such as `grade_placements`, `frequency_observations`, and `pronunciations`

Edit only `annotations`, `review_status`, and `review_notes`. Keep `reviewer_id` as assigned (`reviewer_a` or `reviewer_b`).

For each word:

1. Consider all ten categories in the guide, not just the obvious pattern.
2. Replace `annotations: null` with a JSON array. Use `[]` only if you completed the review and no category applies.
3. Set `review_status` to `reviewed` if you completed the word without unresolved questions. Set it to `needs_review` if any relevant category or pronunciation question remains unresolved; describe it in `review_notes`.
4. For each supported annotation, use `annotation_method: "manual"`, `verification_status: "reviewed"`, a concise `rationale`, a `matched_pattern`, `source_refs` (usually `[]` unless you used a registered external phonics source), and exact `segments`.
5. Use zero-based, end-exclusive offsets. For each segment, set `text` to exactly `word[start:end]`. Keep each repeated occurrence as a separate annotation.
6. For Magic E, use two segments: the preceding vowel and final `e`, such as `cake`: `[1,2)` and `[3,4)`.
7. Do not infer pronunciation from spelling. The pool has no pronunciation records, so leave pronunciation-dependent `consonant_le` and `multisyllabic` claims unresolved unless you have a real source. If you add pronunciation evidence, include its source, version, dialect, transcription system, transcription, syllable count/method, and link the annotation to its variant ID.

## Example rows

Completed negative:

```json
{"word_id":"phase3-example","word":"xyz","annotations":[],"review_status":"reviewed","review_notes":[],"reviewer_id":"reviewer_a","annotation_guide_version":"1.2"}
```

One confirmed CVC annotation object for `cat` (put this inside that row's `annotations` array; the actual row must retain all its original metadata):

```json
{"category":"cvc","matched_pattern":"CVC","segments":[{"start":0,"end":3,"text":"cat"}],"rationale":"The complete three-letter word follows consonant-vowel-consonant order.","annotation_method":"manual","verification_status":"reviewed","source_refs":[],"ambiguity_notes":[]}
```

The examples illustrate fields only. Follow the full guide for deciding whether a category applies.

## Before submitting

- Every row has a list in `annotations`; no row remains `null` after a completed pass.
- Every row is `reviewed` or explicitly `needs_review` with a note.
- IDs, spellings, order, reviewer ID, guide version, and source metadata are unchanged.
- Every annotation has a valid project category and exact span(s).
- JSON parses, one object per line, exactly 300 lines.
- Save the completed file under the same assigned path or return it to me with a clear filename. Do not overwrite or modify the other reviewer’s file.

## What happens after both files are returned

I will run the alignment/status report and agreement calculation, generate a separate adjudication worksheet, and check every disagreement. A designated adjudicator must resolve disagreements without editing either original review file. Then I will export and validate the adjudicated dataset and prepare a grouped split. I will not generate a score or call this an independent benchmark until those gates pass.

Run the current readiness check from the project root:

```powershell
.venv-phase2\Scripts\python.exe -m phonics_ml.cli phase3-readiness data\independent_review\candidates.jsonl data\independent_review\reviewer_a_blind.jsonl data\independent_review\reviewer_b_blind.jsonl --guide annotation_guide.md --registry data\source_registry.csv --output reports\independent_readiness.json
```

The report is at `reports/adjudication_readiness.md` and `.json`.
