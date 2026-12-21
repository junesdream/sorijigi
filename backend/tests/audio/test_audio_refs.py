"""Loading references into Chroma with fake embeddings (no model, no audio)."""

import json
from pathlib import Path

import chromadb
import numpy as np
import pytest

from music_rights_agent.audio.refs import (
    COLLECTION,
    STYLE_COLLECTION,
    build_collection,
    find_matches,
    load_refs,
)
from music_rights_agent.audio.similarity import l2_normalize, reference_mean

DIM = 16


def write_refs(directory: Path, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    embeddings = l2_normalize(3 * np.ones(DIM) + rng.normal(size=(5, DIM))).astype(np.float32)
    roles = ["reference", "reference", "reference", "heldout", "heldout"]
    tracks = [
        {"id": f"fma-{i}", "fma_id": i, "title": f"Song {i}", "artist": f"Artist {i}",
         "license": "CC-BY 4.0", "url": f"https://freemusicarchive.org/music/{i}",
         "verified": i % 2 == 0, "verified_at": "2026-11-27" if i % 2 == 0 else None, "role": role}
        for i, role in enumerate(roles)
    ]
    manifest = {"model_id": "fake", "model_revision": "r1", "created": "2026-11-27",
                "dataset": {"repo": "fake"}, "tracks": tracks}
    (directory / "manifest.json").write_text(json.dumps(manifest))
    np.save(directory / "embeddings.npy", embeddings)
    np.save(directory / "mean.npy", embeddings[:3].mean(axis=0))
    return embeddings


@pytest.fixture
def client(tmp_path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(tmp_path / "chroma"))


@pytest.fixture
def refs_dir(tmp_path) -> Path:
    directory = tmp_path / "refs"
    directory.mkdir()
    write_refs(directory)
    return directory


def test_only_verified_reference_tracks_go_into_the_collection(refs_dir, client) -> None:
    assert build_collection(load_refs(refs_dir), client) is True

    stored = client.get_collection(COLLECTION)
    assert stored.count() == 2
    # fma-1 is a reference without a verified license, fma-3 and fma-4 are held out
    assert sorted(stored.get()["ids"]) == ["fma-0", "fma-2"]


def test_building_twice_is_a_no_op_and_changed_vectors_rebuild(refs_dir, client) -> None:
    refs = load_refs(refs_dir)
    build_collection(refs, client)

    assert build_collection(refs, client) is False
    write_refs(refs_dir, seed=1)
    assert build_collection(load_refs(refs_dir), client) is True
    assert build_collection(load_refs(refs_dir), client, force=True) is True


def test_find_matches_returns_nearest_reference_with_license_and_url(refs_dir, client) -> None:
    refs = load_refs(refs_dir)
    build_collection(refs, client)
    mean = reference_mean(refs.embeddings[:3])

    matches = find_matches(client, refs.embeddings[2], mean, k=2)

    assert [m.id for m in matches][0] == "fma-2"
    assert matches[0].score == pytest.approx(1.0, abs=1e-3)
    assert matches[0].license == "CC-BY 4.0" and matches[0].url.endswith("/2")
    assert matches[0].verified is True and len(matches) == 2
    assert matches[0].score >= matches[1].score


def test_mismatching_embeddings_are_rejected(refs_dir) -> None:
    np.save(refs_dir / "embeddings.npy", np.zeros((2, DIM), dtype=np.float32))

    with pytest.raises(ValueError, match="one row per"):
        load_refs(refs_dir)


def test_stage_g_has_its_own_collection_beside_full_modes(refs_dir, tmp_path, client) -> None:
    other = tmp_path / "style"
    other.mkdir()
    write_refs(other, seed=1)
    build_collection(load_refs(refs_dir), client)
    assert build_collection(load_refs(other), client, name=STYLE_COLLECTION) is True

    assert client.get_collection(COLLECTION).count() == 2  # untouched by the second build
    assert client.get_collection(STYLE_COLLECTION).count() == 2
    assert build_collection(load_refs(other), client, name=STYLE_COLLECTION) is False


def test_a_large_set_is_added_in_batches(tmp_path, client, monkeypatch) -> None:
    import music_rights_agent.audio.refs as refs_module

    monkeypatch.setattr(refs_module, "BATCH", 1)  # one add per row
    directory = tmp_path / "refs"
    directory.mkdir()
    write_refs(directory)
    build_collection(load_refs(directory), client)
    assert client.get_collection(COLLECTION).count() == 2


def test_references_checked_against_fma_metadata_say_so(tmp_path) -> None:
    directory = tmp_path / "refs"
    directory.mkdir()
    write_refs(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    manifest["tracks"][0]["license_check"] = "fma_metadata"
    (directory / "manifest.json").write_text(json.dumps(manifest))

    tracks = load_refs(directory).manifest.tracks
    assert tracks[0].license_check == "fma_metadata"
    assert tracks[2].license_check == "page"  # the default: the page was opened
