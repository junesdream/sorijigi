"""SYNTHETIC items for the classes the licensed sources cannot give (covers, remixes, partly-AI).

Everything here is made by code from tracks that are already in the set (FMA pack tracks with
CC0 / PD / CC BY licenses, the CC BY Suno tracks), so the licenses allow it and no new audio is
downloaded. The results are NOT real covers, remixes or AI-assisted songs and every report must
say "synthetic": see docs/design/audio_eval_set.md, section 4. Each item carries its parents, the
parameters and the time ranges that come from each parent (the ground truth for offsets).

  cover    notes of a 60 s stretch re-played on another instrument (audio_set_render.py)
  remix    4 cuts of the parent in a new order: cutup | cutup_tempo (each cut stretched or
           pitch-shifted) | cutup_mix (the cut-up under another human track)
  partly_ai  a human track with Suno audio in it: section25/50/75 (that share is replaced) or
           layer_m6 (the whole Suno track under the human one at -6 dB)

Deterministic: the choice of parents and every random value come from (seed, item id); the audio
is frozen by its SHA-256 (it depends on the library versions, which each item records).
"""

import hashlib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import audio_set_io as aio
import audio_set_render as render
import numpy as np
from audio_set_schema import Manifest, Segment, SetItem, Synthetic
from audio_set_transforms import (
    FADE_S,
    RATE,
    crossfade_join,
    fit_peak,
    pitch_shift,
    time_stretch,
)

# (dev, held-out) parents per kind; the held-out share is larger, as in the rest of the set.
N_COVERS = (12, 36)
N_REMIX_PARENTS = (10, 25)
N_PARTLY_AI_HOSTS = (10, 25)
CUTS, CUT_S = 4, 12.0
CUT_TEMPO = (0.92, 1.08)
CUT_SEMITONES = (-1, 1)
MIX_DB = -6.0
PARTLY_AI_S = 60.0
SECTIONS = {"section25": 0.25, "section50": 0.50, "section75": 0.75}
SYN_DIR = "_cache/synthetic"
TOOLS = ("numpy {numpy}, scipy {scipy}, librosa {librosa}, soundfile {soundfile}, "
         "basic-pitch {basic-pitch} (ONNX), onnxruntime {onnxruntime}")


def _version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "n/a"


def _tools() -> str:
    names = ("numpy", "scipy", "librosa", "soundfile", "basic-pitch", "onnxruntime")
    return TOOLS.format_map({n: _version(n) for n in names})


def _rank(item_id: str, seed: int, salt: str) -> str:
    return hashlib.sha256(f"{seed}:{salt}:{item_id}".encode()).hexdigest()


def _ms(seconds: float) -> float:
    """A time on a whole millisecond (16 samples), so the manifest's offsets are sample-exact."""
    return round(float(seconds), 3)


def _rng(item_id: str, seed: int) -> np.random.Generator:
    return np.random.default_rng([seed, int(_rank(item_id, seed, "rng")[:12], 16)])


def pick(pool: list[SetItem], counts: tuple[int, int], seed: int, salt: str) -> list[SetItem]:
    """The first `counts` = (dev, heldout) items of the pool, in a seeded order."""
    chosen: list[SetItem] = []
    for part, n in zip(("dev", "heldout"), counts, strict=True):
        mine = sorted((i for i in pool if i.partition == part),
                      key=lambda i: _rank(i.id, seed, salt))
        chosen += mine[:n]
    return chosen


def _item(kind: str, variant: str, parents: list[SetItem], wave: np.ndarray,
          segments: list[Segment], params: dict, root: Path) -> SetItem:
    first = parents[0]
    short = {"cover": "cover", "remix": "remix", "partly_ai": "pai"}[kind]
    item_id = f"syn-{short}-{variant}-{first.id}"
    licenses = ", ".join(sorted({p.license for p in parents}))
    return SetItem(
        id=item_id, source="synthetic", role="query", partition=first.partition,
        title=f"{first.title} (synthetic {kind.replace('_', '-')}, {variant})",
        artist=first.artist, artist_id=first.artist_id, genre=first.genre,
        license=f"derived from {licenses}", license_url=first.license_url,
        page_url=first.page_url,
        attribution="SYNTHETIC, made from: " + " | ".join(p.attribution for p in parents),
        audio=aio.store_flac(wave, f"{SYN_DIR}/{item_id}.flac", root),
        synthetic=Synthetic(kind=kind, variant=variant, parents=[p.id for p in parents],
                            params=params, segments=segments, tools=_tools()))


def make_cover(model, parent: SetItem, wave: np.ndarray, n: int, seed: int,
               root: Path) -> SetItem:
    name = list(render.VARIANTS)[n % len(render.VARIANTS)]
    variant = render.VARIANTS[name]
    rng = _rng(parent.id, seed)
    spare = len(wave) / RATE - render.COVER_S
    start = _ms(rng.uniform(0.1 * spare, 0.6 * spare)) if spare > 0 else 0.0
    stretch = wave[int(start * RATE): int((start + render.COVER_S) * RATE)]
    notes = render.transcribe(model, stretch, root / SYN_DIR / "_tmp")
    out = render.render(notes, variant)
    seg = Segment(parent=parent.id, query_start_s=0.0, parent_start_s=round(start, 3),
                  length_s=round(len(out) / RATE, 2), time_scale=round(1 / variant.tempo, 4))
    params = {"instrument": variant.instrument, "semitones": variant.semitones,
              "tempo": variant.tempo, "notes": len(notes)}
    return _item("cover", name, [parent], out, [seg], params, root)


def _cuts(wave: np.ndarray, rng: np.random.Generator) -> list[tuple[float, np.ndarray]]:
    """CUTS pieces of CUT_S, one from each quarter of the parent, in a random order."""
    quarter = len(wave) / RATE / CUTS
    starts = [_ms(q * quarter + rng.uniform(0, max(quarter - CUT_S, 0))) for q in range(CUTS)]
    order = rng.permutation(CUTS)
    return [(starts[q], wave[int(starts[q] * RATE): int((starts[q] + CUT_S) * RATE)])
            for q in order]


def make_remixes(parent: SetItem, wave: np.ndarray, host_item: SetItem, host: np.ndarray,
                 seed: int, root: Path) -> list[SetItem]:
    out: list[SetItem] = []
    for variant in ("cutup", "cutup_tempo", "cutup_mix"):
        rng = _rng(f"{parent.id}:{variant}", seed)
        cuts = _cuts(wave, rng)
        scales = []
        if variant == "cutup_tempo":
            for k, (_, piece) in enumerate(cuts):
                factor = CUT_TEMPO[k % 2]
                semis = CUT_SEMITONES[(k // 2) % 2]
                piece = pitch_shift(time_stretch(piece, factor), RATE, semis)
                cuts[k] = (cuts[k][0], piece)
                scales.append((1 / factor, semis))
        else:
            scales = [(1.0, 0)] * len(cuts)
        joined, begins = crossfade_join([c[1] for c in cuts], RATE)
        segments = [Segment(parent=parent.id, query_start_s=round(b / RATE, 3),
                            parent_start_s=round(c[0], 3), length_s=round(len(c[1]) / RATE, 3),
                            time_scale=round(s[0], 4))
                    for b, c, s in zip(begins, cuts, scales, strict=True)]
        params: dict = {"cuts": CUTS, "cut_s": CUT_S}
        parents = [parent]
        if variant == "cutup_mix":  # the other human track at full level, the cut-up under it
            under = np.resize(host, len(joined))  # the first seconds of the host
            joined = fit_peak(under + 10 ** (MIX_DB / 20) * joined)
            params |= {"parent_db": MIX_DB, "host": host_item.id}
            parents = [parent, host_item]
        if variant == "cutup_tempo":
            params |= {"tempo": "0.92/1.08", "semitones": "-1/+1"}
        out.append(_item("remix", variant, parents, joined, segments, params, root))
    return out


def _rms_normalize(wave: np.ndarray, dbfs: float = -20.0) -> np.ndarray:
    rms = float(np.sqrt(np.mean(wave**2))) or 1.0
    return (wave * 10 ** (dbfs / 20) / rms).astype(np.float32)


def make_partly_ai(host: SetItem, human: np.ndarray, ai: SetItem, ai_wave: np.ndarray,
                   seed: int, root: Path) -> list[SetItem]:
    """The human track with Suno audio mixed in. Both are brought to the same loudness first."""
    n = int(PARTLY_AI_S * RATE)
    rng = _rng(host.id, seed)
    h0 = _ms(rng.uniform(0, max(len(human) - n, 0) / RATE))
    a0 = _ms(rng.uniform(0.1, 0.5) * max(len(ai_wave) - n, 0) / RATE)
    h = _rms_normalize(human[int(h0 * RATE): int(h0 * RATE) + n])
    a = _rms_normalize(ai_wave[int(a0 * RATE): int(a0 * RATE) + n])
    n = min(len(h), len(a))
    h, a = h[:n], a[:n]
    out: list[SetItem] = []
    for variant, share in SECTIONS.items():
        length = int(share * n)
        s = int(rng.uniform(0, n - length)) // 16 * 16  # on a whole millisecond
        fade = np.linspace(0, 1, int(FADE_S * RATE), dtype=np.float32)
        weight = np.ones(length, dtype=np.float32)  # 1 where the AI audio is heard
        weight[: len(fade)], weight[-len(fade):] = fade, fade[::-1]
        mixed = h.copy()
        mixed[s: s + length] = h[s: s + length] * (1 - weight) + a[s: s + length] * weight
        segments = [Segment(parent=ai.id, query_start_s=round(s / RATE, 3),
                            parent_start_s=round(a0 + s / RATE, 3),
                            length_s=round(length / RATE, 3)),
                    Segment(parent=host.id, query_start_s=0.0, parent_start_s=round(h0, 3),
                            length_s=round(s / RATE, 3)),
                    Segment(parent=host.id, query_start_s=round((s + length) / RATE, 3),
                            parent_start_s=round(h0 + (s + length) / RATE, 3),
                            length_s=round((n - s - length) / RATE, 3))]
        out.append(_item("partly_ai", variant, [host, ai], fit_peak(mixed), segments,
                         {"ai_share": share, "mode": "replace", "ai_tool": ai.ai_tool or ""},
                         root))
    layered = fit_peak(h + 10 ** (MIX_DB / 20) * a)
    whole = [Segment(parent=host.id, query_start_s=0.0, parent_start_s=round(h0, 3),
                     length_s=round(n / RATE, 3)),
             Segment(parent=ai.id, query_start_s=0.0, parent_start_s=round(a0, 3),
                     length_s=round(n / RATE, 3))]
    out.append(_item("partly_ai", "layer_m6", [host, ai], layered, whole,
                     {"ai_share": 1.0, "mode": "layer", "ai_db": MIX_DB,
                      "ai_tool": ai.ai_tool or ""}, root))
    return out


def add_synthetic(manifest: Manifest, seed: int, root: Path = aio.OUT) -> list[SetItem]:
    """The synthetic items for `manifest` (which holds none yet). Needs the `audio-synth` extra."""
    real = [i for i in manifest.items if i.source != "synthetic"]
    refs = [i for i in real if i.source == "fma" and i.role == "reference"
            and (i.audio.duration_s or 0) >= 90]
    queries = [i for i in real if i.source == "fma" and i.role == "query"
               and (i.audio.duration_s or 0) >= PARTLY_AI_S + 5]
    suno = [i for i in real if i.is_ai and (i.audio.duration_s or 0) >= PARTLY_AI_S + 5]
    covers = pick(refs, N_COVERS, seed, "cover")
    remix_parents = pick(refs, N_REMIX_PARENTS, seed, "remix")
    hosts = pick(queries, N_PARTLY_AI_HOSTS, seed, "partly_ai_host")
    mix_hosts = pick(queries, (N_REMIX_PARENTS[0], N_REMIX_PARENTS[1]), seed, "remix_host")
    wanted = {i.id for i in [*covers, *remix_parents, *hosts, *mix_hosts, *suno]}
    reader = aio.Reader(manifest, wanted, root)
    model = render.load_model()
    items: list[SetItem] = []
    for n, parent in enumerate(covers):
        items.append(make_cover(model, parent, reader.wave(parent.id), n, seed, root))
        print(f"  cover {n + 1}/{len(covers)}", end="\r", flush=True)
    by_part = {p: [s for s in suno if s.partition == p] for p in ("dev", "heldout")}
    for n, parent in enumerate(remix_parents):
        other = next(h for h in mix_hosts[n:] + mix_hosts
                     if h.partition == parent.partition and h.artist_id != parent.artist_id)
        items += make_remixes(parent, reader.wave(parent.id), other, reader.wave(other.id),
                              seed, root)
        print(f"  remix {n + 1}/{len(remix_parents)}", end="\r", flush=True)
    for n, host in enumerate(hosts):
        pool = by_part[host.partition]
        ai = pool[int(_rank(host.id, seed, "ai"), 16) % len(pool)]
        items += make_partly_ai(host, reader.wave(host.id), ai, reader.wave(ai.id), seed, root)
        print(f"  partly-AI {n + 1}/{len(hosts)}", end="\r", flush=True)
    print()
    return items
