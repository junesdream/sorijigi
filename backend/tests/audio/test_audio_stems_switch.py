"""AUDIO_STEMS: stage C is offered by default only where a GPU does the split. No torch needed."""

import pytest

from music_rights_agent.audio import detector
from music_rights_agent.audio.stages import stems_wanted
from music_rights_agent.audio.worker import LocalWorker
from music_rights_agent.config import Settings

FUNCTIONS = {s: (lambda data, given: None) for s in ("A", "B", "C", "F", "G")}


def settings(**values) -> Settings:
    return Settings(_env_file=None, audio_noncommercial=True, **values)


def picking(monkeypatch, device: str) -> list[str]:
    """pick_device answers `device` and records what it was asked for."""
    asked: list[str] = []

    def pick(wanted: str = "auto") -> str:
        asked.append(wanted)
        return device

    monkeypatch.setattr(detector, "pick_device", pick)
    return asked


def test_the_default_is_auto() -> None:
    assert Settings(_env_file=None).audio_stems == "auto"


@pytest.mark.parametrize(("device", "offered"), [("cpu", False), ("mps", True), ("cuda", True)])
def test_auto_offers_stage_c_only_on_a_gpu(monkeypatch, device, offered) -> None:
    picking(monkeypatch, device)
    assert stems_wanted(settings()) is offered
    assert ("C" in LocalWorker(settings(), FUNCTIONS).stages) is offered


def test_auto_asks_for_the_device_of_the_settings(monkeypatch) -> None:
    asked = picking(monkeypatch, "mps")
    assert stems_wanted(settings(audio_device="mps"))
    assert asked == ["mps"]


def test_on_and_off_do_not_look_at_the_device(monkeypatch) -> None:
    asked = picking(monkeypatch, "cpu")
    assert stems_wanted(settings(audio_stems="on"))
    assert not stems_wanted(settings(audio_stems="off"))
    assert asked == []  # no probe, no torch


def test_without_torch_auto_offers_nothing(monkeypatch) -> None:
    def missing(wanted: str = "auto") -> str:
        raise ModuleNotFoundError("torch")

    monkeypatch.setattr(detector, "pick_device", missing)
    assert not stems_wanted(settings())


def test_on_still_needs_the_non_commercial_flag(monkeypatch) -> None:
    asked = picking(monkeypatch, "mps")
    no_flag = Settings(_env_file=None, audio_stems="on")
    assert "C" not in LocalWorker(no_flag, FUNCTIONS).stages
    assert asked == []  # a stage that is not allowed does not start the probe


def test_the_worker_decides_once_and_the_order_stays(monkeypatch) -> None:
    asked = picking(monkeypatch, "mps")
    worker = LocalWorker(settings(), FUNCTIONS)
    assert worker.stages == ["B", "G", "C"]
    assert worker.stages == ["B", "G", "C"]
    assert len(asked) == 1


def test_a_worker_without_the_stage_function_does_not_probe(monkeypatch) -> None:
    asked = picking(monkeypatch, "mps")
    functions = {s: f for s, f in FUNCTIONS.items() if s != "C"}
    assert LocalWorker(settings(), functions).stages == ["B", "G"]
    assert asked == []


def test_the_stage_itself_says_it_is_off() -> None:
    pytest.importorskip("soundfile")  # the stage module imports the audio extra
    pytest.importorskip("scipy")
    from music_rights_agent.audio import stage_stems

    result = stage_stems.stems_stage(b"audio", settings(audio_stems="off"))
    assert result.status == "unavailable"
    assert "AUDIO_STEMS" in result.reason
