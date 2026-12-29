"""Rule and ML baselines plus reproducible phonics dataset evaluation."""

from .rule_based import analyze_record, predict_records
from .predictor import predict_many, predict_word
from .schema_files import get_schema_path
from .contracts import CATEGORY_IDS, PREDICTION_SCHEMA_VERSION
from .search import build_search_index, lookup_word, search_words, suggest_prefix, verify_search_index

__version__ = "0.2.0"

__all__ = [
    "analyze_record", "predict_records", "predict_word", "predict_many",
    "get_schema_path", "CATEGORY_IDS", "PREDICTION_SCHEMA_VERSION", "__version__",
    "build_search_index", "lookup_word", "search_words", "suggest_prefix", "verify_search_index",
]
