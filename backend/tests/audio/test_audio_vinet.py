"""Stage D v2 building blocks: the checkpoint guard, the chunking and the vendored CQTNet with
random weights (no download, no real checkpoint). The numbers of the real model are in
docs/evaluation/audio_cover_vinet.md."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from music_rights_agent.audio import vinet  # noqa: E402
from music_rights_agent.audio.vendor.vinet import CQTNet  # noqa: E402


def test_a_checkpoint_with_another_hash_is_refused(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(vinet, "CACHE", tmp_path)
    (tmp_path / "model_checkpoint.pth").write_bytes(b"not the pinned checkpoint")
    with pytest.raises(ValueError, match="SHA-256"):
        vinet._verified_checkpoint()


def test_the_network_gives_unit_vectors_for_any_length() -> None:
    model = CQTNet(ch_in=4, ch_out=8).eval()
    with torch.inference_mode():
        for frames in (380, 500):
            out = model(torch.rand(2, 1, 84, frames))
            assert out.shape == (2, 8)
            assert torch.allclose(out.norm(dim=1), torch.ones(2), atol=1e-5)


def test_the_state_dict_has_upstreams_key_names() -> None:
    keys = set(CQTNet().state_dict())
    assert "front_end.0.weight" in keys and "proj.lin.weight" in keys
    assert not any(k.startswith("proj.lin.bias") for k in keys)  # projection "linear": no bias


def test_a_reference_is_cut_into_overlapping_chunks(monkeypatch) -> None:
    seen = []
    monkeypatch.setattr(vinet, "embed", lambda wave, rate: seen.append(len(wave)) or np.ones(2))
    rate = 100
    assert vinet.embed_chunks(np.zeros(150 * rate, np.float32), rate).shape == (4, 2)
    assert seen == [6000] * 4  # 0-60, 30-90, 60-120, 90-150 s
    seen.clear()
    assert vinet.embed_chunks(np.zeros(20 * rate, np.float32), rate).shape == (1, 2)
    assert seen == [2000]  # shorter than a chunk: one chunk, the whole wave
