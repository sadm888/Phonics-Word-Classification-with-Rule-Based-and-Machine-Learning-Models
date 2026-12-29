# Phonics word classification: annotation guide

**Version:** 1.2  
**Status:** Frozen for the Phase 1 ten-category 150-word pilot as of 2026-12-27. This is an operational project specification, not a universal phonics standard. The bounded assumptions in section 11 remain visible; annotators should mark uncertain words rather than change the rules. A later rule change requires a new guide version and a recorded rationale.

## Version history

- **1.2 (2026-12-27):** Freeze operational rules for the 150-word pilot; clarify variant-specific pronunciation treatment and required pronunciation provenance; clarify blend spans exclude listed digraphs and must contain consonants only; preserve unresolved lexical/pronunciation edge cases as `needs_review`.
- **1.1:** Ten-category pilot draft with whole-word structural labels, exact local spans, source provenance, and documented linguistic assumptions.

## 1. Purpose

This guide defines how to label English words for the ten categories selected for this independent project. The target vocabulary is commonly used English for learners across Classes 1–10, without tying the data to one board or institution. The dataset and classifiers must support more than one applicable category per word and preserve the exact spelling span responsible for each local pattern.

The categories mix different kinds of information:

- **Whole-word written letter shapes:** `CV`, `VC`, `CVC`, `CVCC`.
- **Local spelling patterns:** `Consonant Digraph`, `Consonant Blend`, `Magic E`, `Vowel Team`, `Consonant-le`.
- **Pronunciation-derived word property:** `Multisyllabic`.

Keep these layers distinct in the annotation fields. Do not infer a pronunciation label from spelling alone, and do not make the categories mutually exclusive.

## 2. Category IDs

Use the following stable IDs in data and code. Display names may be title-cased in a user interface.

| ID | Display name |
|---|---|
| `cv` | CV |
| `vc` | VC |
| `cvc` | CVC |
| `cvcc` | CVCC |
| `consonant_digraph` | Consonant Digraph |
| `consonant_blend` | Consonant Blend |
| `magic_e` | Magic E |
| `vowel_team` | Vowel Team |
| `consonant_le` | Consonant-le |
| `multisyllabic` | Multisyllabic |

Do not add extra category IDs without recording a schema change. A detailed subtype or pattern identifier can be recorded in `matched_pattern` or `pattern_kind` while retaining the required category.

## 3. Annotation record and offsets

Store one JSON object per normalized word (or pronunciation variant when the annotation depends on pronunciation). A word has an `annotations` array. Every annotation is an independent claim with its own category, pattern, span segments, explanation, provenance, method, and review status.

### 3.1 Span convention

- Normalize `word` to lowercase Unicode text before measuring offsets. Keep the original source spelling separately if normalization changes it.
- Offsets are zero-based character offsets into the normalized `word`.
- `end` is exclusive.
- Every segment must satisfy `word[start:end] == text`.
- A local contiguous pattern has one segment. A discontinuous pattern has several segments. Never invent a continuous span over letters that are not part of the pattern.
- For the four whole-word letter-shape categories, use the whole-word span `[0, len(word))` and place the template in `matched_pattern`.

### 3.2 Recommended record shape

```json
{
  "word_id": "train",
  "word": "train",
  "original_forms": ["train"],
  "word_source_refs": [],
  "review_status": "unreviewed",
  "review_notes": [],
  "grade_placements": [],
  "pronunciations": [],
  "annotations": [
    {
      "category": "consonant_blend",
      "matched_pattern": "tr",
      "segments": [{"start": 0, "end": 2, "text": "tr"}],
      "rationale": "Both adjacent consonants contribute consonant sounds in sequence.",
      "pronunciation_variant_id": null,
      "source_refs": [],
      "annotation_method": "manual",
      "verification_status": "candidate",
      "confidence": null,
      "ambiguity_notes": []
    },
    {
      "category": "vowel_team",
      "matched_pattern": "ai",
      "segments": [{"start": 2, "end": 4, "text": "ai"}],
      "rationale": "The project-listed adjacent vowel spelling ai occurs here.",
      "pronunciation_variant_id": null,
      "source_refs": [],
      "annotation_method": "manual",
      "verification_status": "candidate",
      "confidence": null,
      "ambiguity_notes": []
    }
  ]
}
```

Suggested `annotation_method` values: `imported`, `rule_generated`, `manual`. Suggested annotation `verification_status` values: `candidate`, `reviewed`, `human_reviewed`, `adjudicated`, `gold`, `needs_review`, `rejected`. Use `reviewed` for an individual human pass, `adjudicated` after resolving reviewer differences, and `gold` only when the project explicitly freezes the record as an evaluation target. A `source_refs` entry should point to a source registry record with a stable source name/version/URL/license. `word_source_refs` records where the candidate spelling came from; annotation `source_refs` records evidence for that phonics claim. Do not fabricate a source; use an empty array or explicit unknown status until provenance is known.

Pronunciation data belong in `pronunciations`, not in the category name. Each populated pronunciation record must preserve a stable `id`, `dialect` or `variety`, `transcription_system`, `transcription`, and `source_id` plus `source_version`. If `syllable_count` is present, store a positive integer and a `syllable_count_method`; if a syllable breakdown is present, store it as a list of syllable strings. If a category depends on pronunciation, connect the annotation to the pronunciation variant it was checked against. Keep `pronunciations: []` when no sourced pronunciation record is available.

For the separate adjudicated dataset, add a record-level `adjudication` object with `adjudicator` (name or stable project ID), ISO `date` (`YYYY-MM-DD`), and `status` (`resolved` or `needs_review`). Keep the reviewer files and worksheet unchanged; this field records the final adjudication pass.

An empty `annotations: []` with `review_status: "reviewed"` means the reviewer completed the word and found none of the ten categories. For an unreviewed word, use `annotations: null` and `review_status: "unreviewed"`; do not use an empty list to mean “not done.” If the reviewer completed the pass but an issue remains unresolved, use `review_status: "needs_review"`, keep confirmed claims only, and record the unresolved question in word-level `review_notes` (or on the relevant annotation in `ambiguity_notes`). `review_status` is the canonical word-level status. If it is present, it is authoritative; `word_review_status` and a record-level `verification_status` are supported as fallbacks when the canonical field is absent. Do not put annotation-level status in place of the word status.

### 3.3 Non-contiguous Magic E spans

For `cake`, annotate `a` and final `e` as two segments: `[1,2)` and `[3,4)`. `matched_pattern` is `a_e`. Do not mark `ake` as the span. The consonant between the vowel and final `e` is context for the pattern but is not one of the paired pattern letters under this span convention.

### 3.4 Example with overlapping categories

`train` receives separate annotations for `tr` (`consonant_blend`) and `ai` (`vowel_team`). Neither annotation absorbs the other. A structural category, if the word fits one, is a separate whole-word annotation.

### 3.5 Worked span reference

The examples below show the span format, not source-backed records for a production dataset. The word range uses zero-based, end-exclusive offsets. Each listed occurrence is a separate annotation.

| Category | Word | `matched_pattern` | Segment(s) | Rationale |
|---|---|---|---|---|
| `cv` | `so` | `CV` | `[0,2): so` | The whole two-letter word follows consonant-vowel order. |
| `vc` | `in` | `VC` | `[0,2): in` | The whole two-letter word follows vowel-consonant order. |
| `cvc` | `cat` | `CVC` | `[0,3): cat` | The whole three-letter spelling follows consonant-vowel-consonant order. |
| `cvcc` | `bell` | `CVCC` | `[0,4): bell` | The whole four-letter spelling follows consonant-vowel-consonant-consonant order. |
| `consonant_digraph` | `church` | `ch` | `[0,2): ch` and `[4,6): ch` | The initial and final listed digraphs are recorded independently. |
| `consonant_blend` | `train` | `tr` | `[0,2): tr` | Both consonant letters contribute sounds in sequence. |
| `magic_e` | `cake` | `a_e` | `[1,2): a` and `[3,4): e` | The preceding vowel and final `e` are two discontiguous segments. |
| `vowel_team` | `night` | `igh` | `[1,4): igh` | Use the smallest project-listed sequence. |
| `consonant_le` | `table` | `ble` | `[2,5): ble` | Use the provisional final-three-letter span; the required syllable evidence belongs in pronunciation metadata. |
| `multisyllabic` | `rabbit` | `MULTISYLLABIC` | `[0,6): rabbit` | Add this annotation only when a linked pronunciation record supports a count of at least two syllables. |

These examples do not settle pronunciation-dependent cases. For a real annotation, attach the pronunciation source and variant used for `consonant_le` or `multisyllabic`; if it is not available, preserve the uncertainty as `needs_review`.

## 4. Category definitions

### 4.1 CV

Apply when the **entire normalized word has exactly two letters** in the order consonant + vowel. Examples: `so`, `to`, `no`, `me`.

Record `matched_pattern: "CV"` and the full word span. This is a written-letter shape, not a claim that each letter maps to one phoneme. A word with extra letters does not get `cv` merely because it contains a two-letter substring with that shape.

### 4.2 VC

Apply when the entire normalized word has exactly two letters in the order vowel + consonant. Examples: `it`, `in`, `is`, `an`, `at`.

Record `matched_pattern: "VC"` and the full word span. Apply the same whole-word rule as CV.

### 4.3 CVC

Apply when the entire normalized word has exactly three letters in the order consonant + vowel + consonant. Examples: `cat`, `mat`, `pen`, `bin`.

Record `matched_pattern: "CVC"` and the full word span. This is literal alphabet-letter shape for the pilot, not a phoneme count. A spelling containing a digraph is not collapsed to one letter for this label. Thus `cat` is CVC; `ship` is not CVC because it has four written letters, though it can receive a Digraph annotation for `sh`.

### 4.4 CVCC

Apply when the entire normalized word has exactly four letters in the order consonant + vowel + consonant + consonant. Examples: `bell`, `till`, `bend`.

Record `matched_pattern: "CVCC"` and the full word span. Double consonants count as two written letters for this structural category. They do not automatically count as a consonant blend or a digraph.

### 4.5 Consonant Digraph

The projectâ€™s initial spelling list is: `sh`, `ch`, `th`, `ph`, `wh`, `ng`, `ck`. Find occurrences in initial, medial, or final positions where they function as the listed consonant spelling unit. Annotate every distinct qualifying occurrence separately.

Examples include `sh` in `ship`, `ch` in `chop` and both occurrences of `ch` in `church`, `ph` in `phone`, `wh` in `what`, and `ng` in `king`.

Check the selected pronunciation where needed. In particular, `ng` may have different sound behavior across words, and `wh` varies by accent. If the spelling appears but its function is uncertain under the chosen convention, record the occurrence as `needs_review` with a pronunciation note rather than silently asserting it as a confirmed digraph. `ck` is a project-listed consonant spelling unit even though it commonly represents /k/.

Do not annotate every adjacent consonant pair as a digraph. The pair must be in the project inventory or be added by a documented schema revision.

### 4.6 Consonant Blend

Apply to a contiguous sequence of two or more consonant letters when each letter contributes its own consonant sound in sequence. Examples: initial `fr` in `Friday`, `sc` in `scale`, `st` in `stop`; other common initial patterns include `bl`, `br`, `cl`, `cr`, `dr`, `fl`, `gl`, `gr`, `pl`, `pr`, `sk`, `sl`, `sm`, `sn`, `sp`, `sw`, and `tr`.

Final blends may also be annotated when their consonant sounds are retained, for example `nd` in `bend`, `nt` in `tent`, or `mp` in `lamp`. This list is illustrative, not a claim that every sequence is a blend in every word. The initial rule baseline uses a conservative starter inventory; a sequence outside it may still qualify under this definition and should be reviewed rather than assumed negative.

Mark the maximal contiguous sequence that meets the definition, unless a digraph lies inside it. Do not include a digraph in a blend span. For example, in `black`, annotate `bl` as a blend and `ck` as a digraph. Do not label the doubled `ll` in `bell` as a blend merely because two consonant letters are adjacent.

### 4.7 Magic E

Apply when a word or syllable ends in a consonant + silent `e`, and that final `e` participates in the common pattern that changes the preceding vowel to a long-vowel sound. Examples: `a_e` in `cake` and `make`; `i_e` in `kite`.

Record the preceding vowel and final `e` as two segments; the intervening consonant(s) are not part of those segments. Verify the vowel sound using a documented pronunciation source or human review. Do not label every word ending in `e`. Common exception candidates such as `have`, `give`, `love`, and `come` should not receive Magic E unless the adopted project definition explicitly says otherwise. If only part of a multisyllabic word uses the pattern, record the local span and relevant pronunciation/syllable context.

### 4.8 Vowel Team

The project-listed spelling inventory is: `ai`, `ay`, `ee`, `ea`, `ie`, `oa`, `oo`, `ou`, `ow`, `oi`, `oy`, `au`, `aw`, `ew`, `ue`, `ui`, `or`, `igh`.

For this project taxonomy, annotate a listed spelling occurrence as `vowel_team` and store its exact local span. Use the smallest listed sequence. The inventory includes pair, trigraph, and vowel-plus-r patterns; therefore store a `pattern_kind` or `matched_pattern` so that `igh` and `or` are not confused with two-letter vowel pairs. This preserves the requested category without claiming that every member is linguistically the same kind of unit.

Do not assume that one spelling has one pronunciation. `ea`, `oo`, `ou`, `ow`, `ie`, and other listed patterns may vary across words or dialects. Record the wordâ€™s pronunciation separately and add an ambiguity note when the reading is variable. The spelling-pattern annotation can remain valid even when the sound differs, as long as the project definition categorizes the listed spelling sequence itself.

### 4.9 Consonant-le

Apply when a word has at least two syllables and ends in a consonant followed by `le`, as in `table`, `little`, and `candle`. The provisional local span is the final three letters: `ble`, `tle`, `dle`. Record a syllable boundary when verified, such as `ta|ble`.

The label depends on syllabification and pronunciation, so attach it to a pronunciation variant or mark it `needs_review` if the syllable count/boundary is not supported. Do not infer the label merely from a final `le` sequence in a one-syllable or ambiguous word.

### 4.10 Multisyllabic

Apply when a verified pronunciation has two or more syllables. This category is **not mutually exclusive** with any other category. For example, a multisyllabic word may also contain a digraph, blend, vowel team, Magic E, or Consonant-le pattern.

Record syllable count and, where the source supports it, syllable breakdown. Attach the label to a pronunciation variant when counts differ across pronunciations. If the count is unknown, do not guess; mark it `needs_review`. Do not apply the earlier project draftâ€™s earlier â€œonly when no other category describes the wordâ€ wording; the current rule is the explicit 2+ syllable definition, independently applied.

## 5. Letter and pronunciation conventions

### 5.1 Provisional letter classes for structural labels

For CV/VC/CVC/CVCC, provisionally define `V` as one of the written letters `a`, `e`, `i`, `o`, `u`; define `C` as another English alphabet letter. Under this literal scheme, `y` is provisionally a consonant letter. Record this as a convention, not a statement about its sound. Words with `y` functioning as a vowel may need a review note or a future word-specific rule.

Structural labels use spelling length and order only. Do not reduce a digraph to one structural slot. For instance, `ship` has four written letters and is not CVC under this literal scheme; it can still have a `consonant_digraph` annotation for `sh`.

### 5.2 Pronunciation variants

Do not treat CMUdictâ€™s North American pronunciation as authoritative for Indian English. If CMUdict is used, record its dialect as North American/US and retain it as one source-specific variant. Add Indian English variants only when supported by a chosen Indian English pronunciation resource or expert/human review. Do not merge distinct pronunciations into one transcription.

For a word with variants, store separate pronunciation records. Pronunciation-dependent annotations should reference the variant. Spelling-only structural labels can remain word-level.

### 5.3 Syllables

Store `syllable_count`, `syllable_breakdown`, source, and method separately. Mark a count as derived if it was calculated from a phoneme transcription rather than supplied/reviewed. A derived syllable count is not automatically a verified syllable division.

## 6. Multiple labels, repeated patterns, and no-label words

- One word may receive multiple categories.
- Each local occurrence is its own annotation, even when the same category occurs more than once.
- Whole-word structural labels use a full-word span; local categories use only the relevant letters.
- A word may have both a structural label and local pattern labels.
- A word may receive no category; do not force one.
- Preserve overlaps and adjacency as separate annotations. If two proposed spans overlap, explain why and verify that they represent distinct project-defined features.
- A duplicated word with different pronunciations should be represented as one normalized spelling with multiple pronunciation records where possible, not duplicated training rows that leak across splits.

## 7. Review and provenance workflow

1. Freeze the guide version and pronunciation/source convention for each annotation round.
2. Reviewer A and Reviewer B independently annotate the same word list without seeing each otherâ€™s annotations.
3. Preserve each original reviewer file unchanged.
4. Compare category presence, category-specific exact spans, and pronunciation-dependent decisions. For Magic E, exact span agreement requires both vowel and final-e segments to match.
5. Report raw agreement counts and disagreements per category. A prevalence-aware statistic such as Cohenâ€™s kappa may be included, with small-sample/prevalence limitations stated. Report exact span agreement separately; category agreement alone is not enough.
6. Adjudicate disagreements with a qualified reviewer. Update the guide and keep the adjudicated record in a separate file from both original passes.
7. Only adjudicated human-reviewed annotations qualify as ground truth for classifier evaluation. Imported and rule-generated annotations are candidate labels until reviewed.
8. Record source version, URL, license, retrieval date, and transformations for every external source. Record reviewer identity or stable pseudonym and annotation date.

## 8. Dataset validation checklist

Automated checks can verify structure, but not whether a linguistic annotation is correct. The dataset validator should check:

- unique `word_id` and normalized word rules;
- valid category IDs;
- required fields and valid enum values;
- every segment has `0 <= start < end <= len(word)` and exact text match;
- whole-word structural labels span the complete word and their template matches the letters;
- `cv`, `vc`, `cvc`, and `cvcc` use the required exact word length/order;
- `magic_e` has a one-letter vowel segment, at least one intervening consonant letter, and final `e` as discontiguous segments;
- `vowel_team` uses a project-listed pattern;
- `consonant_blend` uses a contiguous consonant-only span and does not reuse a listed digraph span;
- reviewed `consonant_le` and `multisyllabic` annotations have a linked pronunciation record with an integer syllable count >= 2;
- no duplicate identical annotation for the same word/category/spans/variant;
- pronunciation variants remain distinct and have source/dialect/transcription metadata;
- grade/source records are not collapsed across incompatible curricula;
- source, method, verification status, and ambiguity fields are present or explicitly unknown;
- candidate/imported/rule-generated labels are not mistaken for human gold labels.

Generate a quality report with total and unique words, verification counts, category support, grade/source distributions, missing-field percentages, duplicate counts, conflicts, and ambiguous/unverified counts. Call these **dataset quality statistics**, not dataset accuracy. Linguistic accuracy requires human-reviewed ground truth.

## 9. Evaluation contract

Evaluate only against a manually adjudicated, held-out ground-truth set. Never evaluate a rule or model against labels produced by that same rule/model and present it as independent accuracy.

### Word-level category metrics

Report exact-match accuracy, micro precision/recall/F1, macro precision/recall/F1, and per-category precision/recall/F1/support. Include per-category false positives and false negatives. Do not rely on ordinary accuracy alone.

### Span-level metrics

A true positive requires both the category and exact start/end boundaries to match. Report category-aware exact-span precision, recall, and F1, plus counts of boundary-only near misses. Discontinuous Magic E annotations match only if both segments match.

### Splits and generalization

Keep train, validation, and test separate. The pipeline defaults to a reproducible grouped 50/50 train/test split; use the optional 50/25/25 train/validation/test split when validation is needed for threshold or model selection. Group morphological relatives and pronunciation variants to reduce leakage. Balance multi-label categories and source-specific grade bands where group constraints allow. Include common words, unfamiliar words with known patterns, new combinations of known patterns, overlapping labels, and a separate challenge set for ambiguous/rare patterns. Never tune thresholds or architecture on the final test set.

The 143-word current draft is too small and not independently reviewed; it cannot support reliable final performance claims. Pilot metrics, if later computed after adjudication, must be labeled exploratory.

## 10. Source-mapping principles

Use source labels as candidates, not unquestioned ground truth:

- Lira grapheme/phoneme paths and rule IDs can propose Digraph, Blend, Vowel Team, Magic E, and some Consonant-le spans. Map each rule explicitly and review it against this guide.
- CV/VC/CVC/CVCC are computed from the normalized written word under the literal letter convention; do not map them from phoneme count.
- Multisyllabic can be derived from a pronunciation-specific syllable count, with source and method retained.
- CMUdict provides North American pronunciations, not Indian English truth.
- Grade/curriculum sources are separate from phonics annotations. Keep grade values source-specific.
- Do not scrape or redistribute a dictionary/textbook without verified rights. A downloadable file or public website is not itself a reuse license.

## 11. Documented assumptions and future review

This is an independent project with no school or institutional approval gate. The project owner has fixed the written-letter interpretation and retained the ten-category inventory. The following linguistic and curriculum details remain working assumptions; record uncertainty per word and revise the guide if future expert review or pilot disagreement shows a recurring problem:

1. For written-letter templates, `a,e,i,o,u` are vowels and other English letters, including `y`, are provisionally consonants. Treat this as an orthographic convention, not a sound claim.
2. The Digraph inventory is `sh,ch,th,ph,wh,ng,ck`; the Vowel Team inventory is `ai,ay,ee,ea,ie,oa,oo,ou,ow,oi,oy,au,aw,ew,ue,ui,or,igh`. The listed membership is fixed for this guide, while individual pronunciation/function edge cases can be marked `needs_review`.
3. Pronunciation-sensitive labels depend on the variant used. Keep North American and Indian English variants separate; no single source is assumed to represent all English speakers.
4. Magic E requires the relevant long-vowel pattern. Words such as `have`, `give`, `love`, and `come` are exception candidates and should not be labeled without evidence under the chosen convention. This ten-category schema has no separate Silent Letter category.
5. Consonant blends use a phonological test and the maximal qualifying sequence, excluding digraph spans. The illustrative list is not exhaustive; ambiguous sequences should be flagged.
6. Consonant-le provisionally uses a final consonant + `le` functioning as an unstressed final syllable and a final-three-letter span. Keep syllabification evidence/method and flag uncertainty.
7. Multisyllabic is independently applied at two or more syllables for a recorded pronunciation variant. If variants differ, retain variant-specific labels rather than collapsing them.
8. No grade scale is universal for this project. Store source-specific grade/level placements and avoid converting CEFR or US grade values into a single Classes 1–10 label without a sourced crosswalk.
9. Prefer licenses allowing modification, redistribution, and commercial use. Document share-alike obligations and keep restricted sources out of distributable artifacts unless their terms clearly permit intended use.

These assumptions do not block pilot annotation. Keep the guide versioned and record future changes rather than silently changing category meanings.
## 12. Current pilot warning

The existing `data/pilot_annotations_draft.jsonl` was built for the previous five-category scope. It is **not** a reviewed ten-category pilot. It lacks the four structural labels, Consonant-le, and Multisyllabic annotation, and has no verified grade placements or source-backed annotation provenance. Keep it as a historical draft. Create a new project-scope pilot under this guide. Obtain independent annotations before publishing agreement or model results; if only one annotator is available, state that limitation.





