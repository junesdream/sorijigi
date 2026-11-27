"""Centered cosine and top-k with fake vectors (numpy only)."""

import numpy as np
import pytest

from music_rights_agent.audio.similarity import (
    center,
    centered_scores,
    l2_normalize,
    reference_mean,
    top_k,
)

RNG = np.random.default_rng(0)


def fake_refs(count: int = 6, dim: int = 16, shared: float = 5.0) -> np.ndarray:
    """Unit vectors that all share one strong direction (like raw CLAP embeddings of music)."""
    common = np.ones(dim)
    return l2_normalize(shared * common + RNG.normal(size=(count, dim)))


def test_raw_cosine_is_dominated_by_the_shared_direction_and_centering_removes_it() -> None:
    refs = fake_refs()
    mean = reference_mean(refs)

    raw = refs @ refs.T
    centered = center(refs, mean) @ center(refs, mean).T
    off_diagonal = ~np.eye(len(refs), dtype=bool)

    assert raw[off_diagonal].mean() > 0.9
    assert centered[off_diagonal].mean() < 0.1  # no longer all "similar"
    assert np.allclose(np.diag(centered), 1.0)


def test_top_k_returns_the_query_itself_first_and_is_sorted() -> None:
    refs = fake_refs()
    mean = reference_mean(refs)

    matches = top_k(refs[2], refs, mean, k=3)

    assert [index for index, _ in matches][0] == 2
    assert matches[0][1] == pytest.approx(1.0)
    scores = [score for _, score in matches]
    assert scores == sorted(scores, reverse=True) and len(matches) == 3


def test_top_k_with_k_larger_than_the_references_returns_all() -> None:
    refs = fake_refs(count=4)

    assert len(top_k(refs[0], refs, reference_mean(refs), k=10)) == 4


def test_a_slightly_altered_copy_still_matches_its_original_best() -> None:
    refs = fake_refs(count=8)
    mean = reference_mean(refs)
    altered = l2_normalize(refs[5] + 0.1 * RNG.normal(size=refs.shape[1]))

    (best, score), (_, runner_up) = top_k(altered, refs, mean, k=2)

    assert best == 5 and score > runner_up


def test_scores_are_in_range_and_a_zero_vector_does_not_crash() -> None:
    refs = fake_refs()
    mean = reference_mean(refs)

    scores = centered_scores(RNG.normal(size=refs.shape[1]), refs, mean)
    assert np.all(np.abs(scores) <= 1.0 + 1e-6)
    assert np.all(np.isfinite(l2_normalize(np.zeros(4))))
    assert np.all(np.isfinite(centered_scores(mean, refs, mean)))  # query == mean -> zero vector
