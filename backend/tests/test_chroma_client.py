"""One Chroma client per data dir, created safely when several threads ask at the same time.

chromadb 1.5 breaks when two threads create the first client for a path simultaneously (a check
node searching the policies while an audio upload builds `audio_refs`): "'RustBindingsAPI' object
has no attribute 'bindings'" or a KeyError. No LLM, no audio extra.
"""

import threading

from music_rights_agent.config import Settings
from music_rights_agent.rag import store


def use_data_dir(monkeypatch, path) -> None:
    settings = Settings(_env_file=None, data_dir=path)
    monkeypatch.setattr(store, "get_settings", lambda: settings)
    monkeypatch.setattr(store, "_clients", {}, raising=False)  # cold: no client of the app yet


def test_threads_that_ask_for_the_first_client_at_the_same_time_all_get_a_working_one(
    monkeypatch, tmp_path
) -> None:
    use_data_dir(monkeypatch, tmp_path)  # a fresh path: chromadb has no system for it yet
    threads_count = 4
    start_together = threading.Barrier(threads_count)
    clients, errors = [], []

    def work(n: int) -> None:
        start_together.wait()
        try:
            client = store.get_client()
            clients.append(client)
            collection = client.get_or_create_collection(f"collection_{n}")
            collection.add(ids=["a"], embeddings=[[1.0, 0.0]])
            assert collection.count() == 1
        except Exception as exc:  # collected: the assertion below shows what went wrong
            errors.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=work, args=(n,)) for n in range(threads_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len({id(client) for client in clients}) == 1  # one client for everybody


def test_the_policy_store_and_the_audio_refs_share_the_client(monkeypatch, tmp_path) -> None:
    use_data_dir(monkeypatch, tmp_path)

    assert store.get_client() is store.get_client()


def test_each_data_dir_has_its_own_client(monkeypatch, tmp_path) -> None:
    use_data_dir(monkeypatch, tmp_path / "one")
    first = store.get_client()
    use_data_dir(monkeypatch, tmp_path / "two")

    assert store.get_client() is not first
