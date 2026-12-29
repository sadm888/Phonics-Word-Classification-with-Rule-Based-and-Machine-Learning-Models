"""Structural validation and coverage reporting for phonics JSONL datasets."""

from __future__ import annotations

import hashlib
import unicodedata
from datetime import date
from collections import Counter
from pathlib import Path
from typing import Any

from .rule_based import CATEGORY_IDS, DIGRAPHS, VOWEL_TEAMS
from .registry import load_source_registry
from .splitting import _load_jsonl, _record_id


VERIFICATION_STATES = {"candidate", "reviewed", "human_reviewed", "adjudicated", "gold", "needs_review", "rejected"}
WORD_REVIEW_STATES = {"unreviewed", "candidate", "reviewed", "human_reviewed", "adjudicated", "gold", "needs_review"}
COMPLETE_REVIEW_STATES = {"reviewed", "human_reviewed", "adjudicated", "gold"}
ANNOTATION_METHODS = {"imported", "rule_generated", "manual"}
STRUCTURAL = {"cv": "CV", "vc": "VC", "cvc": "CVC", "cvcc": "CVCC"}
VOWELS = frozenset("aeiou")


def _add_issue(
    issues: list[dict[str, Any]],
    severity: str,
    code: str,
    record_id: str | None,
    message: str,
) -> None:
    issues.append({"severity": severity, "code": code, "record_id": record_id, "message": message})


def _source_registry(path: str | Path | None) -> dict[str, dict[str, str]]:
    if path is None:
        return {}
    return load_source_registry(path)


def _source_id(reference: Any) -> str | None:
    if isinstance(reference, str):
        return reference
    if isinstance(reference, dict):
        value = reference.get("source_id") or reference.get("id")
        return str(value) if value else None
    return None


def _word_reviewed(record: dict[str, Any]) -> bool:
    states = {"reviewed", "human_reviewed", "adjudicated", "gold"}
    for field in ("review_status", "word_review_status", "verification_status"):
        status = str(record.get(field, "")).casefold()
        if status:
            return status in states
    annotations = record.get("annotations")
    return isinstance(annotations, list) and all(
        str(annotation.get("verification_status", "")).casefold() in states
        for annotation in annotations if isinstance(annotation, dict)
    ) and bool(annotations)


def _validate_record(
    record: dict[str, Any],
    record_id: str,
    issues: list[dict[str, Any]],
    registry: dict[str, dict[str, str]],
    *,
    validate_sources: bool,
) -> None:
    word = record.get("word")
    if not isinstance(word, str) or not word:
        _add_issue(issues, "error", "missing_word", record_id, "word must be a non-empty string.")
        return
    normalized = unicodedata.normalize("NFKC", word).casefold()
    if normalized != word:
        _add_issue(issues, "error", "word_not_normalized", record_id, "word must already be lowercase NFKC text.")
    plain_word = word.replace("'", "").replace("-", "")
    if not plain_word or not all(character.isalpha() for character in plain_word):
        _add_issue(issues, "error", "word_not_alphabetic", record_id, "word must contain letters; internal apostrophes/hyphens are allowed.")

    annotations = record.get("annotations")
    annotations_were_null = annotations is None
    declared_word_states: dict[str, str] = {}
    for field in ("review_status", "word_review_status", "verification_status"):
        raw_status = record.get(field)
        if raw_status is not None and str(raw_status).strip().casefold() not in WORD_REVIEW_STATES:
            _add_issue(issues, "error", "invalid_word_review_status", record_id, f"{field} must be one of {sorted(WORD_REVIEW_STATES)}.")
        if raw_status is not None and str(raw_status).strip():
            declared_word_states[field] = str(raw_status).strip().casefold()
    if len(set(declared_word_states.values())) > 1:
        _add_issue(issues, "error", "conflicting_word_review_status_fields", record_id, f"Word-level status fields disagree: {declared_word_states}.")
    review_notes = record.get("review_notes", [])
    if not isinstance(review_notes, list) or any(not isinstance(note, str) for note in review_notes):
        _add_issue(issues, "error", "invalid_review_notes", record_id, "review_notes must be a list of strings when provided.")
    word_status = str(record.get("review_status") or record.get("word_review_status") or record.get("verification_status") or "").casefold()
    single_review = record.get("single_reviewer_review")
    if single_review is not None:
        if not isinstance(single_review, dict):
            _add_issue(issues, "error", "invalid_single_reviewer_provenance", record_id, "single_reviewer_review must be an object when present.")
        else:
            if not str(single_review.get("reviewer_id", "")).strip():
                _add_issue(issues, "error", "missing_single_reviewer_id", record_id, "single_reviewer_review needs reviewer_id.")
            if not str(single_review.get("limitation_note", "")).strip():
                _add_issue(issues, "error", "missing_single_reviewer_limitation", record_id, "single_reviewer_review needs a written limitation_note.")
            if not str(single_review.get("annotation_guide_version", "")).strip():
                _add_issue(issues, "error", "missing_single_reviewer_guide_version", record_id, "single_reviewer_review needs annotation_guide_version.")
            try:
                review_date = single_review.get("date")
                if not isinstance(review_date, str) or len(review_date) != 10:
                    raise ValueError
                date.fromisoformat(review_date)
            except ValueError:
                _add_issue(issues, "error", "invalid_single_reviewer_date", record_id, "single_reviewer_review.date must use ISO format YYYY-MM-DD.")
    adjudication = record.get("adjudication")
    if word_status == "adjudicated" and not isinstance(adjudication, dict):
        _add_issue(issues, "error", "missing_adjudication_provenance", record_id, "Word-level adjudicated status needs an adjudication object.")
    if adjudication is not None:
        if not isinstance(adjudication, dict):
            _add_issue(issues, "error", "invalid_adjudication_provenance", record_id, "adjudication must be an object when provided.")
        else:
            if not str(adjudication.get("adjudicator", "")).strip():
                _add_issue(issues, "error", "missing_adjudicator", record_id, "adjudication needs an adjudicator name or stable project ID.")
            adjudication_date = adjudication.get("date")
            try:
                if not isinstance(adjudication_date, str) or len(adjudication_date) != 10:
                    raise ValueError
                date.fromisoformat(adjudication_date)
            except ValueError:
                _add_issue(issues, "error", "invalid_adjudication_date", record_id, "adjudication.date must use ISO format YYYY-MM-DD.")
            expected_adjudication_status = "resolved" if word_status == "adjudicated" else "needs_review" if word_status == "needs_review" else None
            if adjudication.get("status") not in {"resolved", "needs_review"}:
                _add_issue(issues, "error", "invalid_adjudication_status", record_id, "adjudication.status must be resolved or needs_review.")
            elif expected_adjudication_status and adjudication.get("status") != expected_adjudication_status:
                _add_issue(issues, "error", "adjudication_status_mismatch", record_id, "adjudication.status must match the word-level review_status.")
    has_annotation_note = isinstance(annotations, list) and any(
        isinstance(annotation, dict)
        and isinstance(annotation.get("ambiguity_notes"), list)
        and bool(annotation["ambiguity_notes"])
        for annotation in annotations
    )
    if word_status == "needs_review" and not review_notes and not has_annotation_note:
        _add_issue(issues, "warning", "missing_review_note", record_id, "A needs_review word should explain the unresolved decision in review_notes or annotation ambiguity_notes.")
    if annotations is None:
        _add_issue(issues, "warning", "unreviewed_word", record_id, "annotations is null; this word is not annotated yet.")
        annotations = []
    if not isinstance(annotations, list):
        _add_issue(issues, "error", "annotations_not_list", record_id, "annotations must be a list or null.")
        return

    pron_values = record.get("pronunciations") or []
    if not isinstance(pron_values, list):
        _add_issue(issues, "error", "pronunciations_not_list", record_id, "pronunciations must be a list when provided.")
        pron_values = []
    pron_by_id = {
        str(item.get("id")): item for item in pron_values
        if isinstance(item, dict) and item.get("id") is not None
    } if isinstance(pron_values, list) else {}
    pronunciation_ids = [str(item.get("id")) for item in pron_values if isinstance(item, dict) and item.get("id") is not None]
    if len(pronunciation_ids) != len(set(pronunciation_ids)):
        _add_issue(issues, "error", "duplicate_pronunciation_id", record_id, "Pronunciation IDs must be unique within a word.")
    word_refs = record.get("word_source_refs", [])
    if not isinstance(word_refs, list):
        _add_issue(issues, "error", "word_source_refs_not_list", record_id, "word_source_refs must be a list when provided.")
        word_refs = []
    word_source_ids = {source_id for source_id in (_source_id(reference) for reference in word_refs) if source_id}
    if validate_sources:
        for reference in word_refs:
            source_id = _source_id(reference)
            if not source_id or source_id not in registry:
                _add_issue(issues, "error", "unknown_word_source", record_id, f"Word source is missing from registry: {source_id!r}.")
    for reference in word_refs:
        if not isinstance(reference, dict) or not any(key in reference for key in ("artifact_id", "artifact_sha256", "artifact_bytes")):
            continue
        source_id = _source_id(reference)
        if not all(str(reference.get(key, "")).strip() for key in ("artifact_id", "source_url", "artifact_version_or_revision")):
            _add_issue(issues, "error", "incomplete_word_artifact_ref", record_id, f"Word source {source_id!r} has incomplete artifact identity/URL/revision.")
        elif validate_sources and source_id in registry:
            registered_urls = {url.strip() for url in registry[source_id].get("source_url", "").split(";") if url.strip()}
            if reference.get("source_url") not in registered_urls:
                _add_issue(issues, "error", "unregistered_word_artifact_url", record_id, f"Word source {source_id!r} artifact URL is not registered.")
        artifact_hash = str(reference.get("artifact_sha256", "")).casefold()
        if len(artifact_hash) != 64 or any(character not in "0123456789abcdef" for character in artifact_hash):
            _add_issue(issues, "error", "invalid_word_artifact_hash", record_id, f"Word source {source_id!r} has an invalid artifact SHA-256.")
        try:
            artifact_bytes = int(reference.get("artifact_bytes"))
        except (TypeError, ValueError):
            _add_issue(issues, "error", "invalid_word_artifact_size", record_id, f"Word source {source_id!r} needs an integer artifact byte count.")
        else:
            if artifact_bytes < 0:
                _add_issue(issues, "error", "invalid_word_artifact_size", record_id, f"Word source {source_id!r} artifact byte count must be nonnegative.")
    candidate_input_refs = record.get("candidate_input_refs", [])
    if not isinstance(candidate_input_refs, list):
        _add_issue(issues, "error", "candidate_input_refs_not_list", record_id, "candidate_input_refs must be a list when provided.")
    else:
        for input_ref in candidate_input_refs:
            if not isinstance(input_ref, dict):
                _add_issue(issues, "error", "candidate_input_ref_not_object", record_id, "Each candidate input reference must be an object.")
                continue
            for hash_field in ("file_sha256", "record_json_sha256"):
                digest = str(input_ref.get(hash_field, "")).casefold()
                if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
                    _add_issue(issues, "error", "invalid_candidate_input_hash", record_id, f"candidate_input_refs.{hash_field} must be a SHA-256 hex digest.")
            if not str(input_ref.get("file", "")).strip() or not str(input_ref.get("input_word_id", "")).strip():
                _add_issue(issues, "error", "incomplete_candidate_input_ref", record_id, "Candidate input reference needs file and input_word_id.")
            input_source_ids = input_ref.get("source_ids")
            if not isinstance(input_source_ids, list) or not input_source_ids:
                _add_issue(issues, "error", "candidate_input_sources_missing", record_id, "Candidate input reference needs a non-empty source_ids list.")
            elif any(not isinstance(source_id, str) or source_id not in word_source_ids for source_id in input_source_ids):
                _add_issue(issues, "error", "candidate_input_source_mismatch", record_id, "Candidate input source_ids must appear in word_source_refs.")

    placements = record.get("grade_placements")
    if placements is not None and not isinstance(placements, list):
        _add_issue(issues, "error", "grade_placements_not_list", record_id, "grade_placements must be a list when provided.")
    elif isinstance(placements, list):
        for placement in placements:
            if not isinstance(placement, dict):
                _add_issue(issues, "error", "grade_placement_not_object", record_id, "Each grade placement must be an object.")
                continue
            source_id = placement.get("source_id")
            if source_id and str(source_id) not in word_source_ids:
                _add_issue(issues, "error", "uncited_grade_source", record_id, f"Grade placement source {source_id!r} must also appear in word_source_refs.")
            if validate_sources and (not source_id or str(source_id) not in registry):
                _add_issue(issues, "error", "unknown_grade_source", record_id, f"Grade placement source is missing from registry: {source_id!r}.")
    original_forms = record.get("original_forms")
    if original_forms is not None:
        if not isinstance(original_forms, list) or any(not isinstance(form, str) or not form.strip() for form in original_forms):
            _add_issue(issues, "error", "invalid_original_forms", record_id, "original_forms must be a list of non-empty strings when provided.")
        elif any(unicodedata.normalize("NFKC", form).casefold().strip() != normalized for form in original_forms):
            _add_issue(issues, "error", "original_form_normalization_mismatch", record_id, "Every original_form must normalize to the record word.")
    learner_levels = record.get("learner_levels")
    if learner_levels is not None:
        if not isinstance(learner_levels, list):
            _add_issue(issues, "error", "learner_levels_not_list", record_id, "learner_levels must be a list when provided.")
        else:
            for level in learner_levels:
                if not isinstance(level, dict):
                    _add_issue(issues, "error", "learner_level_not_object", record_id, "Each learner level must be an object.")
                    continue
                if not all(str(level.get(key, "")).strip() for key in ("source_id", "system", "level")):
                    _add_issue(issues, "error", "incomplete_learner_level", record_id, "Each learner level needs source_id, system, and level.")
                source_id = level.get("source_id")
                if source_id and str(source_id) not in word_source_ids:
                    _add_issue(issues, "error", "uncited_learner_level_source", record_id, f"Learner-level source {source_id!r} must also appear in word_source_refs.")
                if validate_sources and (not source_id or str(source_id) not in registry):
                    _add_issue(issues, "error", "unknown_learner_level_source", record_id, f"Learner level source is missing from registry: {source_id!r}.")
    frequency_observations = record.get("frequency_observations")
    if frequency_observations is not None:
        if not isinstance(frequency_observations, list):
            _add_issue(issues, "error", "frequency_observations_not_list", record_id, "frequency_observations must be a list when provided.")
        else:
            for observation in frequency_observations:
                if not isinstance(observation, dict):
                    _add_issue(issues, "error", "frequency_observation_not_object", record_id, "Each frequency observation must be an object.")
                    continue
                if not all(str(observation.get(key, "")).strip() for key in ("source_id", "measure", "value")):
                    _add_issue(issues, "error", "incomplete_frequency_observation", record_id, "Each frequency observation needs source_id, measure, and value.")
                source_id = observation.get("source_id")
                if source_id and str(source_id) not in word_source_ids:
                    _add_issue(issues, "error", "uncited_frequency_source", record_id, f"Frequency source {source_id!r} must also appear in word_source_refs.")
                if validate_sources and (not source_id or str(source_id) not in registry):
                    _add_issue(issues, "error", "unknown_frequency_source", record_id, f"Frequency source is missing from registry: {source_id!r}.")
    for variant in pron_values:
        if not isinstance(variant, dict):
            _add_issue(issues, "error", "pronunciation_not_object", record_id, "Each pronunciation must be an object.")
            continue
        if not str(variant.get("id", "")).strip():
            _add_issue(issues, "error", "pronunciation_id_missing", record_id, "Each pronunciation needs a stable non-empty id.")
        if not str(variant.get("dialect") or variant.get("variety") or "").strip():
            _add_issue(issues, "error", "pronunciation_dialect_missing", record_id, "Each pronunciation needs a dialect or variety label.")
        if not str(variant.get("transcription_system", "")).strip():
            _add_issue(issues, "error", "pronunciation_system_missing", record_id, "Each pronunciation needs a transcription_system label.")
        transcription = str(variant.get("transcription", "")).strip()
        transcription_system = str(variant.get("transcription_system", "")).strip()
        if not transcription:
            _add_issue(issues, "error", "pronunciation_transcription_missing", record_id, "Each pronunciation needs a transcription.")
        elif transcription_system.casefold() == "ipa" and (
            "?" in transcription or not (transcription.startswith("/") and transcription.endswith("/"))
        ):
            _add_issue(
                issues,
                "error",
                "invalid_ipa_transcription",
                record_id,
                "IPA transcriptions must be slash-delimited and must not contain replacement question marks.",
            )
        source_id = variant.get("source_id")
        if not source_id or not str(variant.get("source_version", "")).strip():
            _add_issue(issues, "error", "pronunciation_source_incomplete", record_id, "Each pronunciation needs source_id and source_version provenance.")
        if validate_sources and (not source_id or str(source_id) not in registry):
            _add_issue(issues, "error", "unknown_pronunciation_source", record_id, f"Pronunciation source is missing from registry: {source_id!r}.")
        syllable_count = variant.get("syllable_count")
        if syllable_count is not None:
            if not isinstance(syllable_count, int) or isinstance(syllable_count, bool) or syllable_count < 1:
                _add_issue(issues, "error", "invalid_syllable_count", record_id, "Pronunciation syllable_count must be a positive integer.")
            if not str(variant.get("syllable_count_method", "")).strip():
                _add_issue(issues, "error", "syllable_count_method_missing", record_id, "A pronunciation syllable_count needs a syllable_count_method.")
        syllable_breakdown = variant.get("syllable_breakdown")
        if syllable_breakdown is not None and (
            not isinstance(syllable_breakdown, list)
            or any(not isinstance(item, str) or not item.strip() for item in syllable_breakdown)
        ):
            _add_issue(issues, "error", "invalid_syllable_breakdown", record_id, "syllable_breakdown must be a list of non-empty strings when provided.")
    seen: set[tuple[Any, ...]] = set()
    for index, annotation in enumerate(annotations):
        label = f"annotation[{index}]"
        if not isinstance(annotation, dict):
            _add_issue(issues, "error", "annotation_not_object", record_id, f"{label} must be an object.")
            continue
        category = annotation.get("category")
        if category not in CATEGORY_IDS:
            _add_issue(issues, "error", "unknown_category", record_id, f"{label} has unknown category {category!r}.")
            continue
        pattern = annotation.get("matched_pattern")
        if not isinstance(pattern, str) or not pattern.strip():
            _add_issue(issues, "error", "missing_matched_pattern", record_id, f"{label} needs a non-empty matched_pattern.")
        ambiguity_notes = annotation.get("ambiguity_notes", [])
        if not isinstance(ambiguity_notes, list) or any(not isinstance(note, str) for note in ambiguity_notes):
            _add_issue(issues, "error", "invalid_ambiguity_notes", record_id, f"{label} ambiguity_notes must be a list of strings.")
        if not str(annotation.get("rationale", "")).strip():
            _add_issue(issues, "error", "missing_rationale", record_id, f"{label} needs a rationale.")
        if "source_refs" not in annotation:
            _add_issue(issues, "error", "missing_source_refs", record_id, f"{label} must include source_refs (use an empty list when none are known).")
        method = annotation.get("annotation_method")
        if method not in ANNOTATION_METHODS:
            _add_issue(issues, "error", "invalid_annotation_method", record_id, f"{label} annotation_method must be one of {sorted(ANNOTATION_METHODS)}.")
        state = annotation.get("verification_status")
        if state not in VERIFICATION_STATES:
            _add_issue(issues, "error", "invalid_verification_status", record_id, f"{label} verification_status must be one of {sorted(VERIFICATION_STATES)}.")

        segments = annotation.get("segments")
        if not isinstance(segments, list) or not segments:
            _add_issue(issues, "error", "missing_segments", record_id, f"{label} needs a non-empty segments list.")
            continue
        valid_segments: list[tuple[int, int]] = []
        for segment_index, segment in enumerate(segments):
            if not isinstance(segment, dict):
                _add_issue(issues, "error", "segment_not_object", record_id, f"{label} segment {segment_index} must be an object.")
                continue
            start, end = segment.get("start"), segment.get("end")
            if (
                not isinstance(start, int) or isinstance(start, bool)
                or not isinstance(end, int) or isinstance(end, bool)
                or start < 0 or end <= start or end > len(word)
            ):
                _add_issue(issues, "error", "invalid_segment_bounds", record_id, f"{label} segment {segment_index} has invalid bounds.")
                continue
            if segment.get("text") != word[start:end]:
                _add_issue(issues, "error", "segment_text_mismatch", record_id, f"{label} segment {segment_index} text does not match word[start:end].")
            valid_segments.append((start, end))

        if category in STRUCTURAL:
            letters = word.isascii() and word.isalpha()
            shape = "".join("V" if char in VOWELS else "C" for char in word) if letters else ""
            expected = STRUCTURAL[category]
            if pattern != expected or shape != expected or len(word) != len(expected):
                _add_issue(issues, "error", "structural_pattern_mismatch", record_id, f"{label} does not match whole-word {expected} written-letter shape.")
            if valid_segments != [(0, len(word))]:
                _add_issue(issues, "error", "structural_span_mismatch", record_id, f"{label} must span the whole word.")
        elif category == "consonant_digraph":
            if pattern not in DIGRAPHS or len(valid_segments) != 1 or word[valid_segments[0][0]:valid_segments[0][1]] != pattern:
                _add_issue(issues, "error", "digraph_pattern_mismatch", record_id, f"{label} must be one listed digraph span.")
        elif category == "vowel_team":
            if pattern not in VOWEL_TEAMS or len(valid_segments) != 1 or word[valid_segments[0][0]:valid_segments[0][1]] != pattern:
                _add_issue(issues, "error", "vowel_team_pattern_mismatch", record_id, f"{label} must be one project-listed vowel-team span.")
        elif category == "magic_e":
            if (
                len(valid_segments) != 2 or not word.endswith("e")
                or (len(valid_segments) == 2 and valid_segments[1] != (len(word) - 1, len(word)))
                or (len(valid_segments) == 2 and valid_segments[0][1] - valid_segments[0][0] != 1)
                or (len(valid_segments) == 2 and word[valid_segments[0][0]] not in "aeiouy")
                or (len(valid_segments) == 2 and valid_segments[0][1] >= valid_segments[1][0])
                or (len(valid_segments) == 2 and not any(letter not in VOWELS for letter in word[valid_segments[0][1]:valid_segments[1][0]]))
                or pattern != (word[valid_segments[0][0]] + "_e" if valid_segments else None)
            ):
                _add_issue(issues, "error", "magic_e_shape_invalid", record_id, f"{label} must have a vowel segment, at least one intervening consonant letter, and a final-e segment.")
        elif category == "consonant_blend":
            if (
                len(valid_segments) != 1
                or valid_segments[0][1] - valid_segments[0][0] < 2
                or not isinstance(pattern, str)
                or not pattern.isascii()
                or not pattern.isalpha()
                or any(letter in VOWELS for letter in pattern)
                or any(digraph in pattern for digraph in DIGRAPHS)
                or word[valid_segments[0][0]:valid_segments[0][1]] != pattern
            ):
                _add_issue(issues, "error", "blend_span_invalid", record_id, f"{label} must use one contiguous consonant-only span of at least two letters without an embedded listed digraph.")
        elif category == "consonant_le":
            if (
                len(valid_segments) != 1
                or valid_segments[0] != (len(word) - 3, len(word))
                or len(word) < 3
                or word[-3] in VOWELS
                or not word.endswith("le")
                or pattern != word[-3:]
            ):
                _add_issue(issues, "error", "consonant_le_span_invalid", record_id, f"{label} must span the final three letters ending in le.")
        elif category == "multisyllabic":
            if valid_segments != [(0, len(word))]:
                _add_issue(issues, "error", "multisyllabic_span_invalid", record_id, f"{label} must use the whole-word span.")

        variant_id = annotation.get("pronunciation_variant_id")
        if variant_id is not None and str(variant_id) not in pron_by_id:
            _add_issue(issues, "error", "unknown_pronunciation_variant", record_id, f"{label} references missing pronunciation id {variant_id!r}.")
        if state in {"reviewed", "human_reviewed", "adjudicated", "gold"} and category in {"consonant_le", "multisyllabic"}:
            variant = pron_by_id.get(str(variant_id)) if variant_id is not None else None
            syllable_count = variant.get("syllable_count") if variant else None
            if not isinstance(syllable_count, int) or isinstance(syllable_count, bool) or syllable_count < 2:
                _add_issue(issues, "error", "missing_syllable_evidence", record_id, f"Reviewed {category} needs a linked pronunciation with an integer syllable_count >= 2.")

        source_refs = annotation.get("source_refs", [])
        if not isinstance(source_refs, list):
            _add_issue(issues, "error", "source_refs_not_list", record_id, f"{label} source_refs must be a list.")
        else:
            for reference in source_refs:
                source_id = _source_id(reference)
                if validate_sources and (not source_id or source_id not in registry):
                    _add_issue(issues, "error", "unknown_source_reference", record_id, f"{label} references source not found in registry: {source_id!r}.")

        signature = (category, tuple(valid_segments), str(variant_id or ""))
        if signature in seen:
            _add_issue(issues, "error", "duplicate_annotation", record_id, f"{label} duplicates category/span/variant.")
        seen.add(signature)

    # Prediction records use [] for “no predicted categories”; only reviewed-data
    # records need the empty-list/unreviewed warning below.
    if not annotations and not record.get("prediction_source"):
        word_status = str(record.get("review_status") or record.get("word_review_status") or record.get("verification_status") or "").casefold()
        if word_status == "needs_review":
            _add_issue(issues, "warning", "word_needs_review", record_id, "This word has unresolved review notes; do not treat its empty annotation list as a gold negative.")
        elif not annotations_were_null and not _word_reviewed(record):
            _add_issue(issues, "warning", "empty_annotations_unreviewed", record_id, "Empty annotations means reviewed/no labels; add a record-level reviewed status or keep annotations null.")

    annotation_states = [
        str(annotation.get("verification_status", "")).casefold()
        for annotation in annotations if isinstance(annotation, dict)
    ]
    if word_status in COMPLETE_REVIEW_STATES and any(state not in COMPLETE_REVIEW_STATES for state in annotation_states):
        _add_issue(issues, "error", "word_annotation_review_status_conflict", record_id, "A completed word review cannot contain candidate, unresolved, rejected, or missing annotation statuses.")
    if word_status in {"unreviewed", "candidate"} and any(state in COMPLETE_REVIEW_STATES for state in annotation_states):
        _add_issue(issues, "error", "word_annotation_review_status_conflict", record_id, "Word-level unreviewed/candidate status conflicts with completed annotation statuses.")
    if not word_status and any(state in COMPLETE_REVIEW_STATES for state in annotation_states):
        _add_issue(issues, "warning", "missing_word_review_status", record_id, "Reviewed annotations should have an explicit word-level review_status to confirm the full word was checked.")


def validate_dataset(
    dataset_path: str | Path,
    *,
    source_registry_path: str | Path | None = None,
) -> dict[str, Any]:
    """Validate data shape and emit coverage/provenance counts (not accuracy)."""
    records = _load_jsonl(dataset_path)
    registry = _source_registry(source_registry_path)
    issues: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    category_words: Counter[str] = Counter({category: 0 for category in CATEGORY_IDS})
    category_annotations: Counter[str] = Counter({category: 0 for category in CATEGORY_IDS})
    review_states: Counter[str] = Counter()
    grade_sources: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    word_source_counts: Counter[str] = Counter()
    source_artifact_counts: Counter[str] = Counter()
    annotation_source_counts: Counter[str] = Counter()
    learner_level_counts: Counter[str] = Counter()
    frequency_measure_counts: Counter[str] = Counter()
    pronunciation_source_counts: Counter[str] = Counter()
    pronunciation_dialect_counts: Counter[str] = Counter()
    pronunciation_system_counts: Counter[str] = Counter()
    syllable_count_method_counts: Counter[str] = Counter()
    metadata_coverage: Counter[str] = Counter()
    annotation_states: Counter[str] = Counter()
    field_states: dict[str, Counter[str]] = {
        field: Counter()
        for field in (
            "word_id", "word", "original_forms", "word_source_refs",
            "grade_placements", "learner_levels", "frequency_observations",
            "candidate_input_refs", "pronunciations", "annotations",
            "review_status", "review_notes", "annotation_guide_version",
        )
    }
    ambiguous_annotation_count = 0
    words_with_review_notes = 0
    normalized_words: dict[str, str] = {}
    validate_sources = source_registry_path is not None

    for record in records:
        if not isinstance(record, dict):
            _add_issue(issues, "error", "record_not_object", None, "Each JSONL row must be a JSON object.")
            for counts in field_states.values():
                counts["missing_key"] += 1
            continue
        try:
            record_id = _record_id(record)
        except ValueError as exc:
            _add_issue(issues, "error", "missing_record_id", None, str(exc))
            continue
        for field, counts in field_states.items():
            if field not in record:
                counts["missing_key"] += 1
            elif record[field] is None:
                counts["explicit_null"] += 1
            elif isinstance(record[field], list) and not record[field]:
                counts["empty_array"] += 1
            else:
                counts["populated"] += 1
        if record_id in seen_ids:
            _add_issue(issues, "error", "duplicate_record_id", record_id, "word_id/id must be unique.")
        seen_ids.add(record_id)
        word = str(record.get("word", ""))
        normalized = unicodedata.normalize("NFKC", word).casefold()
        if normalized in normalized_words and normalized_words[normalized] != record_id:
            _add_issue(issues, "error", "duplicate_normalized_word", record_id, f"Same normalized spelling as record {normalized_words[normalized]!r}.")
        else:
            normalized_words[normalized] = record_id

        state = str(record.get("review_status") or record.get("word_review_status") or record.get("verification_status") or "unreviewed").casefold()
        review_states[state] += 1
        notes = record.get("review_notes")
        if isinstance(notes, list) and any(isinstance(note, str) and note.strip() for note in notes):
            words_with_review_notes += 1
        annotations = record.get("annotations")
        categories_for_word: set[str] = set()
        word_refs = record.get("word_source_refs", [])
        if isinstance(word_refs, list):
            for reference in word_refs:
                source_id = _source_id(reference)
                if source_id:
                    source_counts[source_id] += 1
                    word_source_counts[source_id] += 1
                    if isinstance(reference, dict) and reference.get("artifact_id"):
                        artifact_key = f"{source_id}:{reference.get('artifact_id')}:{reference.get('artifact_sha256', 'missing')}"
                        source_artifact_counts[artifact_key] += 1
        if isinstance(annotations, list):
            for annotation in annotations:
                if not isinstance(annotation, dict) or not annotation.get("category"):
                    continue
                annotation_state = str(annotation.get("verification_status") or "unspecified").casefold()
                annotation_states[annotation_state] += 1
                ambiguity_notes = annotation.get("ambiguity_notes")
                if isinstance(ambiguity_notes, list) and any(
                    isinstance(note, str) and note.strip() for note in ambiguity_notes
                ):
                    ambiguous_annotation_count += 1
                category = str(annotation["category"])
                category_annotations[category] += 1
                categories_for_word.add(category)
                for reference in (annotation.get("source_refs", []) if isinstance(annotation.get("source_refs", []), list) else []):
                    source_id = _source_id(reference)
                    if source_id:
                        source_counts[source_id] += 1
                        annotation_source_counts[source_id] += 1
        for category in categories_for_word:
            category_words[category] += 1
        placements = record.get("grade_placements") or []
        if isinstance(placements, list):
            for placement in placements:
                if isinstance(placement, dict):
                    source_id = str(placement.get("source_id") or placement.get("source") or "unspecified")
                    grade = str(placement.get("grade") or placement.get("class") or placement.get("level") or placement.get("grade_band") or "unspecified")
                    grade_sources[f"{source_id}:{grade}"] += 1
        if isinstance(placements, list) and placements:
            metadata_coverage["words_with_grade_placements"] += 1
        levels = record.get("learner_levels") or []
        if isinstance(levels, list):
            if levels:
                metadata_coverage["words_with_learner_levels"] += 1
            for level in levels:
                if isinstance(level, dict):
                    key = f"{level.get('source_id', 'unspecified')}:{level.get('system', 'unspecified')}:{level.get('level', 'unspecified')}"
                    learner_level_counts[key] += 1
        frequency_values = record.get("frequency_observations") or []
        if isinstance(frequency_values, list):
            if frequency_values:
                metadata_coverage["words_with_frequency_observations"] += 1
            for observation in frequency_values:
                if isinstance(observation, dict):
                    key = f"{observation.get('source_id', 'unspecified')}:{observation.get('measure', 'unspecified')}"
                    frequency_measure_counts[key] += 1
        pronunciations = record.get("pronunciations") or []
        if isinstance(pronunciations, list) and pronunciations:
            metadata_coverage["words_with_pronunciations"] += 1
            for pronunciation in pronunciations:
                if not isinstance(pronunciation, dict):
                    continue
                pronunciation_source_counts[str(pronunciation.get("source_id") or "unspecified")] += 1
                pronunciation_dialect_counts[str(pronunciation.get("dialect") or pronunciation.get("variety") or "unspecified")] += 1
                pronunciation_system_counts[str(pronunciation.get("transcription_system") or "unspecified")] += 1
                if pronunciation.get("syllable_count") is not None:
                    syllable_count_method_counts[str(pronunciation.get("syllable_count_method") or "unspecified")] += 1
        input_refs = record.get("candidate_input_refs") or []
        if isinstance(input_refs, list) and input_refs:
            metadata_coverage["words_with_candidate_input_refs"] += 1
        _validate_record(record, record_id, issues, registry, validate_sources=validate_sources)

    errors = sum(issue["severity"] == "error" for issue in issues)
    warnings = sum(issue["severity"] == "warning" for issue in issues)
    issue_counts = Counter(issue["code"] for issue in issues)
    duplicate_counts = {
        "record_ids": issue_counts["duplicate_record_id"],
        "normalized_words": issue_counts["duplicate_normalized_word"],
        "annotations": issue_counts["duplicate_annotation"],
    }
    conflict_issue_counts = {
        code: count for code, count in sorted(issue_counts.items()) if "conflict" in code
    }
    verified_word_count = sum(count for state, count in review_states.items() if state in COMPLETE_REVIEW_STATES)
    annotation_count = sum(annotation_states.values())
    verified_annotation_count = sum(
        count for state, count in annotation_states.items() if state in COMPLETE_REVIEW_STATES
    )
    field_missingness = {
        field: {
            "missing_key_count": counts["missing_key"],
            "explicit_null_count": counts["explicit_null"],
            "empty_array_count": counts["empty_array"],
            "populated_count": counts["populated"],
            "missing_or_null_count": counts["missing_key"] + counts["explicit_null"],
            "missing_or_null_percent": round(
                100 * (counts["missing_key"] + counts["explicit_null"]) / len(records), 2
            ) if records else 0.0,
        }
        for field, counts in sorted(field_states.items())
    }
    raw_bytes = Path(dataset_path).read_bytes()
    return {
        "dataset_path": str(dataset_path),
        "dataset_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "word_count": len(records),
        "unique_normalized_words": len(normalized_words),
        "review_state_distribution": dict(sorted(review_states.items())),
        "reviewed_word_count": verified_word_count,
        "unverified_word_count": len(records) - verified_word_count,
        "category_word_counts": dict(sorted(category_words.items())),
        "category_annotation_counts": dict(sorted(category_annotations.items())),
        "annotation_verification_distribution": dict(sorted(annotation_states.items())),
        "annotation_count": annotation_count,
        "verified_annotation_count": verified_annotation_count,
        "unverified_annotation_count": annotation_count - verified_annotation_count,
        "ambiguous_annotation_count": ambiguous_annotation_count,
        "words_with_review_notes": words_with_review_notes,
        "duplicate_counts": duplicate_counts,
        "conflict_issue_count": sum(conflict_issue_counts.values()),
        "conflict_issue_distribution": conflict_issue_counts,
        "field_missingness": field_missingness,
        "grade_source_distribution": dict(sorted(grade_sources.items())),
        "source_usage_distribution": dict(sorted(source_counts.items())),
        "word_source_distribution": dict(sorted(word_source_counts.items())),
        "source_artifact_distribution": dict(sorted(source_artifact_counts.items())),
        "annotation_source_distribution": dict(sorted(annotation_source_counts.items())),
        "learner_level_distribution": dict(sorted(learner_level_counts.items())),
        "frequency_measure_distribution": dict(sorted(frequency_measure_counts.items())),
        "pronunciation_source_distribution": dict(sorted(pronunciation_source_counts.items())),
        "pronunciation_dialect_distribution": dict(sorted(pronunciation_dialect_counts.items())),
        "pronunciation_system_distribution": dict(sorted(pronunciation_system_counts.items())),
        "syllable_count_method_distribution": dict(sorted(syllable_count_method_counts.items())),
        "metadata_coverage": dict(sorted(metadata_coverage.items())),
        "source_registry_count": len(registry),
        "error_count": errors,
        "warning_count": warnings,
        "issues": issues,
        "note": "Structural/data quality report only; it does not measure linguistic accuracy.",
    }


def markdown_quality_report(report: dict[str, Any]) -> str:
    lines = [
        "# Dataset validation report", "",
        f"- Words: {report['word_count']}",
        f"- Unique normalized spellings: {report['unique_normalized_words']}",
        f"- Errors: {report['error_count']}",
        f"- Warnings: {report['warning_count']}",
        f"- Dataset SHA-256: `{report['dataset_sha256']}`", "",
        "> This is a structural/data quality report, not a linguistic accuracy score.", "",
        "## Category word counts", "",
        "| Category | Words |", "|---|---:|",
    ]
    for category, count in report["category_word_counts"].items():
        lines.append(f"| `{category}` | {count} |")
    lines.extend(["", "## Word review states", "", "| State | Words |", "|---|---:|"])
    lines.extend(f"| `{state}` | {count} |" for state, count in report["review_state_distribution"].items())
    lines.extend([
        "", "## Review and annotation completeness", "",
        f"- Reviewed words: {report.get('reviewed_word_count', 0)}",
        f"- Unverified words: {report.get('unverified_word_count', 0)}",
        f"- Annotations: {report.get('annotation_count', 0)}",
        f"- Verified annotations: {report.get('verified_annotation_count', 0)}",
        f"- Unverified annotations: {report.get('unverified_annotation_count', 0)}",
        f"- Annotations with ambiguity notes: {report.get('ambiguous_annotation_count', 0)}",
        f"- Words with review notes: {report.get('words_with_review_notes', 0)}",
        f"- Duplicate records/words/annotations: {report.get('duplicate_counts', {})}",
        f"- Review-status conflicts: {report.get('conflict_issue_count', 0)}", "",
        "### Field missingness", "",
        "Missingness counts absent keys and explicit null values; empty arrays are reported separately.", "",
        "| Field | Missing keys | Explicit nulls | Empty arrays | Missing or null % |",
        "|---|---:|---:|---:|---:|",
    ])
    for field, counts in report.get("field_missingness", {}).items():
        lines.append(
            f"| `{field}` | {counts['missing_key_count']} | {counts['explicit_null_count']} | "
            f"{counts['empty_array_count']} | {counts['missing_or_null_percent']:.2f}% |"
        )
    lines.extend(["", "## Grade placements by source", ""])
    if report["grade_source_distribution"]:
        lines.extend(["| Source : grade/level | Placements |", "|---|---:|"])
        lines.extend(f"| `{label}` | {count} |" for label, count in report["grade_source_distribution"].items())
    else:
        lines.append("No grade placements are present.")
    lines.extend(["", "## Word and annotation source usage", ""])
    for heading, key in (("Word sources", "word_source_distribution"), ("Annotation sources", "annotation_source_distribution")):
        lines.extend([f"### {heading}", ""])
        values = report.get(key, {})
        if values:
            lines.extend(["| Source ID | References |", "|---|---:|"])
            lines.extend(f"| `{source_id}` | {count} |" for source_id, count in values.items())
        else:
            lines.append("No source references are present.")
        lines.append("")
    lines.extend(["## Exact source artifacts", ""])
    artifacts = report.get("source_artifact_distribution", {})
    if artifacts:
        lines.extend(["| Source : artifact ID : SHA-256 | Word references |", "|---|---:|"])
        lines.extend(f"| `{artifact}` | {count} |" for artifact, count in artifacts.items())
    else:
        lines.append("No exact artifact-level word references are present.")
    lines.append("")
    lines.extend(["", "## Source and level metadata coverage", "", "| Metadata field | Words with values |", "|---|---:|"])
    coverage = report.get("metadata_coverage", {})
    for field in ("words_with_grade_placements", "words_with_learner_levels", "words_with_frequency_observations", "words_with_pronunciations", "words_with_candidate_input_refs"):
        lines.append(f"| `{field}` | {coverage.get(field, 0)} |")
    lines.extend(["", "## Source-native learner levels", ""])
    if report.get("learner_level_distribution"):
        lines.extend(["| Source : system : level | Records |", "|---|---:|"])
        lines.extend(f"| `{label}` | {count} |" for label, count in report["learner_level_distribution"].items())
    else:
        lines.append("No source-native learner-level values are present.")
    lines.extend(["", "## Frequency measures", ""])
    if report.get("frequency_measure_distribution"):
        lines.extend(["| Source : measure | Records |", "|---|---:|"])
        lines.extend(f"| `{label}` | {count} |" for label, count in report["frequency_measure_distribution"].items())
    else:
        lines.append("No frequency observations are present.")
    lines.extend(["", "## Pronunciation provenance", ""])
    for heading, key in (
        ("Sources", "pronunciation_source_distribution"),
        ("Dialects/varieties", "pronunciation_dialect_distribution"),
        ("Transcription systems", "pronunciation_system_distribution"),
        ("Syllable-count methods", "syllable_count_method_distribution"),
    ):
        lines.extend([f"### {heading}", ""])
        values = report.get(key, {})
        if values:
            lines.extend(["| Value | Pronunciation records |", "|---|---:|"])
            lines.extend(f"| `{value}` | {count} |" for value, count in values.items())
        else:
            lines.append("No pronunciation records are present.")
        lines.append("")
    lines.extend(["", "## Issues", ""])
    if not report["issues"]:
        lines.append("No structural errors or warnings found.")
    else:
        for issue in report["issues"]:
            record = f" ({issue['record_id']})" if issue.get("record_id") else ""
            lines.append(f"- **{issue['severity']} {issue['code']}**{record}: {issue['message']}")
    lines.append("")
    return "\n".join(lines)
