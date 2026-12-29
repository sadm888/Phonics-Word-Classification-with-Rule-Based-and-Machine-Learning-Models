# Python API and command-line verification

**Date:** 28 December 2026  
**Scope:** Focused API/CLI behavior checks plus wheel build and isolated installation. These checks cover product wiring, input errors, packaged schemas, and provider metadata. They do not establish phonics accuracy or replace Phase 3 independent evaluation.

## Results

| Area | Result |
|---|---|
| Source CLI version | `python -m phonics_ml --version` passed and reported `phonics-ml 0.2.0`. |
| Rule CLI JSON | `analyze-word train --format json` passed with candidate status, normalized/input word fields, exact spans, provider provenance, and the expected no-pronunciation warning. |
| Python rules API | `predict_word('train')` passed with the rule provider and candidate status. |
| Invalid words | API calls with `None`, an empty string, whitespace-separated words, and a non-ASCII spelling all raised `ValueError` (4/4). CLI input `two words` exited nonzero with a concise usage error. |
| Pronunciation validation | A pronunciation record with `syllable_count` but no `syllable_count_method` was rejected with a record-specific message. A valid pronunciation record was accepted by the rules API. |
| ML provider | The saved Phase 2 artifact produced an ML candidate for `train`; output identified `ml_tfidf_logistic`, marked span support false, and included a 64-character artifact digest. This confirms wiring, not prediction correctness. |
| Schema files | Both schema files parsed as JSON. Installed `get_schema_path` resolved the output schema inside the virtual environment's `share/giftolexia-phonics/schemas` directory. |
| Wheel build | Python 3.13 built `giftolexia_phonics-0.2.0-py3-none-any.whl` successfully. SHA-256: `670ffdfa74348fb982eac4709bf0f7aa26f19a1acc88400bc884fe610198fd03`. |
| Isolated install | The wheel installed into a temporary Python 3.13 virtual environment. Its installed `phonics-ml --version` and `phonics-ml analyze-word train --format json` commands both passed. |

## Completion and limits

The first Phase 4 release criteria for the local Python API and CLI are complete. The web, desktop, and mobile adapter remains deferred because no target application has been selected. Rule candidates remain unverified, and the ML baseline remains exploratory; independent accuracy evidence is still unavailable under Phase 3.
