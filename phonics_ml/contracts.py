"""Code-level constants shared by prediction providers."""

PREDICTION_SCHEMA_VERSION = 1
ML_INSTALL_HINT = (
    'Install the ML extra with `python -m pip install "giftolexia-phonics[ml]"`; '
    'from a source checkout, use `python -m pip install ".[ml]"` '
    '(or `python -m pip install -e ".[ml]"` for an editable install).'
)

CATEGORY_IDS = (
    "cv", "vc", "cvc", "cvcc", "consonant_digraph", "consonant_blend",
    "magic_e", "vowel_team", "consonant_le", "multisyllabic",
)
