"""Spike: audfprint against dejavu on the DEV partition of the audio eval set (not the app).

Both are landmark ("Shazam-style") fingerprinters. The same dev collection (references and
distractors) is indexed, the same queries are asked (copies, mixes, splices, synthetic covers and
remixes, negatives), and each library is scored the same way: the true-positive rate at <= 1 %
false alarms on the dev negatives, how many hits give the time offset within 1 s, speed, index
size and peak RAM. Never run on the held-out partition.

    git clone https://github.com/dpwe/audfprint ; git clone https://github.com/worldveil/dejavu
    (checked out at the commits in docs/evaluation/audio_landmark_spike.md)
    uv sync --extra audio --extra audio-build        # plus: uv pip install psutil docopt joblib
    uv run python scripts/spike_landmark.py --lib audfprint --repo /path/to/audfprint
    uv run python scripts/spike_landmark.py --lib dejavu --repo /path/to/dejavu

dejavu needs MySQL or PostgreSQL and its pinned requirements (numpy 1.17, PyAudio) do not install
on Python 3.12, so here its own `fingerprint()` is run (two lines of shim: the package __init__ is
skipped because it imports the database drivers) and its SQL vote is replaced by the same count in
numpy: for each reference, the number of hash matches per time difference, best one wins.
audfprint's own Analyzer, HashTable and Matcher are used as they are, without its ffmpeg reader.
"""

import argparse
import csv
import importlib.util
import json
import math
import platform
import resource
import sys
import time
import types
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "evals"))

import audio_set_io as aio  # noqa: E402
import audio_set_query as aq  # noqa: E402
from audio_set_schema import Case, Manifest  # noqa: E402
from audio_set_transforms import RATE, resample  # noqa: E402

OUT = HERE.parent / "data/audio_eval"
KINDS = ("exact_copy", "altered_copy", "mixed", "splice", "cover_synth", "remix_synth",
         "negative")
COPY_REFERENCES = 10  # references whose copies are asked (all dev references are indexed)
MAX_NEGATIVES = 100
OFFSET_TOLERANCE_S = 1.0


def peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS, KB on Linux
    return peak / 1024**2 if platform.system() == "Darwin" else peak / 1024


class Audfprint:
    """audfprint as a library: peaks -> landmarks -> hashes, a HashTable, a Matcher."""

    name = "audfprint"
    SR = 11_025
    FRAME_S = 256 / 11_025  # N_HOP / sample rate

    def __init__(self, repo: Path, density: float = 20.0) -> None:
        sys.path.insert(0, str(repo))
        import audfprint_analyze as analyze
        import audfprint_match as match
        import hash_table

        self.analyze = analyze
        self.analyzer = analyze.Analyzer(density=density)
        # 15 time bits: tracks up to 760 s (the default 14 aliases after 380 s); 2^18 buckets
        self.table = hash_table.HashTable(hashbits=18, depth=100, maxtime=2**15)
        self.matcher = match.Matcher()
        self.matcher.threshcount = 1  # every count is kept; the bar is applied by the harness

    def hashes(self, wave: np.ndarray):
        low = resample(wave, RATE, self.SR)
        landmarks = self.analyzer.peaks2landmarks(self.analyzer.find_peaks(low, self.SR))
        return self.analyze.landmarks2hashes(landmarks)

    def add(self, name: str, hashes) -> None:
        self.table.store(name, hashes)

    def query(self, hashes) -> tuple[str, int, float]:
        found = self.matcher.match_hashes(self.table, hashes) if len(hashes) else []
        if len(found) == 0:
            return "", 0, 0.0
        best = found[0]
        return self.table.names[int(best[0])], int(best[1]), int(best[2]) * self.FRAME_S

    def index_bytes(self) -> int:
        return int(self.table.table.nbytes + self.table.counts.nbytes)


class Dejavu:
    """dejavu's fingerprint() with defaults, and an in-memory vote like its SQL one."""

    name = "dejavu"
    SR = 44_100  # dejavu decodes everything to its DEFAULT_FS
    FRAME_S = 4096 * 0.5 / 44_100

    def __init__(self, repo: Path) -> None:
        pkg = types.ModuleType("dejavu")
        pkg.__path__ = []  # the real __init__ imports mysql and postgres drivers
        sys.modules["dejavu"] = pkg
        for dotted, rel in (("dejavu.config", None),
                            ("dejavu.config.settings", "dejavu/config/settings.py"),
                            ("dejavu.logic", None),
                            ("dejavu.logic.fingerprint", "dejavu/logic/fingerprint.py")):
            if rel is None:
                module = types.ModuleType(dotted)
                module.__path__ = []
            else:
                spec = importlib.util.spec_from_file_location(dotted, repo / rel)
                module = importlib.util.module_from_spec(spec)
                sys.modules[dotted] = module
                spec.loader.exec_module(module)
            sys.modules[dotted] = module
        self.fingerprint = sys.modules["dejavu.logic.fingerprint"].fingerprint
        self.names: list[str] = []
        self.parts: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        self.sorted: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None

    def hashes(self, wave: np.ndarray):
        # dejavu decodes to 16-bit integers; its amplitude floor (amp_min 10 dB) assumes that scale
        found = self.fingerprint(resample(wave, RATE, self.SR) * 32768.0, Fs=self.SR)
        if not found:
            return (np.zeros(0, np.uint64), np.zeros(0, np.int64))
        keys = np.array([int(h[:16], 16) for h, _ in found], dtype=np.uint64)  # 64 of its 80 bits
        return keys, np.array([t for _, t in found], dtype=np.int64)

    def add(self, name: str, hashes) -> None:
        keys, times = hashes
        self.names.append(name)
        self.parts.append((keys, np.full(len(keys), len(self.names) - 1, np.int32), times))
        self.sorted = None

    def _index(self):
        if self.sorted is None:
            keys, songs, times = (np.concatenate(c) for c in zip(*self.parts, strict=True))
            order = np.argsort(keys, kind="stable")
            self.sorted = (keys[order], songs[order], times[order])
        return self.sorted

    def query(self, hashes) -> tuple[str, int, float]:
        keys, songs, times = self._index()
        q_keys, q_times = hashes
        if len(q_keys) == 0:
            return "", 0, 0.0
        lo = np.searchsorted(keys, q_keys, side="left")
        hi = np.searchsorted(keys, q_keys, side="right")
        counts = hi - lo
        rows = np.repeat(np.arange(len(q_keys)), counts)
        hits = np.concatenate([np.arange(a, b) for a, b in zip(lo, hi, strict=True) if b > a]
                              or [np.zeros(0, np.int64)])
        if len(hits) == 0:
            return "", 0, 0.0
        diff = times[hits] - q_times[rows]
        combined = songs[hits].astype(np.int64) * 2**32 + (diff + 2**31)
        values, votes = np.unique(combined, return_counts=True)
        best = int(np.argmax(votes))
        song, offset = int(values[best] // 2**32), int(values[best] % 2**32) - 2**31
        return self.names[song], int(votes[best]), offset * self.FRAME_S

    def index_bytes(self) -> int:
        return sum(a.nbytes for part in self.parts for a in part)


def chosen_cases(cases: list[Case], manifest: Manifest) -> list[Case]:
    dev = [c for c in cases if c.partition == "dev" and c.kind in KINDS]
    refs = sorted({c.expected for c in dev if c.kind == "exact_copy"})[:COPY_REFERENCES]
    keep = [c for c in dev if c.kind in ("exact_copy", "altered_copy", "mixed", "splice")
            and c.expected in refs]
    keep += [c for c in dev if c.kind in ("cover_synth", "remix_synth")]
    negatives = sorted((c for c in dev if c.kind == "negative"), key=lambda c: c.case_id)
    keep += negatives[:MAX_NEGATIVES]
    return keep


def offset_ok(found_s: float, spans) -> bool | None:
    """Is the offset (reference time minus query time) one of the true ones? None: not defined."""
    steady = [s for s in spans if s.time_scale == 1.0]
    if not steady:
        return None
    return any(abs(found_s - (s.parent_start_s - s.query_start_s)) <= OFFSET_TOLERANCE_S
               for s in steady)


def threshold_at(negative_scores: list[int], false_alarm: float = 0.01) -> int:
    """The lowest score that at most `false_alarm` of the negatives reach."""
    ranked = sorted(negative_scores, reverse=True)
    allowed = int(math.floor(false_alarm * len(ranked)))
    return (ranked[allowed] + 1) if len(ranked) > allowed else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lib", choices=["audfprint", "dejavu"], required=True)
    parser.add_argument("--repo", type=Path, required=True)
    args = parser.parse_args()

    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**row) for row in csv.DictReader(handle)]
    wanted_cases = chosen_cases(cases, manifest)
    collection = [i for i in manifest.items if i.partition == "dev" and i.in_collection
                  and i.source == "fma"]
    reader = aio.Reader(manifest, {i.id for i in collection} | aq.wanted_ids(wanted_cases))
    lib = Audfprint(args.repo) if args.lib == "audfprint" else Dejavu(args.repo)

    t0, seconds, n_hashes, per_track = time.time(), 0.0, 0, []
    for item in collection:
        wave = reader.wave(item.id)
        t = time.time()
        hashes = lib.hashes(wave)
        per_track.append(time.time() - t)
        lib.add(item.id, hashes)
        seconds += len(wave) / RATE
        n_hashes += len(hashes[0]) if isinstance(hashes, tuple) else len(hashes)
    index_s = time.time() - t0
    print(f"{lib.name}: indexed {len(collection)} tracks, {seconds / 60:.0f} min of audio, "
          f"{n_hashes} hashes in {index_s:.0f} s", flush=True)

    rows, query_times = [], []
    for n, case in enumerate(wanted_cases):
        applied = aq.query_audio(case, reader, manifest.seed)
        t = time.time()
        found, score, offset_s = lib.query(lib.hashes(applied.wave))
        query_times.append(time.time() - t)
        rows.append({"case": case.case_id, "kind": case.kind, "transform": case.transform,
                     "expected": case.expected, "found": found, "score": score,
                     "offset_ok": offset_ok(offset_s, aq.truth(case, applied, manifest)),
                     "seconds": round(len(applied.wave) / RATE, 1)})
        if n % 50 == 0:
            print(f"  {n}/{len(wanted_cases)}", flush=True)

    negatives = [r["score"] for r in rows if r["kind"] == "negative"]
    result = {"lib": lib.name, "dev_collection": len(collection), "index_s": round(index_s, 1),
              "fingerprint_s_per_track_median": round(float(np.median(per_track)), 2),
              "audio_minutes": round(seconds / 60, 1), "hashes": n_hashes,
              "hashes_per_audio_second": round(n_hashes / seconds, 1),
              "index_mb": round(lib.index_bytes() / 1e6, 1),
              "query_s_median": round(float(np.median(query_times)), 2),
              "peak_rss_mb": round(peak_rss_mb()), "negatives": len(negatives),
              "negative_scores_max": max(negatives), "rows": rows}
    result["threshold_1pct"] = threshold_at(negatives)
    t = result["threshold_1pct"]
    table: dict[str, dict] = defaultdict(lambda: {"n": 0, "hit": 0, "wrong": 0, "offset": [0, 0]})
    for r in rows:
        if r["kind"] == "negative":
            continue
        cell = table[f"{r['kind']}:{r['transform'] or '-'}" if r["kind"] != "altered_copy"
                     else f"altered_copy:{r['transform']}"]
        cell["n"] += 1
        if r["score"] >= t and r["found"] == r["expected"]:
            cell["hit"] += 1
            if r["offset_ok"] is not None:
                cell["offset"][1] += 1
                cell["offset"][0] += bool(r["offset_ok"])
        elif r["score"] >= t:
            cell["wrong"] += 1
    result["classes"] = table
    (OUT / "_cache").mkdir(exist_ok=True)
    path = OUT / "_cache" / f"spike_landmark_{lib.name}.json"
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"threshold for <= 1 % false alarms: score >= {t} (largest negative score "
          f"{max(negatives)} of {len(negatives)})")
    for key, c in sorted(table.items()):
        off = f"{c['offset'][0]}/{c['offset'][1]}" if c["offset"][1] else "-"
        print(f"  {key:34s} {c['hit']:3d}/{c['n']:<3d} wrong id {c['wrong']}  offsets {off}")
    print({k: v for k, v in result.items() if k not in ("rows", "classes")})
    print("written:", path)


if __name__ == "__main__":
    main()
