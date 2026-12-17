"""Feature extractor and classifier of SONICS (MIT).

From sonics/layers/feature.py and sonics/models/model.py at commit 9156ffa, SpecTTTra only
(music_rights_agent patches 1 to 3 in README.md): audio (B, samples) at 16 kHz -> mel
spectrogram -> dB -> normalisation -> SpecTTTra -> mean of the tokens -> one logit (fake).
"""

import torch
import torch.nn as nn
import torch.nn.functional as F

from .spectttra import SpecTTTra


class MelSpectrogram(nn.Module):
    """torchaudio.transforms.MelSpectrogram without torchaudio (patch 2): the Hann window and
    the mel filter bank are buffers of the checkpoint, under the names torchaudio gave them."""

    def __init__(self, n_fft, hop_length, win_length, n_mels, power):
        super().__init__()
        self.n_fft, self.hop_length, self.win_length, self.power = (
            n_fft, hop_length, win_length, power)
        self.spectrogram = nn.Module()
        self.spectrogram.register_buffer("window", torch.hann_window(win_length))
        self.mel_scale = nn.Module()
        self.mel_scale.register_buffer("fb", torch.zeros(n_fft // 2 + 1, n_mels))

    def forward(self, x):  # (B, samples) -> (B, n_mels, frames)
        spec = torch.stft(
            x, self.n_fft, hop_length=self.hop_length, win_length=self.win_length,
            window=self.spectrogram.window, center=True, pad_mode="reflect", normalized=False,
            onesided=True, return_complex=True,
        ).abs().pow(self.power)
        return (spec.transpose(-1, -2) @ self.mel_scale.fb).transpose(-1, -2)


class FeatureExtractor(nn.Module):
    def __init__(self, melspec: dict, top_db: float, norm: str):
        super().__init__()
        self.audio2melspec = MelSpectrogram(
            melspec["n_fft"], melspec["hop_length"], melspec["win_length"], melspec["n_mels"],
            melspec["power"],
        )
        self.top_db, self.norm = top_db, norm

    def forward(self, x):
        melspec = self.audio2melspec(x.float())
        # torchaudio.transforms.AmplitudeToDB(stype="power", top_db=80), per item
        db = 10.0 * torch.log10(torch.clamp(melspec, min=1e-10))
        db = torch.maximum(db, db.amax(dim=(1, 2), keepdim=True) - self.top_db)
        if self.norm != "mean_std":
            raise ValueError(f"normalisation {self.norm!r} is not used by the released models")
        mean = db.mean((1, 2), keepdim=True)
        std = db.reshape(db.size(0), -1).std(1, keepdim=True).unsqueeze(-1)
        return (db - mean) / (std + 1e-6)


class AudioClassifier(nn.Module):
    def __init__(self, cfg: dict):
        super().__init__()
        model = cfg["model"]
        if model["name"] != "SpecTTTra":
            raise ValueError(f"model {model['name']!r} is not vendored")
        self.input_shape = tuple(model["input_shape"])
        self.ft_extractor = FeatureExtractor(cfg["melspec"], cfg["melspec"]["top_db"],
                                             cfg["melspec"]["norm"])
        self.encoder = SpecTTTra(
            input_spec_dim=model["input_shape"][0], input_temp_dim=model["input_shape"][1],
            embed_dim=model["embed_dim"], t_clip=model["t_clip"], f_clip=model["f_clip"],
            num_heads=model["num_heads"], num_layers=model["num_layers"],
            pre_norm=model["pre_norm"], pe_learnable=model["pe_learnable"],
            mlp_ratio=model.get("mlp_ratio", 4.0),
        )
        self.classifier = nn.Linear(self.encoder.embed_dim, cfg["num_classes"])

    def forward(self, audio):  # (B, samples) -> (B, 1) logits; sigmoid = probability of "fake"
        spec = self.ft_extractor(audio).unsqueeze(1)
        spec = F.interpolate(spec, size=self.input_shape, mode="bilinear")
        return self.classifier(self.encoder(spec).mean(dim=1))


def from_config(cfg: dict) -> AudioClassifier:
    """The model of a checkpoint's config.json (patch 3); weights are loaded by the caller."""
    return AudioClassifier(cfg).eval()
