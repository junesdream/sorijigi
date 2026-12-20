"""The audio a stage is asked about for one case, and where its stretches really come from.

`query_audio(case, ...)` is what every stage evaluation sends through the stage: the untouched
item for a case without a transform, the named transform of audio_set_transforms.py otherwise.
The random values of a transform come from (seed, case id), so the same case always gives the
same audio. `truth(...)` returns the ground truth as spans (query seconds -> parent seconds), for
the offset checks: from the transform for copies, from the manifest's segments for synthetic
items. Part of the frozen code: a stage sees exactly this audio.
"""

import hashlib

import audio_set_io as aio
import numpy as np
from audio_set_schema import Case, Manifest
from audio_set_transforms import RATE, Applied, Span, apply


def case_rng(case: Case, seed: int) -> np.random.Generator:
    digest = hashlib.sha256(f"{seed}:query:{case.case_id}".encode()).hexdigest()
    return np.random.default_rng([seed, int(digest[:12], 16)])


def wanted_ids(cases: list[Case]) -> set[str]:
    return {i for c in cases for i in (c.query, c.partner) if i}


def query_audio(case: Case, reader: aio.Reader, seed: int) -> Applied:
    wave = reader.wave(case.query)
    if not case.transform:
        return Applied(wave, RATE, [Span(0.0, 0.0, len(wave) / RATE)])
    partner = (reader.wave(case.partner), RATE) if case.partner else None
    return apply(case.transform, wave, RATE, case_rng(case, seed), partner)


def truth(case: Case, applied: Applied, manifest: Manifest) -> list[Span]:
    """Spans of the answer: for a synthetic query those of its manifest entry that come from
    the expected parent, otherwise those the transform reported."""
    item = manifest.by_id()[case.query]
    if item.synthetic is None:
        return applied.spans
    return [Span(s.query_start_s, s.parent_start_s, s.length_s, s.time_scale)
            for s in item.synthetic.segments if s.parent == case.expected]
