"""Evaluate stage G (CLAP style) against its own reference set, and derive its score bands.

    cd backend && uv run --no-sync python evals/audio_style_eval.py                 # dev
    cd backend && uv run --no-sync python evals/audio_style_eval.py --partition heldout  # once

The set searched is the production one, data/audio_style (scripts/style_refs.py: every track of
the landmark index), so the bands hold for the size users see (bar G, evals/audio_set_bars.py:
"re-measured at each collection size"). Its tracks of the other partition only act as more
distractors. The cases are the partition's copies of its references (exact and altered) and its
negatives (tracks in no collection). The top-1 score is the centered cosine of the upload path
(audio/similarity.py), rounded to the two decimals that are shown.

Bands, from the dev negatives only: high = the lowest shown score that at most 1 % of them reach
(as stage B's limit); low = below their median (half of all unrelated songs reach it). The gate
of bar G: AUC of all copies against the negatives >= 0.90, else G shows no bands. The held-out
run may happen once per set (the result file is committed). No LLM; CPU, about 1 s per case.
"""

import argparse
import csv
import json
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
from audio_landmark_eval import twins_in  # noqa: E402
from audio_metrics import roc_auc  # noqa: E402
from audio_set_schema import Case, Manifest  # noqa: E402
from audio_stats import OUT, heldout_result, interval, refuse_heldout_unless_allowed  # noqa: E402

from music_rights_agent.audio.embed import embed_waveform  # noqa: E402
from music_rights_agent.audio.refs import load_refs, searchable  # noqa: E402
from music_rights_agent.audio.similarity import top_k  # noqa: E402
from music_rights_agent.config import get_settings  # noqa: E402

POSITIVE = ("exact_copy", "altered_copy")
NEGATIVE = ("negative", "negative_same_artist")
FALSE_ALARM = 0.01
AUC_BAR = 0.90


def high_limit(negatives: list[float]) -> float:
    """Lowest two-decimal score reached by at most FALSE_ALARM of the negatives."""
    ranked = sorted(negatives, reverse=True)
    allowed = int(FALSE_ALARM * len(ranked))
    return round(ranked[allowed] + 0.01, 2) if len(ranked) > allowed else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--partition", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--refs", type=Path, default=None, help="default: AUDIO_STYLE dir")
    parser.add_argument("--limit", type=int, default=0, help="dev only: N positives per class")
    args = parser.parse_args()
    folder = args.refs or get_settings().audio_style_dir
    stage = f"style_{folder.name}"  # one held-out run per reference set
    refuse_heldout_unless_allowed(args.partition, stage)

    refs = load_refs(folder)
    rows_of = searchable(refs.manifest)
    ids = [t.id for _, t in rows_of]
    matrix = refs.embeddings[[i for i, _ in rows_of]].astype(np.float32)

    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle)
                 if r["partition"] == args.partition and r["kind"] in (*POSITIVE, *NEGATIVE)]
    twins = twins_in(set(ids))  # same recording as a reference under another id: left out
    left_out = sorted(c.query for c in cases if c.kind in NEGATIVE and c.query in twins)
    cases = [c for c in cases if not (c.kind in NEGATIVE and c.query in twins)]
    leaked = sorted({c.query for c in cases if c.kind in NEGATIVE} & set(ids))
    if leaked:
        sys.exit(f"negatives are in the reference set: {leaked[:3]}")
    cases = [c for c in cases if c.kind in NEGATIVE or c.expected in set(ids)]
    if args.limit and args.partition == "dev":
        seen: dict[str, int] = defaultdict(int)
        kept = []
        for c in cases:
            seen[c.transform] += c.kind in POSITIVE
            if c.kind in NEGATIVE or seen[c.transform] <= args.limit:
                kept.append(c)
        cases = kept
    reader = aio.Reader(manifest, aq.wanted_ids(cases))
    items = manifest.by_id()

    rows, t0 = [], time.time()
    for n, case in enumerate(cases):
        applied = aq.query_audio(case, reader, manifest.seed)
        (row, score), = top_k(embed_waveform(applied.wave, applied.rate), matrix, refs.mean, k=1)
        rows.append({"case": case.case_id, "kind": case.kind, "transform": case.transform or "-",
                     "expected": case.expected, "found": ids[row], "score": round(score, 2),
                     "artist": items[case.query].artist_id})
        if n % 100 == 0:
            print(f"  {n}/{len(cases)}  {time.time() - t0:.0f} s", flush=True)

    neg = [r["score"] for r in rows if r["kind"] in NEGATIVE]
    pos_rows = [r for r in rows if r["kind"] in POSITIVE]
    auc = roc_auc(np.array([r["score"] for r in pos_rows]), np.array(neg))
    high, low = high_limit(neg), round(float(np.median(neg)), 2)
    rng = np.random.default_rng(0)
    classes = {}
    for transform in sorted({r["transform"] for r in pos_rows}):
        mine = [r for r in pos_rows if r["transform"] == transform]
        right = [(r["artist"], r["found"] == r["expected"]) for r in mine]
        lo, hi = interval(right, rng)
        classes[transform] = {
            "n": len(mine), "top1_right": round(sum(f for _, f in right) / len(mine), 3),
            "ci95": [round(lo, 3), round(hi, 3)],
            "auc": round(roc_auc(np.array([r["score"] for r in mine]), np.array(neg)), 3),
            "high": sum(r["score"] >= high for r in mine),
            "median": float(np.median([r["score"] for r in mine]))}
    summary = {
        "partition": args.partition, "set": str(folder), "references": len(ids),
        "negatives_left_out_as_twins": left_out,
        "cases": len(rows),
        "negatives": len(neg), "auc_all": round(auc, 3), "bar_auc": AUC_BAR,
        "bar_met": auc >= AUC_BAR, "band_high": high, "band_low": low,
        "negative_max": max(neg), "negative_median": low,
        "negatives_high": sum(s >= high for s in neg), "classes": classes}
    for key, c in classes.items():
        print(f"{key:16s} top1 {c['top1_right']:5.3f} {c['ci95']} auc {c['auc']:.3f} "
              f"high {c['high']}/{c['n']} median {c['median']:.2f}")
    print({k: v for k, v in summary.items() if k != "classes"})
    target = (heldout_result(stage) if args.partition == "heldout"
              else OUT / f"_cache/style_dev_{len(ids)}.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({**summary, "rows": rows}, indent=1), encoding="utf-8")
    print("written:", target)


if __name__ == "__main__":
    main()
