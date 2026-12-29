"""Prepare a source-backed, blinded Phase 3 review pool without labels."""

from __future__ import annotations

import hashlib
import json
import random
import unicodedata
from pathlib import Path

from phonics_ml.splitting import _load_jsonl


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/normalized/merged_candidates.jsonl"
PILOT = ROOT / "data/pilot_ten_category_candidates.jsonl"
PHASE2 = ROOT / "data/splits/pilot_50_50/split_assignments.json"
OUT = ROOT / "data/independent_review"
SEED = 20261227
TARGET = 300


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    source_records = _load_jsonl(SOURCE)
    pilot_records = _load_jsonl(PILOT)
    phase2 = json.loads(PHASE2.read_text(encoding="utf-8"))
    excluded_ids = set(phase2["assignments"])
    excluded_words = {
        unicodedata.normalize("NFKC", row["word"]).casefold()
        for row in pilot_records
    }
    seen: set[str] = set()
    candidates = []
    for row in source_records:
        word = unicodedata.normalize("NFKC", str(row.get("word", ""))).casefold()
        if not word.isalpha() or not word.isascii() or len(word) < 2:
            continue
        if word in excluded_words or word in seen:
            continue
        seen.add(word)
        candidate = dict(row)
        candidate["word_id"] = "phase3-" + hashlib.sha256(word.encode("ascii")).hexdigest()[:12]
        candidate["word"] = word
        candidate["annotations"] = None
        candidate["review_status"] = "unreviewed"
        candidate["review_notes"] = []
        candidate["annotation_guide_version"] = "1.2"
        candidate["phase3_pool_seed"] = SEED
        candidates.append(candidate)
    rng = random.Random(SEED)
    rng.shuffle(candidates)
    candidates = candidates[:TARGET]
    if len(candidates) < TARGET:
        raise RuntimeError(f"Only {len(candidates)} eligible source candidates found; expected {TARGET}.")

    OUT.mkdir(parents=True, exist_ok=True)
    candidate_path = OUT / "candidates.jsonl"
    candidate_path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in candidates), encoding="utf-8")
    blind_paths = {}
    for reviewer in ("a", "b"):
        reviewed = []
        for row in candidates:
            item = {k: v for k, v in row.items() if k not in {"annotations", "review_status", "review_notes", "phase3_pool_seed"}}
            item.update({
                "annotations": None,
                "review_status": "unreviewed",
                "reviewer_id": f"reviewer_{reviewer}",
                "review_notes": [],
                "annotation_guide_version": "1.2",
            })
            reviewed.append(item)
        path = OUT / f"reviewer_{reviewer}_blind.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in reviewed), encoding="utf-8")
        blind_paths[reviewer] = {"path": str(path.relative_to(ROOT)), "sha256": digest(path)}

    manifest = {
        "schema_version": 1,
        "status": "review_required",
        "purpose": "Independent Phase 3 evaluation candidate pool; no labels or predictions included.",
        "selection": "Deterministic seeded sample from the verified merged source candidate corpus, after excluding all 150 Phase 2 pilot spellings; deduplicated by normalized spelling.",
        "seed": SEED,
        "target_word_count": TARGET,
        "word_count": len(candidates),
        "phase2_pilot_excluded_word_count": len(excluded_words),
        "phase2_assignment_ids_excluded": len(excluded_ids),
        "source_file": str(SOURCE.relative_to(ROOT)),
        "source_sha256": digest(SOURCE),
        "phase2_split_manifest": str(PHASE2.relative_to(ROOT)),
        "phase2_split_manifest_sha256": digest(PHASE2),
        "candidate_file": str(candidate_path.relative_to(ROOT)),
        "candidate_sha256": digest(candidate_path),
        "reviewers": blind_paths,
        "guide": "annotation_guide.md",
        "guide_sha256": digest(ROOT / "annotation_guide.md"),
        "limitations": [
            "The sample is source-list-derived, not a representative sample of all English words.",
            "The selected source corpus has no reviewed phonics labels; both independent human reviews are required.",
            "No model or rule predictions were generated or included in reviewer files.",
            "Category balance is not known until review; additional sampling may be needed for rare categories.",
        ],
    }
    manifest_path = OUT / "pool_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"word_count": len(candidates), "manifest": str(manifest_path.relative_to(ROOT)), "reviewers": blind_paths}, indent=2))


if __name__ == "__main__":
    main()
