# Local search and index verification

**Date:** 28 December 2026  
**Index schema:** 6  
**Index:** `data/index/phonics_catalog.sqlite3` (local generated file, ignored by Git)

## Results

| Check | Result |
|---|---|
| Full index verification | Passed. `valid: true`; 111,479 word rows and trie terminals; one trie root; 21,026 analyzer-unsupported rows; 42,887 frequency observations; SQLite `quick_check` returned `ok`. Catalog, registry, rule, builder, sidecar, and index hashes matched. |
| Repeated build | Passed. A second full schema 6 build produced the same SQLite SHA-256: `1592345d23e315ca483944376707788755884e8fa940c6b17a7a513ef65e3ce5`. |
| Stable word IDs | Passed. All 111,479 catalog rows have non-empty IDs; lookup for `train` returns `word_id: train`. IDs are included in filtered results. |
| Exact lookup | Passed. `TRAIN` normalizes to and finds `train`; an absent spelling returns no record. Source references and source-native metadata are preserved. |
| Prefix autocomplete | Passed. Zero, one, and many matches work; results are deterministic and alphabetical; the maximum 100-result limit works, while zero and over-maximum limits are rejected. The prefix trie is disk-backed. |
| Source and grade filters | Passed. Exact source and Lumi first-grade filters return records while preserving source-specific metadata. Words with multiple grade rows retain their original placements. |
| Category and pattern filters | Passed. Blend and pattern filters return rule-generated candidates and remain explicitly marked as unreviewed. Candidate annotations match direct Phase 4 rule output for checked words. |
| Frequency filter | Passed against schema 6. Filtering by Lingevo source, exact written-frequency measure, `VERB` context, and numeric range 70–80 for `train` returned the matching original value (`75.59`). The record retained all four source observations and added `matched_frequency_observations` containing only the matching row. Frequency observations remain separate and are not combined into a score. |
| Frequency filter errors and CLI help | Passed. The CLI rejects missing measure, non-finite bounds, and reversed ranges with concise errors. Top-level help describes frequency observations as a supported `search-words` filter. |
| Frequency ordering | Passed. Exact Lingevo written `VERB` observations sort descending (`be`, `have`, `do`, …) and ascending (`abject`, `absconded`, …); ties use alphabetical spelling order. Words without that exact observation sort last with a null sort value. CLI text names the direction and selected source/measure/context. Missing context is rejected. |
| Learner-level filter | API behavior is supported, but the catalog has **0 learner-level rows**, so meaningful result coverage is unavailable. |
| Stale/corrupt metadata detection | Passed in the recorded Phase 5 injected-fault checks. Catalog/registry/rule/builder/index hash mismatches, sidecar mismatch, SQLite quick-check failure, and word/trie/root/analyzer-support count mismatches are rejected. Schema 6 verification also checks frequency observation counts. |
| Errors and bounds | Passed in the recorded Phase 5 checks. Missing index, malformed catalog, invalid prefix, invalid result limits, attempts to overwrite the registry, and invalid output paths produce clear nonzero errors. |
| Build and storage | About 12 seconds; 298,352,640-byte SQLite file. The input JSONL is 211,566,842 bytes. See `reports/search_catalog_build.md`. |
| Reusable runtime acceptance | `python scripts/verify_search_index_runtime.py` passed **21/21** read-only checks against the current index, including exact lookup, autocomplete, provenance filters, category/pattern candidate status, frequency filtering/ordering, missing observations, and invalid inputs. |
| Packaged CLI | Passed. Built `giftolexia_phonics-0.2.0-py3-none-any.whl` with Python 3.14, installed it into an isolated target, invoked `search-words --help`, and ran an installed frequency-order JSON query for `train`; it returned the expected `VERB` value `75.59`. Wheel SHA-256: `1aee28e3ce09fcd576b74f7ff6a07fa101301413f60bf0ab4bcf93584200e890` (113,424 bytes). |
| Attribution/package boundary | Source/artifact attribution requirements are consolidated in the root `README.md` and `data/source_registry.csv`. `data/index/` is ignored and the SQLite catalog is not package data. Review license notices before distributing derived data or an index. |

## Limits

- Search category filters return rule-generated candidates, not reviewed phonics labels.
- The catalog has no learner-level placements, so CEFR/other learner-level filters have no matching data.
- Grade placements preserve source-native labels and do not imply equivalence to Indian Classes or universal grade suitability.
- Search indexes vocabulary and provenance, not definitions or semantic relevance.
- Phase 4 analysis accepts ASCII-letter spellings only; other source-valid catalog spellings remain searchable but have `analysis_supported: false`.

## Closeout

Phase 5's first local search/index release is complete within the documented scope. The current schema 6 index is reproducible and passes integrity verification; lookup, autocomplete, source/grade/category/pattern/frequency filters, and bounds work. Deferred product work and classifier evaluation remain tracked separately in Phase 6.
