"""Stage C (Demucs stems): the split with a fake model, the weights' pins, the stage with fake
searches, the schema, the bands per stem and the worker's offer. No model, weights or network."""

import io
import sys
import types
from datetime import UTC, datetime

import pytest

sf = pytest.importorskip("soundfile")
pytest.importorskip("scipy")
torch = pytest.importorskip("torch")

import numpy as np  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from music_rights_agent.audio import (  # noqa: E402
    constants,
    detector,
    embed,
    similarity,
    stage_stems,
    stems,
)
from music_rights_agent.audio.check_bands import banded_job, landmark_limit  # noqa: E402
from music_rights_agent.audio.worker import RESULT_TYPES, LocalWorker  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402
from music_rights_agent.schemas.audio import (  # noqa: E402
    AUDIO_NOTE,
    AudioSimilarity,
    SimilarityHit,
)
from music_rights_agent.schemas.audio_check import (  # noqa: E402
    AudioJob,
    LandmarkHint,
    LandmarkStage,
    ReferenceInfo,
    StemHints,
    StemsStage,
)

REFERENCE = ReferenceInfo(
    id="fma-1", title="Drunk", artist="Chamomile", license="CC-BY 3.0", url="http://x.test/drunk"
)
ON = Settings(_env_file=None, audio_noncommercial=True, audio_stems="on")


def hint(score: int = 30) -> LandmarkHint:
    return LandmarkHint(reference=REFERENCE, score=score, query_start_s=10.0, query_end_s=40.0,
                        reference_start_s=5.0, reference_end_s=35.0, offset_s=-5.0)


def wav(seconds: float, rate: int = 16_000) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, np.zeros(int(seconds * rate), np.float32), rate, format="WAV")
    return buffer.getvalue()


# ---- the split -----------------------------------------------------------------------------------

class FakeModel:
    """Four sources, each a constant (drums 1, bass 2, other 3, vocals 10) in normalised units."""

    audio_channels = 2
    sources = ["drums", "bass", "other", "vocals"]


def fake_demucs(monkeypatch, seen: list) -> None:
    def apply_model(model, mix, **kwargs):
        seen.append((tuple(mix.shape), kwargs))
        values = torch.tensor([1.0, 2.0, 3.0, 10.0])[:, None, None]
        return values.expand(4, 2, mix.shape[-1])[None].clone()

    package = types.ModuleType("demucs")
    module = types.ModuleType("demucs.apply")
    module.apply_model = apply_model
    monkeypatch.setitem(sys.modules, "demucs", package)
    monkeypatch.setitem(sys.modules, "demucs.apply", module)
    monkeypatch.setattr(stems, "load_model", lambda: FakeModel())


def test_the_instrumental_is_the_sum_of_the_other_stems_and_both_are_mono(monkeypatch) -> None:
    seen: list = []
    fake_demucs(monkeypatch, seen)
    wave = np.random.default_rng(0).normal(0, 0.1, 16_000 * 2).astype(np.float32)

    parts = stems.separate(wave, 16_000)

    mix = embed.resample(wave, 16_000, constants.DEMUCS_RATE)
    spread = float(np.std(mix, ddof=1))  # the model sees the mix divided by this, and it is undone
    assert parts.rate == constants.DEMUCS_RATE
    assert parts.vocals.ndim == parts.instrumental.ndim == 1 and len(parts.vocals) == len(mix)
    assert parts.vocals.mean() == pytest.approx(10 * spread + mix.mean(), rel=1e-3)
    assert parts.instrumental.mean() == pytest.approx(6 * spread + mix.mean(), rel=1e-3)
    shape, options = seen[0]
    assert shape == (1, 2, len(mix))  # one batch, the channel twice
    assert options["device"] == "cpu" and options["split"] is True


def refusing(monkeypatch, seen: list, device: str) -> None:
    """The fake model, but a call on `device` raises like an operation the device lacks."""
    fake_demucs(monkeypatch, seen)
    module = sys.modules["demucs.apply"]
    answer = module.apply_model

    def apply_model(model, mix, **kwargs):
        if kwargs["device"] == device:
            raise RuntimeError(f"an operation that {device} does not have")
        return answer(model, mix, **kwargs)

    monkeypatch.setattr(module, "apply_model", apply_model)


def test_a_device_that_lacks_an_operation_hands_the_split_to_the_cpu(monkeypatch) -> None:
    seen: list = []
    refusing(monkeypatch, seen, "mps")
    wave = np.random.default_rng(0).normal(0, 0.1, 16_000).astype(np.float32)

    parts = stems.separate(wave, 16_000, device="mps")

    assert [options["device"] for _, options in seen] == ["cpu"]  # only the CPU call got through
    assert len(parts.vocals) == len(parts.instrumental) > 0


def test_a_failure_on_the_cpu_is_not_swallowed(monkeypatch) -> None:
    refusing(monkeypatch, [], "cpu")
    wave = np.zeros(16_000, np.float32)

    with pytest.raises(RuntimeError, match="cpu"):  # nowhere left to fall back to
        stems.separate(wave, 16_000)


# ---- the weights' pins ---------------------------------------------------------------------------

def test_weights_that_do_not_match_their_hash_are_refused(monkeypatch, tmp_path) -> None:
    import huggingface_hub

    (tmp_path / constants.DEMUCS_WEIGHTS).write_bytes(b"not the pinned weights")
    monkeypatch.setattr(huggingface_hub, "hf_hub_download",
                        lambda repo, name, revision: str(tmp_path / name))

    with pytest.raises(ValueError, match="SHA-256"):
        stems._verified_weights()


def test_the_model_is_pinned_to_a_commit_and_a_hash_and_the_file_is_safetensors() -> None:
    assert len(constants.DEMUCS_REVISION) == 40 and len(constants.DEMUCS_SHA256) == 64
    assert constants.DEMUCS_WEIGHTS.endswith(".safetensors")  # no pickle
    assert stems.revision() == f"htdemucs@{constants.DEMUCS_REVISION[:7]}"


# ---- the stage -----------------------------------------------------------------------------------

def fake_stage(monkeypatch, *, hints=True, style=True):
    """Fake split and fake searches; returns what the split and the searches were given."""
    seen = {"split": [], "searched": [], "device": []}

    def separate(wave, rate, device="cpu"):
        seen["split"].append(len(wave) / rate)
        seen["device"].append(device)
        return stems.Stems(np.ones(1000, np.float32), np.full(1000, 2, np.float32), 44_100)

    def search(wave, rate, settings):
        seen["searched"].append(float(wave[0]))
        return ([hint(40 if wave[0] == 2 else 20)] if hints else []), "496 tracks", ""

    def find(wave, rate, k=3, **kwargs):
        if not style:
            raise ModuleNotFoundError("torch")
        top = SimilarityHit(title="T", artist="A", license="CC0 1.0", url="http://x.test",
                            score=0.9, band="low")
        return AudioSimilarity(hits=[top], model="m", reference_count=30, top_band="low",
                               note=AUDIO_NOTE)

    monkeypatch.setattr(stems, "separate", separate)
    monkeypatch.setattr(detector, "pick_device", lambda wanted="auto": f"picked-{wanted}")
    monkeypatch.setattr(stage_stems, "landmark_search", search)
    monkeypatch.setattr(similarity, "find_similar_wave", find)
    return seen


def test_without_the_non_commercial_flag_nothing_is_split(monkeypatch) -> None:
    seen = fake_stage(monkeypatch)

    result = stage_stems.stems_stage(wav(12), Settings(_env_file=None))

    assert result.status == "unavailable" and "AUDIO_NONCOMMERCIAL" in result.reason
    assert seen["split"] == [] and result.stems == []


def test_each_stem_gets_the_landmark_and_the_style_search(monkeypatch) -> None:
    seen = fake_stage(monkeypatch)

    result = stage_stems.stems_stage(wav(12), ON)

    assert result.status == "done" and result.model_revision == stems.revision()
    assert [s.stem for s in result.stems] == ["vocals", "instrumental"]
    assert seen["searched"] == [1.0, 2.0]  # vocals first, then the instrumental
    assert [s.landmark[0].score for s in result.stems] == [20, 40]
    assert all(s.style is not None for s in result.stems)
    assert result.query_seconds == pytest.approx(1000 / 44_100, abs=0.01)


def test_the_split_runs_on_the_device_of_the_settings(monkeypatch) -> None:
    seen = fake_stage(monkeypatch)

    stage_stems.stems_stage(wav(12), ON)
    stage_stems.stems_stage(wav(12), ON.model_copy(update={"audio_device": "cpu"}))

    assert seen["device"] == ["picked-auto", "picked-cpu"]  # what `pick_device` made of each


def test_only_the_first_stretch_of_a_long_upload_is_split(monkeypatch) -> None:
    seen = fake_stage(monkeypatch)

    stage_stems.stems_stage(wav(constants.DEMUCS_MAX_SECONDS + 30), ON)

    assert seen["split"] == [constants.DEMUCS_MAX_SECONDS]


def test_a_missing_style_model_leaves_the_landmark_hints(monkeypatch) -> None:
    fake_stage(monkeypatch, style=False)

    result = stage_stems.stems_stage(wav(12), ON)

    assert result.status == "done" and all(s.style is None for s in result.stems)
    assert all(s.landmark for s in result.stems)


def test_without_index_and_style_model_the_stage_is_unavailable_not_empty(monkeypatch) -> None:
    fake_stage(monkeypatch, style=False)
    monkeypatch.setattr(stage_stems, "landmark_search",
                        lambda wave, rate, settings: ([], "", "No landmark index is built."))

    result = stage_stems.stems_stage(wav(12), ON)

    assert result.status == "unavailable" and "landmark index" in result.reason


@pytest.mark.parametrize("error, word", [(ModuleNotFoundError("demucs"), "installed"),
                                         (OSError("offline"), "weights")])
def test_a_missing_package_or_weights_make_the_stage_unavailable(monkeypatch, error, word) -> None:
    fake_stage(monkeypatch)

    def broken(wave, rate, device="cpu"):
        raise error

    monkeypatch.setattr(stems, "separate", broken)

    result = stage_stems.stems_stage(wav(12), ON)

    assert result.status == "unavailable" and word in result.reason


def test_a_hash_mismatch_is_not_swallowed(monkeypatch) -> None:
    fake_stage(monkeypatch)

    def refused(wave, rate, device="cpu"):
        raise ValueError("weights do not match their SHA-256")

    monkeypatch.setattr(stems, "separate", refused)

    with pytest.raises(ValueError, match="SHA-256"):  # the worker turns it into a failed stage
        stage_stems.stems_stage(wav(12), ON)


# ---- schema, bands, worker -----------------------------------------------------------------------

def both(**kwargs) -> list[StemHints]:
    return [StemHints(stem="vocals", **kwargs), StemHints(stem="instrumental", **kwargs)]


def test_a_finished_stems_stage_has_both_stems_once_each() -> None:
    StemsStage(status="done", stems=both())
    with pytest.raises(ValidationError):
        StemsStage(status="done", stems=both()[:1])
    with pytest.raises(ValidationError):
        StemsStage(status="done", stems=[*both(), StemHints(stem="vocals")])
    with pytest.raises(ValidationError):
        StemsStage(status="unavailable")  # a reason is needed
    with pytest.raises(ValidationError):
        StemsStage(status="unavailable", reason="off", stems=both())


def test_bands_are_computed_for_every_stem_from_the_length_that_was_searched() -> None:
    limit = landmark_limit(120)
    stage = StemsStage(status="done", query_seconds=120, stems=[
        StemHints(stem="vocals", landmark=[hint(limit - 1)]),
        StemHints(stem="instrumental", landmark=[hint(2 * limit)]),
    ])
    shown = AudioJob(job_id="j", run_id="r", status="done", created_at=datetime.now(UTC),
                     expected_stages=["C"], stages=[stage])

    banded = banded_job(shown, ON).stages[0]

    assert [s.landmark[0].band for s in banded.stems] == ["low", "high"]
    assert stage.stems[1].landmark[0].band is None  # the worker's raw result is left alone


def test_stage_c_comes_last_and_only_with_the_non_commercial_flag() -> None:
    functions = {s: (lambda data, given: None) for s in ("A", "B", "C", "F", "G")}

    assert LocalWorker(Settings(_env_file=None), functions).stages == ["B", "G"]
    assert LocalWorker(ON, functions).stages == ["B", "G", "C"]
    assert RESULT_TYPES["C"] is StemsStage


async def test_a_split_that_breaks_is_a_failed_stage_of_its_own_type() -> None:
    def broken(data: bytes, given: Settings):
        raise ValueError("weights at /private/path do not match")

    worker = LocalWorker(ON, {"B": lambda d, g: LandmarkStage(status="done"), "C": broken})
    results = [r async for r in worker.check(b"audio")]

    failed = next(r for r in results if r.stage == "C")
    assert isinstance(failed, StemsStage) and failed.status == "failed"
    assert failed.reason == "The stage failed (ValueError)." and "private" not in failed.reason
