"""Collections per chunking, the index hash and the pinned reranker (no Chroma, no model)."""

import hashlib
import re
from pathlib import Path

import pytest

from music_rights_agent.config import Settings
from music_rights_agent.rag import constants as c
from music_rights_agent.rag.ingest import load_chunks, policies_hash
from music_rights_agent.rag.store import COLLECTION, collection_name

POLICIES_DIR = Path(__file__).resolve().parents[1] / "data" / "policies"


def test_the_baseline_keeps_the_live_collection_name() -> None:
    assert collection_name("section") == COLLECTION == "policies"


@pytest.mark.parametrize("name", ["overlap", "heading", "semantic"])
def test_every_variant_has_its_own_collection(name: str) -> None:
    assert collection_name(name) == f"policies__{name}"


def test_the_collection_follows_the_chunking_setting(monkeypatch) -> None:
    from music_rights_agent.rag import store

    monkeypatch.setattr(store.get_settings(), "chunking", "heading")

    assert collection_name() == "policies__heading"


def test_the_baseline_hash_is_what_it_was_before_the_experiment() -> None:
    digest = hashlib.sha256(b"model-x")
    for path in sorted(POLICIES_DIR.glob("*.md")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())

    assert policies_hash(POLICIES_DIR, "model-x") == digest.hexdigest()
    assert policies_hash(POLICIES_DIR, "model-x", "section") == digest.hexdigest()


def test_a_variant_hash_depends_on_the_chunker_and_the_model() -> None:
    hashes = {
        policies_hash(POLICIES_DIR, "m", name) for name in ("section", "overlap", "heading",
                                                           "semantic")
    }
    assert len(hashes) == 4
    other_model = policies_hash(POLICIES_DIR, "n", "overlap")
    assert policies_hash(POLICIES_DIR, "m", "overlap") != other_model


def test_the_baseline_chunks_are_unchanged_by_the_new_parameters() -> None:
    assert load_chunks(POLICIES_DIR) == load_chunks(POLICIES_DIR, "section")
    assert len(load_chunks(POLICIES_DIR)) > 0


def test_the_flags_are_validated() -> None:
    with pytest.raises(ValueError):
        Settings(rerank="bge")
    with pytest.raises(ValueError):
        Settings(chunking="paragraph")
    assert Settings(_env_file=None).rewrite_model == "openai/gpt-5-mini"


def test_the_reranker_is_pinned_to_a_commit_and_a_known_model() -> None:
    assert c.RERANK_MODEL_ID == "BAAI/bge-reranker-v2-m3"
    assert re.fullmatch(r"[0-9a-f]{40}", c.RERANK_REVISION)  # a commit, never a branch name
    assert c.RERANK_MAX_LENGTH >= 1024  # the longest chunk is about 800 tokens


def test_the_chunking_names_match_the_settings_and_the_chunker() -> None:
    from typing import get_args

    from music_rights_agent.rag.chunking import chunking_signature

    assert set(get_args(Settings.model_fields["chunking"].annotation)) == set(c.CHUNKINGS)
    assert all(chunking_signature(name) is not None for name in c.CHUNKINGS)
