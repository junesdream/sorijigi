"""Stage F building blocks: the crop recipe, device choice, the weight check, and the vendored
SpecTTTra on a tiny config (no download, no real weights). The numbers of the real model are in
docs/evaluation/audio_detector.md."""

import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from music_rights_agent.audio import detector  # noqa: E402
from music_rights_agent.audio.vendor.sonics import from_config  # noqa: E402

TINY = {
    "audio": {"max_time": 1, "sample_rate": 16000},
    "melspec": {"n_fft": 64, "hop_length": 16, "win_length": 64, "n_mels": 8, "power": 2,
                "top_db": 80, "norm": "mean_std"},
    "model": {"name": "SpecTTTra", "input_shape": [8, 32], "embed_dim": 16, "t_clip": 4,
              "f_clip": 2, "num_heads": 2, "num_layers": 2, "pre_norm": True,
              "pe_learnable": True, "mlp_ratio": 2.67},
    "num_classes": 1,
}


# ---- the recipe ----------------------------------------------------------------------------------

def test_a_track_not_longer_than_the_input_is_taken_whole_and_padded_at_the_end() -> None:
    assert detector.crop_bounds(100, 200) == (0, 100) and detector.crop_bounds(200, 200) == (0, 200)
    padded = detector.crop_or_pad(np.ones(5, np.float32), 8)
    assert padded.tolist() == [1, 1, 1, 1, 1, 0, 0, 0]


def test_a_longer_track_is_cropped_at_three_quarters_of_the_slack() -> None:
    assert detector.crop_bounds(1000, 200) == (600, 800)  # (1000 - 200) / 4 * 3 = 600
    wave = np.arange(1000, dtype=np.float32)
    assert detector.crop_or_pad(wave, 200).tolist() == list(range(600, 800))


def test_the_input_is_divided_by_its_standard_deviation() -> None:
    wave = np.random.default_rng(0).normal(scale=0.01, size=40_000).astype(np.float32)

    seen = detector.prepare(wave, 16000, 32_000)

    assert seen.shape == (32_000,) and np.std(seen) == pytest.approx(1.0, rel=1e-3)


def test_silence_does_not_divide_by_zero() -> None:
    seen = detector.prepare(np.zeros(16_000, np.float32), 16000, 32_000)

    assert np.isfinite(seen).all() and not seen.any()


def test_other_rates_are_resampled_to_16_khz_with_soxr() -> None:
    pytest.importorskip("soxr")
    wave = np.random.default_rng(1).normal(size=48_000 * 3).astype(np.float32)

    seen = detector.prepare(wave, 48_000, 16_000 * 2)

    assert seen.shape == (32_000,)  # 3 s at 16 kHz, cropped to 2 s


def test_the_window_that_was_scored_is_reported() -> None:
    wave = np.random.default_rng(2).normal(size=16_000 * 10).astype(np.float32)

    _, where = detector._prepared(wave, 16000, 16_000 * 4)

    assert (where.window_start_s, where.window_end_s) == (4.5, 8.5)  # (10 - 4) / 4 * 3 = 4.5
    assert where.track_seconds == 10.0


# ---- the device ----------------------------------------------------------------------------------

def test_mps_is_used_only_if_a_matrix_product_runs_there(monkeypatch) -> None:
    detector.mps_usable.cache_clear()
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    monkeypatch.setattr(detector, "mps_usable", lambda: True)
    assert detector.pick_device("auto") == "mps" and detector.pick_device("mps") == "mps"
    monkeypatch.setattr(detector, "mps_usable", lambda: False)
    assert detector.pick_device("auto") == "cpu" and detector.pick_device("mps") == "cpu"
    assert detector.pick_device("cpu") == "cpu"


def test_the_mps_probe_runs_in_a_child_process_whose_crash_is_a_no(monkeypatch) -> None:
    calls = []

    def crashed(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=-6)  # the Objective-C abort of macOS 14

    detector.mps_usable.cache_clear()
    monkeypatch.setattr(subprocess, "run", crashed)
    assert detector.mps_usable() is False and "mps" in calls[0][-1]
    detector.mps_usable.cache_clear()
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))
    assert detector.mps_usable() is True
    detector.mps_usable.cache_clear()


# ---- the weights ---------------------------------------------------------------------------------

def test_weights_that_do_not_match_their_hash_are_refused(monkeypatch, tmp_path) -> None:
    pytest.importorskip("huggingface_hub")
    import huggingface_hub

    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "pytorch_model.bin").write_bytes(b"not the pinned weights")
    monkeypatch.setattr(huggingface_hub, "hf_hub_download",
                        lambda repo, name, revision: str(tmp_path / name))

    with pytest.raises(ValueError, match="SHA-256"):
        detector._verified_weights("alpha-120s")


def test_every_variant_is_pinned_to_a_commit_and_a_hash() -> None:
    from music_rights_agent.audio.constants import SONICS_VARIANTS

    for revision, sha256 in SONICS_VARIANTS.values():
        assert len(revision) == 40 and len(sha256) == 64


# ---- the vendored model --------------------------------------------------------------------------

def test_the_tiny_model_gives_one_logit_per_input_and_nothing_is_nan() -> None:
    model = from_config(TINY)
    audio = torch.randn(2, 16_000)

    with torch.inference_mode():
        logits = model(audio)

    assert logits.shape == (2, 1) and torch.isfinite(logits).all()
    with torch.inference_mode():
        assert torch.isfinite(model(torch.zeros(1, 16_000))).all()  # silence


def test_the_state_dict_has_the_keys_of_the_released_checkpoints() -> None:
    keys = set(from_config(TINY).state_dict())

    # torchaudio's buffers, stored in the checkpoint: the filter bank and the window come from it
    assert "ft_extractor.audio2melspec.spectrogram.window" in keys
    assert "ft_extractor.audio2melspec.mel_scale.fb" in keys
    assert "encoder.st_tokenizer.temporal_tokenizer.pos_encoder.pe" in keys
    assert "encoder.transformer.blocks.0.mlp.fc1.weight" in keys
    assert "classifier.weight" in keys and "classifier.bias" in keys


def test_weights_load_strictly_a_missing_or_extra_key_is_an_error() -> None:
    model = from_config(TINY)
    state = model.state_dict()
    model.load_state_dict(state, strict=True)

    broken = {k: v for k, v in state.items() if k != "classifier.bias"}
    with pytest.raises(RuntimeError):
        model.load_state_dict(broken, strict=True)
    with pytest.raises(RuntimeError):
        model.load_state_dict({**state, "extra.weight": torch.zeros(1)}, strict=True)


def test_a_model_the_vendored_code_does_not_have_is_refused() -> None:
    with pytest.raises(ValueError, match="not vendored"):
        from_config({**TINY, "model": {**TINY["model"], "name": "ViT"}})


def test_the_score_is_a_probability_and_the_cpu_fallback_keeps_working(monkeypatch) -> None:
    model = from_config(TINY)
    found = detector.Detector("alpha-120s", "cpu", model, 16_000)

    scored = found.assess(np.random.default_rng(3).normal(size=20_000).astype(np.float32), 16000)

    assert 0.0 <= scored.score <= 1.0
    assert scored.window_end_s - scored.window_start_s == pytest.approx(1.0)
    assert found.revision.startswith("sonics-spectttra-alpha-120s@")


def test_a_device_that_fails_hands_the_job_to_the_cpu() -> None:
    model = from_config(TINY)
    found = detector.Detector("alpha-120s", "mps", model, 16_000)
    calls = []

    def run(batch):
        calls.append(found.device)
        if found.device == "mps":
            raise RuntimeError("an operation MPS lacks")
        return 0.25

    found._run = run
    scored = found.assess(np.random.default_rng(4).normal(size=16_000).astype(np.float32), 16000)

    assert scored.score == 0.25 and found.device == "cpu" and calls == ["mps", "cpu"]
