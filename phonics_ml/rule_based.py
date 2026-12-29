"""Transparent rule-based phonics baseline for the project's ten categories.

This detector is intentionally a baseline, not a pronunciation authority.
Orthographic candidates are emitted with candidate status. Syllable-dependent
labels are emitted only when supplied pronunciation metadata includes a
syllable count; spelling alone is not used to infer syllable counts.
"""

from __future__ import annotations

from typing import Any, Iterable

from .contracts import CATEGORY_IDS, PREDICTION_SCHEMA_VERSION
from .normalization import normalize_word, normalize_word_id
from .pronunciation import validate_pronunciations


VOWELS = frozenset("aeiou")
SYLLABLE_VOWELS = frozenset("aeiouy")
DIGRAPHS = ("sh", "ch", "th", "ph", "wh", "ng", "ck")
VOWEL_TEAMS = (
    "ai", "ay", "ee", "ea", "ie", "oa", "oo", "ou", "ow", "oi",
    "oy", "au", "aw", "ew", "ue", "ui", "or", "igh",
)
INITIAL_BLEND_PATTERNS = frozenset({
    "bl", "br", "cl", "cr", "dr", "fl", "fr", "gl", "gr", "pl", "pr",
    "sc", "sk", "sl", "sm", "sn", "sp", "st", "sw", "tr", "tw",
    "scr", "spl", "spr", "str",
})
FINAL_BLEND_PATTERNS = frozenset({
    # Common final clusters, including the guide's examples.
    "ct", "ft", "ld", "lf", "lk", "lp", "lt", "mp", "nd", "nk",
    "nt", "pt", "sk", "sp", "st", "xt",
})
MAGIC_E_EXCEPTIONS = frozenset({"have", "give", "love", "come", "some", "done", "gone", "one", "none"})


def _normalise_word(value: Any) -> str:
    return normalize_word(value)


def _annotation(
    word: str,
    category: str,
    pattern: str,
    spans: Iterable[tuple[int, int]],
    rationale: str,
    *,
    pronunciation_variant_id: str | None = None,
    ambiguity_notes: list[str] | None = None,
) -> dict[str, Any]:
    segments = [
        {"start": start, "end": end, "text": word[start:end]}
        for start, end in spans
    ]
    return {
        "category": category,
        "matched_pattern": pattern,
        "segments": segments,
        "rationale": rationale,
        "pronunciation_variant_id": pronunciation_variant_id,
        "source_refs": [],
        "annotation_method": "rule_generated",
        "verification_status": "candidate",
        "ambiguity_notes": ambiguity_notes or [],
    }


def _all_occurrences(word: str, pattern: str) -> list[tuple[int, int]]:
    found: list[tuple[int, int]] = []
    start = 0
    while True:
        index = word.find(pattern, start)
        if index < 0:
            return found
        found.append((index, index + len(pattern)))
        start = index + 1


def _structural_category(word: str) -> str | None:
    shape = "".join("V" if letter in VOWELS else "C" for letter in word)
    if len(word) == 2 and shape == "CV":
        return "cv"
    if len(word) == 2 and shape == "VC":
        return "vc"
    if len(word) == 3 and shape == "CVC":
        return "cvc"
    if len(word) == 4 and shape == "CVCC":
        return "cvcc"
    return None


def _digraph_spans(word: str) -> list[tuple[str, int, int]]:
    matches = [
        (pattern, start, end)
        for pattern in DIGRAPHS
        for start, end in _all_occurrences(word, pattern)
    ]
    return sorted(matches, key=lambda item: (item[1], item[2], item[0]))


def _blend_spans(word: str) -> list[tuple[int, int]]:
    """Return longest non-overlapping matches that do not absorb a digraph."""
    matches = []
    for pattern in INITIAL_BLEND_PATTERNS:
        if word.startswith(pattern):
            matches.append((0, len(pattern), pattern))
    for pattern in FINAL_BLEND_PATTERNS:
        if word.endswith(pattern):
            matches.append((len(word) - len(pattern), len(word), pattern))
    digraph_spans = [(start, end) for _, start, end in _digraph_spans(word)]
    matches = [
        match for match in matches
        if not any(match[0] < digraph_end and digraph_start < match[1]
                   for digraph_start, digraph_end in digraph_spans)
    ]
    matches.sort()
    selected: list[tuple[int, int]] = []
    index = 0
    while index < len(matches):
        start = matches[index][0]
        same_start: list[tuple[int, int, str]] = []
        while index < len(matches) and matches[index][0] == start:
            same_start.append(matches[index])
            index += 1
        end = max(same_start, key=lambda item: len(item[2]))[1]
        if not selected or start >= selected[-1][1]:
            selected.append((start, end))
    return selected


def _magic_e_candidate(word: str) -> tuple[int, int] | None:
    if not word.endswith("e") or word in MAGIC_E_EXCEPTIONS:
        return None
    final_e = len(word) - 1
    vowel_index = next(
        (index for index in range(final_e - 1, -1, -1) if word[index] in SYLLABLE_VOWELS),
        None,
    )
    if vowel_index is None or final_e - vowel_index != 2:
        return None
    if word[vowel_index + 1] == "r":
        return None
    if any(
        len(pattern) > 1
        and vowel_index - len(pattern) + 1 >= 0
        and word[vowel_index - len(pattern) + 1:vowel_index + 1] == pattern
        for pattern in VOWEL_TEAMS
    ):
        return None
    return vowel_index, final_e


def _pronunciation_variants(record: dict[str, Any]) -> list[dict[str, Any]]:
    values = record.get("pronunciations")
    if isinstance(values, list):
        return [item for item in values if isinstance(item, dict)]
    single = record.get("pronunciation")
    return [single] if isinstance(single, dict) else []


def _variant_syllable_count(variant: dict[str, Any]) -> int | None:
    value = variant.get("syllable_count")
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def analyze_record(record: dict[str, Any]) -> dict[str, Any]:
    """Generate transparent candidate predictions for one word record.

    Optional `pronunciations` entries are source-validated. Consonant-le and
    Multisyllabic candidates are emitted only for variants with a supplied
    syllable count; spelling alone does not establish those labels.
    """
    if not isinstance(record, dict) or "word" not in record:
        raise ValueError("Each input record must be an object with a word field.")
    input_word = record["word"]
    word = _normalise_word(input_word)
    record_id = normalize_word_id(record, word)
    if "pronunciations" in record and "pronunciation" in record:
        raise ValueError(f"{record_id}: provide either pronunciations or pronunciation, not both.")
    if "pronunciations" in record and record["pronunciations"] is None:
        raise ValueError(f"{record_id}: pronunciations must be a list when supplied.")
    if "pronunciation" in record and record["pronunciation"] is None:
        raise ValueError(f"{record_id}: pronunciation must be an object when supplied.")
    supplied_pronunciations = record.get("pronunciations")
    if "pronunciation" in record:
        supplied_pronunciations = [record["pronunciation"]]
    validate_pronunciations(supplied_pronunciations, record_id=record_id)
    result: dict[str, Any] = {
        "prediction_schema_version": PREDICTION_SCHEMA_VERSION,
        "word_id": record_id,
        "input_word": input_word,
        "word": word,
        "annotations": [],
        "pronunciations": _pronunciation_variants(record),
        "prediction_source": "rule_based",
        "prediction_status": "candidate",
        "span_metrics_supported": True,
        "warnings": [],
    }
    annotations: list[dict[str, Any]] = result["annotations"]

    structural = _structural_category(word)
    if structural:
        annotations.append(_annotation(
            word, structural, structural.upper(), [(0, len(word))],
            "Whole-word written-letter shape under the project convention; this is not a phoneme count.",
        ))

    for pattern, start, end in _digraph_spans(word):
        notes = []
        if pattern in {"ng", "wh"}:
            notes.append("Function or pronunciation may vary by dialect and word; review this candidate.")
        annotations.append(_annotation(
            word, "consonant_digraph", pattern, [(start, end)],
            "The spelling matches the project consonant-digraph inventory.",
            ambiguity_notes=notes,
        ))

    for start, end in _blend_spans(word):
        annotations.append(_annotation(
            word, "consonant_blend", word[start:end], [(start, end)],
            "The word-initial or word-final spelling matches the conservative starter inventory of consonant blends.",
            ambiguity_notes=["This inventory is not exhaustive; the word's pronunciation was not independently verified."],
        ))

    magic_e = _magic_e_candidate(word)
    if magic_e:
        vowel_index, final_e = magic_e
        annotations.append(_annotation(
            word, "magic_e", f"{word[vowel_index]}_e", [(vowel_index, vowel_index + 1), (final_e, final_e + 1)],
            "Orthographic final-e candidate. Confirm that the final e is silent and the preceding vowel has the expected long-vowel value in the selected pronunciation.",
            ambiguity_notes=["Pronunciation-dependent candidate; exception handling is intentionally incomplete."],
        ))

    for pattern in VOWEL_TEAMS:
        for start, end in _all_occurrences(word, pattern):
            kind = "trigraph" if len(pattern) == 3 else ("vowel_r" if pattern == "or" else "pair")
            annotations.append(_annotation(
                word, "vowel_team", pattern, [(start, end)],
                f"The spelling contains the project-listed vowel pattern ({kind}).",
            ))

    variants = _pronunciation_variants(record)
    missing_count_variants: list[str] = []
    for variant in variants:
        variant_id = str(variant["id"])
        syllable_count = _variant_syllable_count(variant)
        if syllable_count is None:
            missing_count_variants.append(variant_id)
            continue
        if word.endswith("le") and len(word) >= 3 and word[-3] not in VOWELS and syllable_count >= 2:
            annotations.append(_annotation(
                word, "consonant_le", word[-3:], [(len(word) - 3, len(word))],
                "Supplied pronunciation reports at least two syllables; verify that final consonant-le functions as the final syllable.",
                pronunciation_variant_id=variant_id,
                ambiguity_notes=["The final consonant-le syllable role still needs review."],
            ))
        if syllable_count >= 2:
            annotations.append(_annotation(
                word, "multisyllabic", f"{syllable_count}_syllables", [(0, len(word))],
                "Word has at least two syllables in the supplied pronunciation record.",
                pronunciation_variant_id=variant_id,
            ))

    if not variants:
        result["warnings"].append(
            "No pronunciation records supplied: Magic E is a spelling candidate needing pronunciation confirmation; Consonant-le and Multisyllabic are omitted without a supported syllable count."
        )
    elif missing_count_variants:
        result["warnings"].append(
            "Consonant-le and Multisyllabic were omitted for pronunciation variants without a supported syllable_count: "
            + ", ".join(missing_count_variants)
            + "."
        )
    result["annotations"] = sorted(
        annotations,
        key=lambda item: (
            CATEGORY_IDS.index(item["category"]),
            tuple((segment["start"], segment["end"]) for segment in item["segments"]),
            str(item.get("pronunciation_variant_id") or ""),
        ),
    )
    result["categories"] = list(dict.fromkeys(annotation["category"] for annotation in result["annotations"]))
    return result


def predict_records(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Generate ordered rule candidates, rejecting ambiguous duplicate IDs."""
    predictions = [analyze_record(record) for record in records]
    seen_ids: set[str] = set()
    for prediction in predictions:
        word_id = prediction["word_id"]
        if word_id in seen_ids:
            raise ValueError(f"Duplicate input word ID: {word_id!r}.")
        seen_ids.add(word_id)
    return predictions
