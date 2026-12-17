# SONICS (vendored, inference only)

SpecTTTra synthetic-song detector, from "SONICS: Synthetic Or Not - Identifying Counterfeit Songs"
(Rahman et al., ICLR 2025).

- Source: https://github.com/awsaf49/sonics, commit `9156ffad151f797c71556923c4a02fa01fa8fc91`
  (22 May 2025).
- License: MIT, Copyright (c) 2023 awsaf49 (`LICENSE`); the model cards say `license: mit` too.
  **The dataset is CC BY-NC 4.0 and is not used here** (docs/design/audio_licences.md).
- Why vendored: the package is installable only from GitHub, and its `__init__` imports the
  training code (pandas, scikit-learn, fvcore, librosa, torchaudio, timm). Inference needs none
  of them.
- Files: `spectttra.py` (tokenizer, positional encodings, transformer) and `model.py` (feature
  extractor and classifier), from `sonics/layers/*.py`, `sonics/models/spectttra.py` and
  `sonics/models/model.py`. Not vendored: augmentation, ViT, the timm and ConvNeXt variants,
  `hf_model.py`, training, metrics and the dataset code. Changes (each marked
  `music_rights_agent patch`):
  1. `timm` is not needed: `Mlp` is five lines, `DropPath` is the identity at inference, and
     `use_fused_attn()` is replaced by `F.scaled_dot_product_attention` (what timm picks);
  2. `torchaudio` is not needed: the mel filter bank and the Hann window are **the buffers stored
     in the checkpoint** (`ft_extractor.audio2melspec.mel_scale.fb`, `...spectrogram.window`),
     applied with `torch.stft`; the dB conversion and the normalisation are written out;
  3. `from_config` builds the model from the checkpoint's `config.json`; the weights are loaded
     **strictly** (upstream uses `strict=False`, which hides a wrong key) and with
     `torch.load(weights_only=True)` in `audio/detector.py`, from a pinned revision.
- The model repositories are listed, with revision and SHA-256 of each weight file, in
  `audio/constants.py`.
