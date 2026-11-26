from pathlib import Path

from music_rights_agent.rag.ingest import load_chunks

POLICIES_DIR = Path(__file__).resolve().parents[1] / "data" / "policies"
REQUIRED_KEYS = ("source", "url", "section", "chunk_id")


def test_every_policy_file_has_chunks() -> None:
    chunks = load_chunks(POLICIES_DIR)
    chunked_files = {chunk.metadata["file"] for chunk in chunks}

    assert chunked_files == {path.name for path in POLICIES_DIR.glob("*.md")}


def test_chunks_have_required_metadata() -> None:
    for chunk in load_chunks(POLICIES_DIR):
        missing = [key for key in REQUIRED_KEYS if not chunk.metadata.get(key)]
        assert not missing, f"{chunk.metadata.get('chunk_id')}: missing {missing}"


def test_chunk_ids_are_unique() -> None:
    ids = [chunk.metadata["chunk_id"] for chunk in load_chunks(POLICIES_DIR)]

    assert len(ids) == len(set(ids))
