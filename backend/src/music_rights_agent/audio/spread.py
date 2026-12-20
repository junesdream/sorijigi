"""Scores read against the other references: how far above the crowd is the best one?

Used by stages D and E (audio/cover.py, audio/melody.py): a raw alignment score depends on the
length of the query and of the reference and on how static the music is, so a score means
something only next to what the other references score for the same query.
"""

import numpy as np


def spread(scores: dict[str, float]) -> dict[str, float]:
    """Each score in robust standard deviations (1.4826 x the median absolute deviation) above
    the median of all of them."""
    values = np.array(list(scores.values()))
    median = float(np.median(values))
    scale = float(np.median(np.abs(values - median))) * 1.4826 + 1e-3
    return {k: (v - median) / scale for k, v in scores.items()}
