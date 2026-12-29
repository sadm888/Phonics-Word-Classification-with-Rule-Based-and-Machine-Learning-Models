# Category and provider behavior verification

**Date:** 28 December 2026  
**Command:** `.venv-phase2\Scripts\python.exe scripts\verify_category_provider_behavior.py`  
**Python:** 3.14.2  
**Guide:** `annotation_guide.md` v1.2  
**Result:** **28/28 checks passed**

## Covered behavior

- Whole-word CV, VC, CVC, and CVCC checks cover the full listed examples (`so/to/no/me`, `it/in/is/an/at`, `cat/mat/pen/bin`, `bell/till/bend`) and use the complete spelling span; `ship` is not collapsed to CVC.
- All seven listed digraphs (`sh`, `ch`, `th`, `ph`, `wh`, `ng`, `ck`) are exercised; the checks also verify both `ch` spans in `church` and initial `wh` examples.
- Initial and final blend examples work; `black` keeps `bl` and `ck` as separate blend/digraph annotations, and `bell` does not get a doubled-letter blend.
- Magic E uses separate vowel and final-e spans, remains a candidate with a pronunciation warning, detects `make` and `kite`, and excludes `have` and `picture` in the current baseline.
- All 18 vowel-team spellings in guide v1.2 are exercised with a representative word and match their exact listed pattern.

The spelling coverage is `ai`/`pain`, `ay`/`play`, `ee`/`see`, `ea`/`meal`, `ie`/`pie`, `oa`/`boat`, `oo`/`moon`, `ou`/`cloud`, `ow`/`cow`, `oi`/`oil`, `oy`/`boy`, `au`/`author`, `aw`/`saw`, `ew`/`new`, `ue`/`blue`, `ui`/`fruit`, `or`/`corn`, and `igh`/`night`.
- Consonant-le spans for `table`, `little`, and `candle` are exercised with the pilot's Cambridge UK/US pronunciation records; each label is linked to its exact variant ID. `picture` does not receive Consonant-le from its sourced variants.
- `rabbit` receives Multisyllabic only with its sourced Cambridge pronunciation variants; conflicting one- and two-syllable fixtures remain isolated to the two-syllable variant. Sourced Cambridge three-syllable variants for `animal`, `computer`, and `remember` produce the expected variant-linked labels. `train` keeps both blend and vowel-team labels.
- `banana` remains unclassified from spelling alone and receives only Multisyllabic when the API is supplied a synthetic three-syllable test variant, matching the pronunciation gate.
- Mixed case and surrounding whitespace normalize as documented; malformed and unsupported API inputs raise `ValueError`.
- Rule output stays marked candidate and has spans. The ML provider returns bounded category scores and artifact provenance, marks span support false, and emits no spans.

## Evidence limits

The syllable-dependent checks use Cambridge-sourced UK/US pronunciation records for `table`, `little`, `candle`, `rabbit`, `picture`, `animal`, `computer`, and `remember` from the single-review pilot. Synthetic fixtures cover a conflicting-count case and the explicit `banana` API example. These checks exercise software behavior; they are not independent phonics review or model-accuracy evidence. Passing them does not establish general linguistic correctness or superiority over rules.

The checked ML artifact is `artifacts/pilot_baseline/tfidf_ovr_logistic.joblib`, SHA-256 `8937c0befbde2e9f53be28545cd2f3e8d8a8940e70c5d8ea6c0088046ca6deeb`.

The independent evaluation gate remains blocked: the current 300-word blind files are unreviewed, and the latest readiness check found no qualifying completed review pair. There is no independent agreement or adjudicated export. See `reports/adjudication_readiness.md` and `reports/reviewer_status.md`.
