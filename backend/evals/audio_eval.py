"""How well does the top-1 score separate altered copies of references from other tracks?

Positives: 5 altered copies (speed +-5 %, EQ, noise 20 dB, 30 s excerpt, MP3 re-encode) of each
searchable reference. Negatives: the held-out tracks (never in the collection), the references
without a verified license (also not in the collection) and up to 30 more tracks of the same FMA
shard by other artists. Every input goes through validate_upload + find_similar, like an upload.
No LLM, CPU only. The audio is read from the local shard (git-ignored) and never written to disk.

Run from backend/ (about 5 minutes on an M1):
  uv sync --extra audio --extra audio-build --extra audio-eval
  uv run python evals/audio_eval.py [--extras 30] [--refs N] [--no-chart]
Writes evals/results/audio_eval.csv and docs/evaluation/images/audio_scores.png, prints the tables.
"""

import argparse
import csv
import io
import json
import random
import statistics
import sys
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import chromadb
import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))  # sibling modules
sys.path.insert(0, str(HERE.parent / "scripts"))  # shard helpers of the build script

import audio_transforms as tf  # noqa: E402
from audio_metrics import (  # noqa: E402
    band_counts,
    derive_bands,
    describe,
    roc_auc,
    split_stability,
)
from build_audio_refs import read_audio, read_metadata  # noqa: E402

from music_rights_agent.audio.embed import decode_mono  # noqa: E402
from music_rights_agent.audio.errors import AudioValidationError  # noqa: E402
from music_rights_agent.audio.refs import load_refs, searchable  # noqa: E402
from music_rights_agent.audio.similarity import find_similar  # noqa: E402
from music_rights_agent.audio.validation import validate_upload  # noqa: E402
from music_rights_agent.config import get_settings  # noqa: E402

BACKEND = HERE.parent
SHARD = BACKEND / "data/audio_refs/_cache/data/train-00000-of-00013.parquet"
CSV_PATH = HERE / "results/audio_eval.csv"
CHART_PATH = BACKEND.parent / "docs/evaluation/images/audio_scores.png"
FIELDS = ["input_id", "kind", "group", "source_ref", "transform", "detail", "top1_id",
          "top1_title", "top1_score", "top2_score", "correct", "seconds", "error"]


@dataclass
class Item:
    input_id: str
    kind: str  # positive | negative
    group: str  # copy | heldout | excluded_ref | extra
    source_ref: str  # reference the copy was made from ("" for negatives)
    transform: str  # speed | eq | noise | excerpt | mp3 | original
    detail: str
    data: bytes


def shard_rows(shard: Path) -> tuple[list[dict], dict[int, int]]:
    """Metadata rows of the shard and fma_id -> row number."""
    _, rows = read_metadata(shard)
    paths = pq.read_table(shard, columns=["audio.path"]).column(0).to_pylist()
    return rows, {int(p.split("_")[0]): i for i, p in enumerate(paths)}


def extra_rows(rows: list[dict], row_of: dict[int, int], known: list, seed: int) -> list[int]:
    """Shard rows that are not in the manifest, by artists that are not, one track per artist."""
    known_rows = {row_of[t.fma_id] for t in known}
    artists = {rows[r]["artist"] for r in known_rows}
    order = list(range(len(rows)))
    random.Random(seed).shuffle(order)
    seen, picked = set(artists), []
    for i in order:
        artist = rows[i]["artist"]
        named = artist.strip() and rows[i]["title"].strip()
        if i not in known_rows and named and artist not in seen:
            seen.add(artist)
            picked.append(i)
    return picked


def positives(wanted, audio, row_of, seed) -> Iterator[Item]:
    """Altered copies, made one reference at a time (a copy can be 20 MB)."""
    for index, (_, track) in enumerate(wanted):
        wave, rate = decode_mono(io.BytesIO(audio[row_of[track.fma_id]]["bytes"]))
        for copy in tf.make_copies(wave, rate, index, seed):
            yield Item(f"{track.id}|{copy.transform}", "positive", "copy", track.id,
                       copy.transform, copy.detail, copy.data)


def run_item(item: Item, refs, client, settings, url_to_id: dict[str, str]) -> dict:
    row = {k: "" for k in FIELDS}
    row |= {"input_id": item.input_id, "kind": item.kind, "group": item.group,
            "source_ref": item.source_ref, "transform": item.transform, "detail": item.detail}
    start = time.perf_counter()
    try:
        result = find_similar(item.data, 3, refs=refs, client=client, settings=settings)
    except AudioValidationError as exc:
        row["error"] = exc.code
        return row
    row["seconds"] = round(time.perf_counter() - start, 3)
    top, second = result.hits[0], result.hits[1]
    row |= {"top1_id": url_to_id[top.url], "top1_title": top.title,
            "top1_score": round(top.score, 4), "top2_score": round(second.score, 4)}
    if item.kind == "positive":
        row["correct"] = int(row["top1_id"] == item.source_ref)
    return row


def table(headers: list[str], body: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in r) + " |" for r in body])


def f(x: float) -> str:
    return "n/a" if x != x else f"{x:.3f}"


def scores(rows: list[dict], **where) -> np.ndarray:
    keep = [r for r in rows if not r["error"] and all(r[k] == v for k, v in where.items())]
    return np.array([r["top1_score"] for r in keep], dtype=float)


def report(rows: list[dict]) -> tuple[list, object]:
    """Print the tables; return the chart rows and the bands."""
    pos, neg = scores(rows, kind="positive"), scores(rows, kind="negative")
    ok = [r for r in rows if not r["error"]]
    errors = [r for r in rows if r["error"]]
    print(f"\n{len(rows)} inputs, {len(errors)} rejected by validation:",
          [(r["input_id"], r["error"]) for r in errors])

    body, chart = [], []
    for name in (*tf.TRANSFORMS, "all copies"):
        sel = [r for r in ok if r["kind"] == "positive" and name in (r["transform"], "all copies")]
        s = np.array([r["top1_score"] for r in sel])
        hit = sum(r["correct"] for r in sel)
        d = describe(s)
        body.append([name, d["n"], f"{hit}/{d['n']} ({100 * hit / max(d['n'], 1):.0f} %)",
                     f(d["min"]), f(d["median"]), f(d["max"]), f(roc_auc(s, neg))])
        if name != "all copies":
            chart.append((name, "positive", s))
    print("\nPositives (altered copies); AUC against all negatives")
    print(table(["transform", "n", "top-1 correct", "min", "median", "max", "AUC"], body))

    body = []
    for name, where in (("held-out", {"group": "heldout"}), ("other FMA", {"group": "extra"}),
                        ("no verified license", {"group": "excluded_ref"}), ("all negatives", {})):
        s = scores(rows, kind="negative", **where)
        d = describe(s)
        body.append([name, d["n"], f(d["min"]), f(d["median"]), f(d["max"]), f(roc_auc(pos, s))])
        if where:
            chart.append((name, "negative", s))
    print("\nNegatives; AUC of all copies against each group")
    print(table(["group", "n", "min", "median", "max", "AUC"], body))

    bands = derive_bands(pos, neg)
    print(f"\nBands: low < {bands.low_below:.3f}, high > {bands.high_above:.3f}, "
          f"clean separation: {bands.clean}")
    counts = {"copies": band_counts(pos, bands), "negatives": band_counts(neg, bands)}
    for name in (*tf.TRANSFORMS,):
        counts[name] = band_counts(scores(rows, kind="positive", transform=name), bands)
    print(table(["inputs", "low", "medium", "high"],
                [[k, v["low"], v["medium"], v["high"]] for k, v in counts.items()]))

    key = [r for r in ok if r["kind"] == "positive"]
    stability = split_stability(pos, [r["source_ref"] for r in key], neg)
    print("\nSplit check (limits from half of the references/negatives, applied to the rest, "
          "200 random splits):", {k: round(v, 3) for k, v in stability.items()})
    lowest = sorted(key, key=lambda r: r["top1_score"])[:5]
    highest = sorted((r for r in ok if r["kind"] == "negative"),
                     key=lambda r: -r["top1_score"])[:5]
    print("\nLowest copies:", [(r["input_id"], r["top1_score"]) for r in lowest])
    print("Highest negatives:",
          [(r["input_id"], r["top1_title"], r["top1_score"]) for r in highest])
    wrong = [(r["input_id"], r["top1_id"], r["top1_score"]) for r in key if not r["correct"]]
    print("Copies with the wrong top-1:", wrong)
    times = [r["seconds"] for r in ok]
    print(f"\nTime per input (warm): median {statistics.median(times):.2f} s, "
          f"max {max(times):.2f} s")
    return chart, bands


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--shard", type=Path, default=SHARD)
    parser.add_argument("--extras", type=int, default=30, help="extra negatives from the shard")
    parser.add_argument("--refs", type=int, default=None, help="only the first N references")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--no-chart", action="store_true")
    args = parser.parse_args()
    if not args.shard.exists():
        sys.exit(f"{args.shard} not found: run scripts/build_audio_refs.py first (it downloads it)")

    settings = get_settings()
    refs = load_refs(settings.audio_refs_dir)
    tracks = refs.manifest.tracks
    wanted = searchable(refs.manifest)[: args.refs]
    url_to_id = {t.url: t.id for t in tracks}
    rows_meta, row_of = shard_rows(args.shard)
    extra_pool = extra_rows(rows_meta, row_of, tracks, args.seed)[: args.extras + 15]

    needed = sorted({row_of[t.fma_id] for t in tracks} | set(extra_pool))
    audio = read_audio(read_metadata(args.shard)[0], needed)
    negatives = [
        Item(t.id, "negative", "heldout" if t.role == "heldout" else "excluded_ref", "",
             "original", "FMA original MP3", audio[row_of[t.fma_id]]["bytes"])
        for t in tracks if (t.role == "heldout" or not t.verified)
    ]
    extras = []
    for row in extra_pool:
        fma_id = int(audio[row]["path"].split("_")[0])
        try:
            validate_upload(audio[row]["bytes"], settings)
        except AudioValidationError:
            continue
        extras.append(Item(f"fma-{fma_id:06d}", "negative", "extra", "", "original",
                           "FMA original MP3", audio[row]["bytes"]))
    negatives += extras[: args.extras]
    print(f"{len(wanted)} references, {len(negatives)} negatives "
          f"({sum(i.group == 'extra' for i in negatives)} extra), shard {args.shard.name}")

    out: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:  # own Chroma dir: the app's data is untouched
        client = chromadb.PersistentClient(path=tmp)
        first = next(positives(wanted[:1], audio, row_of, args.seed))
        run_item(first, refs, client, settings, url_to_id)  # warm-up: model load, collection
        items = [*positives(wanted, audio, row_of, args.seed), *negatives]
        for n, item in enumerate(items, 1):
            out.append(run_item(item, refs, client, settings, url_to_id))
            if n % 20 == 0:
                print(f"  {n} inputs", flush=True)

    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(out)
    print("raw rows:", CSV_PATH.relative_to(BACKEND.parent))
    chart, bands = report(out)
    if not args.no_chart:
        from audio_chart import draw_chart

        copies = sum(len(s) for _, kind, s in chart if kind == "positive")
        note = (f"{len(wanted)} references, {copies} copies; limits: lowest copy and "
                "highest negative. "
                "Held-out tracks are hard negatives by construction.")
        draw_chart(chart, bands, CHART_PATH, note)
        print("chart:", CHART_PATH.relative_to(BACKEND.parent))
    print(json.dumps({"seed": args.seed, "model": refs.manifest.model_revision}))


if __name__ == "__main__":
    main()
