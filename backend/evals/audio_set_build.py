"""Build the Part 2 audio eval set from sources with a per-track license (build step 0/1).

Run from backend/ (network and disk only: no model, no inference; about 10 minutes, 3 GB):
  uv sync --extra audio-build
  uv run python evals/audio_set_build.py [--shards 0 5 10] [--no-suno]
  (--acappella N --remix N add ccMixter pairs, but ccMixter refuses the downloads: see
  audio_set_ccmixter.py)
  (the synthetic items need `--extra audio-synth` and `uv pip install --no-deps
  basic-pitch==0.4.0`; `--synthetic-only` makes just those again, `--no-synthetic` skips them)
then freeze it:  uv run python evals/audio_set_freeze.py freeze

Writes data/audio_eval/{manifest.json,cases.csv,bars.json} (committed) and downloads into the
git-ignored data/audio_refs/_cache (FMA shards) and data/audio_eval/_cache (ccMixter, Suno).
The audio itself is never committed. See docs/design/audio_eval_set.md for the sources.
"""

import argparse
import csv
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import httpx

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import audio_set_bars as bars  # noqa: E402
import audio_set_cases as cases  # noqa: E402
import audio_set_ccmixter as ccm  # noqa: E402
import audio_set_fma as fma  # noqa: E402
import audio_set_suno as suno  # noqa: E402
import audio_set_synthetic as synthetic  # noqa: E402
from audio_set_schema import CASE_FIELDS, Manifest, Relation, SetItem  # noqa: E402

OUT = HERE.parent / "data/audio_eval"
CACHE = OUT / "_cache"
SHARDS = HERE.parent / "data/audio_refs/_cache/data"


def fma_items(shard_numbers: list[int], seed: int) -> tuple[list[SetItem], dict]:
    shards = [SHARDS / fma.SHARD_NAME.format(n) for n in shard_numbers]
    cands, stats = fma.candidates(shards, CACHE / "fma_metadata.zip")
    picked = fma.assign(cands, seed)
    items: list[SetItem] = []
    for shard in shards:
        mine = [(c, role) for c, role in picked if c.shard == shard.name]
        facts = fma.audio_facts(shard, {c.path: c.row for c, _ in mine})
        for c, role in mine:
            audio = facts[c.path]
            if audio.duration_s is None or audio.bytes > fma.MAX_BYTES:
                stats["unreadable or over 15 MB"] = stats.get("unreadable or over 15 MB", 0) + 1
                continue
            items.append(fma.to_item(c, role, audio, seed))
        print(f"  {shard.name}: {len(mine)} items", flush=True)
    return items, stats


def ccmixter_items(want_a: int, want_r: int, seed: int) -> tuple[list[SetItem], list[Relation]]:
    items: dict[str, SetItem] = {}
    relations: list[Relation] = []
    cache = CACHE / "ccmixter"
    with httpx.Client(headers=ccm.HEADERS) as client:
        for kind, parent, child, url in ccm.find_pairs(client, want_a, want_r, seed):
            try:
                files = [ccm.download(client, u, cache) for u in (parent, child)]
            except PermissionError as exc:
                print(f"  stopped: {exc}")
                break
            if None in files:
                continue
            p = ccm.to_item(parent, "reference", files[0], OUT, seed)
            c = ccm.to_item(child, "query", files[1], OUT, seed)
            if p is None or c is None or c.id in items or p.id in items:
                continue
            items[p.id], items[c.id] = p, c
            relations.append(ccm.relation(kind, p, c, url))
        print(f"  {len(relations)} pairs", flush=True)
    return list(items.values()), relations


def suno_items(seed: int) -> list[SetItem]:
    out = []
    cache = CACHE / "suno"
    with httpx.Client(headers=ccm.HEADERS) as client:
        rows, hashes = suno.index(client)
        for row in suno.pick(rows, seed):
            path = suno.download(client, row, hashes.get(row["file_name"], ""), cache)
            item = suno.to_item(row, path, OUT, seed) if path else None
            if item:
                out.append(item)
        print(f"  {len(out)} tracks", flush=True)
    return out


def summary(manifest: Manifest, case_list: list, stats: dict) -> None:
    items = manifest.items
    print("\nfma drop reasons:", stats)
    print("items by source/role/partition:")
    for key, n in sorted(Counter((i.source, i.role, i.partition) for i in items).items()):
        print("  ", *key, n)
    print("licenses:", dict(Counter(i.license for i in items)))
    print("artists:", len({i.artist_id for i in items}), "| relations:",
          dict(Counter(r.kind for r in manifest.relations)))
    print("genres of FMA queries:",
          dict(Counter(i.genre for i in items if i.source == "fma" and i.role == "query")
               .most_common(8)))
    print("cases by kind/partition:")
    for key, n in sorted(Counter((c.kind, c.partition) for c in case_list).items()):
        print("  ", *key, n)
    print("total audio:", round(sum(i.audio.bytes for i in items) / 1e9, 2), "GB in",
          len(items), "items")


def write_outputs(manifest: Manifest, case_list: list) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "manifest.json").write_text(manifest.model_dump_json(indent=1) + "\n", encoding="utf-8")
    with (OUT / "cases.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, CASE_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(c.row() for c in case_list)
    (OUT / "bars.json").write_text(
        "[\n" + ",\n".join(b.model_dump_json() for b in bars.BARS) + "\n]\n", encoding="utf-8")


def add_synthetic(manifest: Manifest) -> Manifest:
    """The manifest with its synthetic items made again (needs the `audio-synth` extra)."""
    real = [i for i in manifest.items if i.source != "synthetic"]
    base = manifest.model_copy(update={"items": real})
    made = synthetic.add_synthetic(base, manifest.seed)
    sources = {**manifest.sources, "synthetic": {
        "made_by": "evals/audio_set_synthetic.py from the licensed items of this set",
        "kinds": "cover (Basic Pitch notes re-played on other instruments), remix (cut-ups of a "
                 "reference), partly_ai (Suno audio mixed into a human track)",
        "note": "SYNTHETIC: not real covers, remixes or AI-assisted songs; every report says so"}}
    return Manifest(created=manifest.created, seed=manifest.seed, items=[*real, *made],
                    relations=manifest.relations, sources=sources)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--shards", type=int, nargs="+", default=[0, 5, 10])
    parser.add_argument("--acappella", type=int, default=0, help="ccMixter: see its docstring")
    parser.add_argument("--remix", type=int, default=0)
    parser.add_argument("--no-suno", action="store_true", help="skip the AI side (stage F)")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--no-synthetic", action="store_true",
                        help="skip covers, remixes and partly-AI tracks (needs `audio-synth`)")
    parser.add_argument("--synthetic-only", action="store_true",
                        help="keep the real items of manifest.json, make the synthetic ones again")
    args = parser.parse_args()
    if args.synthetic_only:
        old = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
        manifest = add_synthetic(old)
        case_list = cases.build_cases(manifest, manifest.seed)
        write_outputs(manifest, case_list)
        summary(manifest, case_list, {})
        return

    print("FMA commercial pack ...")
    items, stats = fma_items(args.shards, args.seed)
    ccm_list, relations = [], []
    if args.acappella or args.remix:
        print("ccMixter pairs ...")
        ccm_list, relations = ccmixter_items(args.acappella, args.remix, args.seed)
    print("Suno CC BY tracks ...")
    ai = [] if args.no_suno else suno_items(args.seed)
    manifest = Manifest(
        created=date.today(), seed=args.seed, items=[*items, *ccm_list, *ai], relations=relations,
        sources={
            "fma": {"dataset": fma.PACK_REPO, "revision": fma.PACK_REVISION,
                    "shards": " ".join(map(str, args.shards)),
                    "license": "per-track label of the pack (CC0, PD, CC-BY only), checked "
                               "against FMA's own license text for the track; metadata: "
                               "fma_metadata.zip, CC BY 4.0"},
            **({"ccmixter": {"api": ccm.API, "retrieved": str(date.today()),
                             "license": "CC BY and CC0 uploads only; links from the API fields "
                                        "`sources` and `remixes`; files checked against "
                                        "ccMixter's SHA-1"}} if ccm_list else {}),
            "suno_cc": {"dataset": suno.REPO, "revision": suno.REVISION,
                        "license": "CC BY 4.0, made by the dataset author on a Suno Pro plan; "
                                   "the card names V5.5, the index lists v2 to v5.5 (the index "
                                   "is used). One creator: tracks are split by track, not artist"},
        },
    )
    if not args.no_synthetic:
        print("Synthetic covers, remixes, partly-AI tracks ...")
        manifest = add_synthetic(manifest)
    case_list = cases.build_cases(manifest, args.seed)
    write_outputs(manifest, case_list)
    summary(manifest, case_list, stats)


if __name__ == "__main__":
    main()
