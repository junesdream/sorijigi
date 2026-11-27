"""Chart for evals/audio_eval.py: top-1 score of every input, one row per group, with the bands.

Needs matplotlib (`uv sync --extra audio-eval`); imported only when a chart is requested.
Colors: categorical slots 1 and 2 of the dataviz palette (checked for color-blind separation);
the two kinds also differ in marker shape, and every row is labeled, so color is never the only cue.
"""

from pathlib import Path

import numpy as np
from audio_metrics import Bands

POSITIVE, NEGATIVE = "#257de0", "#f47230"
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"


def draw_chart(
    rows: list[tuple[str, str, np.ndarray]], bands: Bands, path: Path, note: str
) -> None:
    """rows: (label, kind "positive" | "negative", scores), drawn top to bottom."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rng = np.random.default_rng(0)
    fig, ax = plt.subplots(figsize=(9, 0.55 * len(rows) + 2.2), dpi=150)
    lows = [float(s.min()) for _, _, s in rows if len(s)]
    highs = [float(s.max()) for _, _, s in rows if len(s)]
    left, right = min(lows) - 0.05, max(highs) + 0.05
    ax.axvspan(left, bands.low_below, color=GRID, alpha=0.55, lw=0)
    ax.axvspan(bands.high_above, right, color=GRID, alpha=0.55, lw=0)
    for x in {bands.low_below, bands.high_above}:
        ax.axvline(x, color=MUTED, lw=1, ls=(0, (4, 3)))
    for y, (_label, kind, scores) in enumerate(rows):
        color, marker = (POSITIVE, "o") if kind == "positive" else (NEGATIVE, "D")
        jitter = rng.uniform(-0.22, 0.22, len(scores))
        ax.scatter(scores, y + jitter, s=26, marker=marker, color=color, alpha=0.85,
                   edgecolors="white", linewidths=0.6, zorder=3)
    ax.set_yticks(range(len(rows)), [f"{label} (n={len(s)})" for label, _, s in rows])
    ax.set_ylim(len(rows) - 0.5, -1.1)  # top to bottom; room above for the band names
    ax.set_xlim(left, right)
    ax.set_xlabel("Top-1 score (centered cosine to the most similar reference)", color=MUTED)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK, length=0)
    top = -0.95
    ax.text(left + 0.005, top, "low", ha="left", va="center", color=MUTED, fontsize=9)
    ax.text((bands.low_below + bands.high_above) / 2, top, "medium", ha="center", va="center",
            color=MUTED, fontsize=9)
    ax.text(right - 0.005, top, "high", ha="right", va="center", color=MUTED, fontsize=9)
    ax.set_title("Altered copies (blue) vs. tracks not in the collection (orange)",
                 loc="left", color=INK, fontsize=11, pad=10)
    fig.text(0.01, 0.01, note, color=MUTED, fontsize=7.5, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
