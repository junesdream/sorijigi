"""The reranker's device choice and its fall back to the CPU (llm.py). No torch needed: the
model, the tokenizer and the tensors are stand-ins."""

import contextlib
import subprocess
from types import SimpleNamespace

import pytest

from music_rights_agent import llm
from music_rights_agent.llm import LocalCrossEncoder, pick_device


def test_half_precision_on_mps_and_float32_on_the_cpu() -> None:
    assert pick_device(True) == ("mps", "float16")
    assert pick_device(False) == ("cpu", "float32")


@pytest.mark.parametrize(
    ("outcome", "usable"),
    [(subprocess.CompletedProcess([], 0), True),
     (subprocess.CompletedProcess([], 134), False),  # the process aborted (SIGABRT)
     (subprocess.TimeoutExpired("python", 120), False),
     (OSError("no interpreter"), False)],
)
def test_mps_counts_as_usable_only_when_the_probe_process_survives(
    monkeypatch, outcome, usable
) -> None:
    def fake_run(*_args, **_kwargs):
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(llm.subprocess, "run", fake_run)
    llm.mps_usable.cache_clear()
    try:
        assert llm.mps_usable() is usable
    finally:
        llm.mps_usable.cache_clear()


class Tensor:
    def __init__(self, values: list[float]) -> None:
        self.values = values

    def view(self, _n: int) -> "Tensor":
        return self

    def float(self) -> "Tensor":
        return self

    def tolist(self) -> list[float]:
        return list(self.values)


class Piece:
    """What the tokenizer returns per key: `.to(device)` and the texts it carries."""

    def __init__(self, texts: list[str]) -> None:
        self.texts = texts

    def to(self, _device: str) -> "Piece":
        return self


class Tokenizer:
    def __call__(self, queries, texts, **kwargs):
        if kwargs.get("truncation") is False:  # the length probe of score()
            return {"input_ids": [[0] * (len(t) + 1) for t in texts]}
        return {"texts": Piece(list(texts))}


class Model:
    def __init__(self, fail_on: str | None = None) -> None:
        self.device, self.fail_on, self.batches = "mps", fail_on, []

    def to(self, device: str, dtype=None) -> None:
        self.device = device

    def __call__(self, texts: Piece) -> SimpleNamespace:
        if self.device == self.fail_on:
            raise RuntimeError("MPS backend out of memory")
        self.batches.append(texts.texts)
        return SimpleNamespace(logits=Tensor([float(len(t)) for t in texts.texts]))


def encoder(model: Model, device: str = "mps") -> LocalCrossEncoder:
    torch = SimpleNamespace(inference_mode=contextlib.nullcontext, sigmoid=lambda t: t,
                            float32="float32")
    enc = LocalCrossEncoder("m", "rev", max_length=1024, batch_size=2)
    enc.device, enc.dtype = device, "float16" if device == "mps" else "float32"
    enc._loaded = (torch, Tokenizer(), model)
    return enc


def test_pairs_go_through_in_batches_of_similar_length_and_come_back_in_order() -> None:
    model = Model()
    result = encoder(model).score("q", ["aaaa", "a", "aa", "aaa"])

    assert result.scores == [4.0, 1.0, 2.0, 3.0]  # the order of the texts, not of the batches
    assert model.batches == [["a", "aa"], ["aaa", "aaaa"]]  # sorted by length, batch size 2
    assert result.longer_than_max == 0


def test_a_failure_on_mps_moves_scoring_to_the_cpu_once_and_says_why() -> None:
    model = Model(fail_on="mps")
    enc = encoder(model)
    result = enc.score("q", ["aa", "a"])

    assert result.scores == [2.0, 1.0]
    assert (enc.device, enc.dtype) == ("cpu", "float32")
    assert enc.fallback is not None and enc.fallback.startswith("RuntimeError: MPS backend")


def test_a_failure_on_the_cpu_is_not_swallowed() -> None:
    enc = encoder(Model(fail_on="cpu"), device="cpu")
    enc._loaded[2].device = "cpu"

    with pytest.raises(RuntimeError, match="out of memory"):
        enc.score("q", ["aa"])
    assert enc.fallback is None


def test_the_pinned_rerankers_are_commits_and_only_jina_runs_remote_code() -> None:
    import re

    from music_rights_agent.rag import constants as c

    assert c.RERANK_MODEL_ID in c.RERANKERS  # the default is one of them
    for model_id, pinned in c.RERANKERS.items():
        assert re.fullmatch(r"[0-9a-f]{40}", pinned.revision), model_id  # a commit, not a branch
    remote = {m for m, pinned in c.RERANKERS.items() if pinned.trust_remote_code}
    assert remote == {"jinaai/jina-reranker-v2-base-multilingual"}


def test_an_unknown_reranker_is_rejected_and_the_default_is_bge() -> None:
    from music_rights_agent.config import Settings

    assert Settings(_env_file=None).rerank_model == "BAAI/bge-reranker-v2-m3"
    with pytest.raises(ValueError, match="RERANK_MODEL"):
        Settings(_env_file=None, rerank_model="someone/else-reranker")


def test_the_variant_id_names_a_non_default_reranker(monkeypatch) -> None:
    import manifest

    from music_rights_agent.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "rerank", "cross")
    assert manifest.variant_id(settings) == "rerank"
    monkeypatch.setattr(settings, "rerank_model", "jinaai/jina-reranker-v2-base-multilingual")
    assert manifest.variant_id(settings) == "rerank-jina"
    info = manifest.reranker_info()
    assert info is not None and info.trust_remote_code is True
    assert info.revision == "9cfeff2df7d40d1b78e75e5e9cebec92a99813c9"


def test_the_xlm_roberta_position_ids_start_after_the_padding_index() -> None:
    torch = pytest.importorskip("torch")

    ids = torch.tensor([[5, 6, 7, 1, 1]])  # padding_idx 1
    assert llm.position_ids_from_input_ids(ids, 1).tolist() == [[2, 3, 4, 1, 1]]
    assert llm.position_ids_from_input_ids(ids, 1, 2).tolist() == [[4, 5, 6, 1, 1]]
