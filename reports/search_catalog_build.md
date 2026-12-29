# Local search catalog build

**Date:** 28 December 2026 (schema v6 rebuild verification)  
**Source:** `data/normalized/merged_candidates.jsonl`  
**Index:** `data/index/phonics_catalog.sqlite3` (ignored, generated artifact)

## Build result

- Input candidate records: **111,479**
- Searchable source-valid spellings indexed: **111,479**
- Spellings marked unsupported by the narrower Phase 4 analyzer: **21,026**
- Frequency observations indexed: **42,887**
- SQLite index size: **298,352,640 bytes**
- Build command elapsed time: about **12 seconds** on the current project environment
- Search index schema: **6**
- Catalog SHA-256: `3d2e96fa26f374ccb12c5fa5949665dce71db0d17df5abfb9348b26f14e9c397`
- Source registry SHA-256: `5fa993631906ec925bde25b3eb577cb750dcbeac899f5d45529b9caf52839bc0`
- Rule implementation SHA-256: `09cd61b7b13f7d91cd3407471c39cb0716739487827bbfecaeb5021b89c69495`
- Index builder/validator source SHA-256: `be5bd647ca026e84e9502805260d5951132cd7a90f1384a8707ca2502d127c26`
- SQLite index SHA-256: `1592345d23e315ca483944376707788755884e8fa940c6b17a7a513ef65e3ce5`

The index preserves stable word IDs and source-native metadata, including original forms, grades, learner levels, and frequency observations. Its trie stores one character and parent ID per node. Frequency rows retain source, measure, context, raw value, and parsed numeric value separately. The index includes apostrophe and hyphen spellings; `analysis_supported` marks spellings that the stricter Phase 4 analyzer cannot accept. Volatile timestamps are omitted. A second full schema 6 build reproduced the same SQLite SHA-256 after adding explicit query-matched frequency observations to search results. The sidecar contains catalog, registry, rule, builder, and index hashes. Generated index files are ignored by `.gitignore`.

The SQLite index is **86,785,798 bytes** larger than the 211,566,842-byte input JSONL (about **1.41×**). The v6 word-first frequency index adds storage to keep exact-context ordering efficient.

## Verification status

Current index integrity, source hashes, row counts, frequency count, and reproducibility passed. Query behavior and limitations are recorded in `reports/search_index_verification.md`.
