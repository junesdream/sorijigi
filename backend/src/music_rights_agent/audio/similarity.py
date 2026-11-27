"""Centered cosine similarity and top-k matches. Pure numpy: no torch, no model.

Raw cosine between CLAP embeddings of music is dominated by a direction every song shares.
Subtracting the mean embedding of the reference set removes it (docs/evaluation/audio_spike.md).
"""

import numpy as np


def l2_normalize(x: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(norm == 0, 1.0, norm)


def reference_mean(embeddings: np.ndarray) -> np.ndarray:
    return embeddings.mean(axis=0)


def center(x: np.ndarray, mean: np.ndarray) -> np.ndarray:
    """Subtract the reference mean and normalize again: cosine of the result = centered cosine."""
    return l2_normalize(x - mean)


def centered_scores(query: np.ndarray, references: np.ndarray, mean: np.ndarray) -> np.ndarray:
    """Centered cosine of one query vector to every reference row."""
    return center(references, mean) @ center(query, mean)


def top_k(
    query: np.ndarray, references: np.ndarray, mean: np.ndarray, k: int = 3
) -> list[tuple[int, float]]:
    """(row index, score) of the k most similar references, best first."""
    scores = centered_scores(query, references, mean)
    order = np.argsort(-scores, kind="stable")[:k]
    return [(int(i), float(scores[i])) for i in order]
