# Package build and installed CLI verification

**Date:** 28 December 2026  
**Build Python:** 3.14.2  
**Wheel:** `giftolexia_phonics-0.2.0-py3-none-any.whl`  
**Wheel size:** 113,955 bytes  
**Wheel SHA-256:** `ea09a78fa0d9ad3a10c99b190fe4fe1936cf4506c9b58e2930b00b70103128b9`

## Checks

| Check | Result |
|---|---|
| Build | `python -m pip wheel . --no-deps --wheel-dir artifacts/package_check` passed with the isolated PEP 517 build environment. |
| Isolated install | The wheel installed successfully into a clean temporary Python 3.14 virtual environment with `--no-deps`. |
| Installed version command | `phonics-ml --version` printed `phonics-ml 0.2.0`. |
| Installed one-word analysis | `phonics-ml analyze-word train --format json` returned candidate rule annotations with exact spans, warnings, and provider metadata. |
| Installed search help/query | `phonics-ml search-words --help` passed. A prefix query for `train` against the current schema 6 index returned exactly `train` with candidate status and source provenance. |
| Packaged schemas | Both installed schema paths resolved under `share/giftolexia-phonics/schemas`; both files parsed as JSON. |
| README in tested wheel | This check covered the README configured before consolidation. The canonical root README was configured afterward; rebuild and recheck the wheel before distributing it. |
| Distribution boundary | Wheel contains the Python package, README, and two prediction schemas. It does not contain raw source datasets or the generated SQLite index. |

## Limits

The isolated install used `--no-deps`, so the optional ML dependencies were not installed in that environment. The ML provider contract and saved model are checked separately by `reports/category_behavior_verification.md`. This package check verifies the base wheel's CLI, rules, search command, and schemas; it does not provide model-accuracy evidence.

