"""The committed reference collection (data/audio_refs) and its schema. No model needed."""

from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from music_rights_agent.audio.constants import EMBEDDING_DIM, MODEL_ID, MODEL_REVISION
from music_rights_agent.audio.refs import load_refs, searchable
from music_rights_agent.schemas.audio import ALLOWED_LICENSES, AudioRef

REFS_DIR = Path(__file__).resolve().parents[2] / "data" / "audio_refs"


@pytest.fixture(scope="module")
def refs():
    return load_refs(REFS_DIR)


def test_thirty_references_and_some_held_out_tracks(refs) -> None:
    assert len(refs.manifest.of_role("reference")) == 30
    assert len(refs.manifest.of_role("heldout")) >= 10


def test_every_track_has_an_allowed_license_and_a_url(refs) -> None:
    for track in refs.manifest.tracks:
        assert track.license in ALLOWED_LICENSES
        assert track.url.startswith(("http://", "https://"))
        assert track.title.strip() and track.artist.strip()
    assert "NC" not in " ".join(ALLOWED_LICENSES)  # no NonCommercial licenses


def test_verified_tracks_have_a_verification_date(refs) -> None:
    for track in refs.manifest.tracks:
        if track.verified:
            assert track.verified_at is not None


def test_only_verified_references_are_searchable(refs) -> None:
    searchable_ids = {t.id for _, t in searchable(refs.manifest)}

    assert searchable_ids == {t.id for t in refs.manifest.of_role("reference") if t.verified}
    assert 25 <= len(searchable_ids) <= 30  # the unverified ones are left out, not the rest


def test_one_track_per_artist_so_no_alternate_takes_of_references(refs) -> None:
    artists = [t.artist for t in refs.manifest.tracks]
    assert len(artists) == len(set(artists))  # one track per artist: no near-duplicates


def test_embeddings_match_the_manifest_and_the_model_revision(refs) -> None:
    assert refs.manifest.model_id == MODEL_ID
    assert refs.manifest.model_revision == MODEL_REVISION  # else: rebuild the references
    assert refs.embeddings.shape == (len(refs.manifest.tracks), EMBEDDING_DIM)
    assert np.allclose(np.linalg.norm(refs.embeddings, axis=1), 1.0, atol=1e-4)
    reference_rows = [i for i, t in enumerate(refs.manifest.tracks) if t.role == "reference"]
    assert np.allclose(refs.mean, refs.embeddings[reference_rows].mean(axis=0), atol=1e-5)


def test_schema_rejects_a_license_outside_the_allow_list_and_an_empty_url() -> None:
    base = dict(id="x", fma_id=1, title="t", artist="a", verified=False, role="reference")

    AudioRef(license="CC-BY 4.0", url="https://freemusicarchive.org/x", **base)
    with pytest.raises(ValidationError):
        AudioRef(license="CC-BY-NC 3.0", url="https://freemusicarchive.org/x", **base)
    with pytest.raises(ValidationError):
        AudioRef(license="CC0 1.0", url="", **base)
    with pytest.raises(ValidationError):
        AudioRef(license="CC0 1.0", url="javascript:alert(1)", **base)
