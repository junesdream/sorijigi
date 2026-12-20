"""Protocol helpers shared by the stage evaluations: the artist bootstrap and the held-out guard.

The held-out partition of the audio eval set may be run once per stage, and only while the freeze
verifies (docs/design/audio_eval_set.md). The result file of a stage lives in
`data/audio_eval/heldout_runs/<stage>.json`; its existence is what makes a second run refuse.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import audio_set_freeze as freeze
import numpy as np

OUT = Path(__file__).parent.parent / "data/audio_eval"
BOOTSTRAPS = 2000


def interval(flags: list[tuple[str, bool]], rng: np.random.Generator) -> tuple[float, float]:
    """95 % bootstrap interval of a rate, resampling artists (the unit that matters)."""
    by_artist: dict[str, list[bool]] = defaultdict(list)
    for artist, hit in flags:
        by_artist[artist].append(hit)
    groups = list(by_artist.values())
    rates = []
    for _ in range(BOOTSTRAPS):
        chosen = [groups[i] for i in rng.integers(0, len(groups), len(groups))]
        pooled = [h for g in chosen for h in g]
        rates.append(sum(pooled) / len(pooled))
    return float(np.percentile(rates, 2.5)), float(np.percentile(rates, 97.5))


def heldout_result(stage: str) -> Path:
    return OUT / f"heldout_runs/{stage}.json"


def refuse_heldout_unless_allowed(partition: str, stage: str) -> None:
    if partition != "heldout":
        return
    old = json.loads(freeze.FREEZE.read_text(encoding="utf-8"))
    now = freeze.describe()
    if any(old[k] != now[k] for k in ("files", "code", "audio_digest", "items", "cases", "seed")):
        sys.exit("refused: the freeze does not verify (run audio_set_freeze.py verify --audio)")
    if heldout_result(stage).exists():
        sys.exit(f"refused: the held-out partition was already run for stage {stage}")
