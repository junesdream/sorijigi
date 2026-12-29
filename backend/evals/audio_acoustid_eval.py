"""Evaluate stage A (AcoustID, audio/acoustid_lookup.py) on the whole-song cases of the eval set.

    cd backend && uv run --extra audio --extra audio-acoustid python evals/audio_acoustid_eval.py
    cd backend && ... python evals/audio_acoustid_eval.py --partition heldout   # once

Needs `fpcalc` and ACOUSTID_API_KEY (.env). It runs the non-commercial service on purpose: the
flag AUDIO_NONCOMMERCIAL is not consulted here. Only fingerprints and durations are sent; the
answers are cached in the git-ignored `_cache/acoustid/`, so a second run asks nothing.

The set's tracks are Creative Commons tracks of the FMA pack, many of them unknown to AcoustID, so
"found" alone would measure the database, not the stage. The clean reference track is therefore
looked up first; a case counts only where the clean track is **known** (`known`). A case is found
when its recordings share a MusicBrainz id with the clean track, a *wrong recording* when it
matches but shares none (must be 0). Negatives are not in the collection: a hit there is a known
recording, not an error, unless it is a recording of a reference (`reference_recordings`).
In a mix the loud partner track is what AcoustID hears: a match with the partner's recording is
counted as `partner`, not as a wrong recording (the partner is looked up clean too).
Whole-song cases only (no excerpts or splices); stage F kinds and partly-AI are not tested here.
Scores are cut at 0.5, 0.8 and 0.9 after the fact, from the stored scores.
"""

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import audio_set_io as aio  # noqa: E402
import audio_set_query as aq  # noqa: E402
from audio_set_schema import Case, Manifest  # noqa: E402
from audio_stats import OUT, heldout_result, interval, refuse_heldout_unless_allowed  # noqa: E402

from music_rights_agent.audio.acoustid_lookup import AcoustidLookup  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402

POSITIVE = ("exact_copy", "altered_copy", "mixed", "remix_synth", "cover_synth")
NEGATIVE = ("negative", "negative_same_artist")
PARTIAL = ("excerpt30", "excerpt10", "excerpt5")  # not whole songs
CUTS = (0.5, 0.8, 0.9)
CACHE = OUT / "_cache/acoustid"


def cached_lookup(real):
    """pyacoustid's lookup with the answers kept on disk, keyed by fingerprint and duration."""
    def lookup(apikey, fp, duration, meta=None, timeout=None):
        raw = fp if isinstance(fp, bytes) else str(fp).encode()
        name = hashlib.sha256(raw + str(int(duration)).encode()).hexdigest() + ".json"
        path = CACHE / name
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        answer = real(apikey, fp, duration, meta=meta, timeout=timeout)
        if answer.get("status") == "ok":
            CACHE.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(answer), encoding="utf-8")
        return answer
    return lookup


def ids(result: dict, cut: float) -> set[str]:
    return {r["recording_id"] for r in result["recordings"] if r["score"] >= cut}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--partition", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--limit", type=int, default=0, help="dev only: N cases per class")
    args = parser.parse_args()
    refuse_heldout_unless_allowed(args.partition, "acoustid")
    key = Settings().acoustid_api_key or os.environ.get("ACOUSTID_API_KEY", "")
    if not key:
        sys.exit("ACOUSTID_API_KEY is not set (.env)")

    import acoustid

    stage = AcoustidLookup(key, min_score=0.0, lookup=cached_lookup(acoustid.lookup))
    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle)
                 if r["partition"] == args.partition and r["kind"] in (*POSITIVE, *NEGATIVE)
                 and r["transform"] not in PARTIAL]
    if args.limit and args.partition == "dev":
        seen: dict[tuple[str, str], int] = defaultdict(int)
        kept = []
        for c in cases:
            seen[(c.kind, c.transform)] += 1
            if seen[(c.kind, c.transform)] <= args.limit:
                kept.append(c)
        cases = kept
    originals = sorted({c.expected for c in cases if c.kind in POSITIVE and c.kind[-5:] != "synth"})
    reader = aio.Reader(manifest, set(originals) | aq.wanted_ids(cases))
    items = manifest.by_id()

    def ask(wave) -> dict:
        r = stage.identify_wave(wave, aio.RATE)
        return {"status": r.status, "reason": r.reason,
                "recordings": [{"recording_id": x.recording_id, "score": x.score,
                                "title": x.title, "artist": x.artist} for x in r.recordings]}

    t0 = time.time()
    clean = {}
    for n, ref in enumerate(originals):
        clean[ref] = ask(reader.wave(ref))
        if n % 20 == 0:
            print(f"  originals {n}/{len(originals)}  {time.time() - t0:.0f} s", flush=True)
    rows, partners = [], {}
    for n, case in enumerate(cases):
        got = ask(aq.query_audio(case, reader, manifest.seed).wave)
        if case.partner and case.partner not in partners:
            partners[case.partner] = ask(reader.wave(case.partner))
        rows.append({"case": case.case_id, "kind": case.kind, "transform": case.transform,
                     "expected": case.expected, "partner": case.partner,
                     "artist": items[case.query].artist_id, **got})
        if n % 50 == 0:
            print(f"  cases {n}/{len(cases)}  {time.time() - t0:.0f} s", flush=True)

    failures = sum(r["status"] == "unavailable"
                   for r in [*clean.values(), *partners.values(), *rows])
    reference_recordings = {i for c in clean.values() for i in ids(c, 0.0)}
    rng = np.random.default_rng(0)
    report: dict[str, dict] = {}
    for cut in CUTS:
        known = [ref for ref, c in clean.items() if ids(c, cut)]
        report[f"known_originals@{cut}"] = {"known": len(known), "of": len(clean)}
        for kind in POSITIVE:
            for transform in sorted({r["transform"] for r in rows if r["kind"] == kind}):
                mine = [r for r in rows if r["kind"] == kind and r["transform"] == transform]
                synthetic = kind.endswith("synth")
                flags, wrong, extra, partner = [], 0, 0, 0
                for r in mine:
                    own = ids(r, cut)
                    ref_ids = ids(clean[r["expected"]], cut) if r["expected"] in clean else set()
                    if synthetic or not ref_ids:
                        extra += bool(own)
                        continue
                    flags.append((r["artist"], bool(own & ref_ids)))
                    heard = r["partner"] and own & ids(partners[r["partner"]], cut)
                    partner += bool(heard) and not own & ref_ids
                    wrong += bool(own) and not own & ref_ids and not heard
                if flags:
                    lo, hi = interval(flags, rng)
                    found = sum(h for _, h in flags)
                    entry = {"known_cases": len(flags), "found": found,
                             "rate": round(found / len(flags), 3),
                             "ci95": [round(lo, 3), round(hi, 3)], "wrong_recording": wrong,
                             "partner": partner, "artists": len({a for a, _ in flags})}
                else:
                    entry = {"known_cases": 0}
                entry.update({"n": len(mine),
                              "matched_where_original_unknown_or_synthetic": extra})
                report[f"{kind}:{transform or '-'}@{cut}"] = entry
        negatives = [r for r in rows if r["kind"] in NEGATIVE]
        hits = [r for r in negatives if ids(r, cut)]
        report[f"negative@{cut}"] = {
            "n": len(negatives), "known_recordings": len(hits),
            "of_a_reference": sum(bool(ids(r, cut) & reference_recordings) for r in hits)}
    known_artists = {items[ref].artist_id for ref, c in clean.items() if ids(c, 0.5)}
    summary = {"partition": args.partition, "originals": len(clean), "cases": len(rows),
               "known_artists": len(known_artists), "lookup_failures": failures,
               "classes": report}
    for key_, v in report.items():
        print(f"{key_:42s} {v}")
    print({k: v for k, v in summary.items() if k != "classes"})
    target = (heldout_result("acoustid") if args.partition == "heldout"
              else OUT / "_cache/acoustid_dev.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    full = {**summary, "clean": clean, "partners": partners, "rows": rows}
    target.write_text(json.dumps(full, indent=1), encoding="utf-8")
    print("written:", target)


if __name__ == "__main__":
    main()
