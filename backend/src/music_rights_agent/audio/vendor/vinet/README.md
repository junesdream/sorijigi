# Discogs-VINet (vendored, inference only)

Musical version (cover song) identification network, from "Discogs-VI: A Musical Version
Identification Dataset Based on Public Editorial Metadata" (Araz et al., ISMIR 2024), as
submitted to MIREX 2024 (`Discogs-VINet-MIREX-full_set`).

- Source: https://github.com/raraz15/Discogs-VINet, commit
  `7975d06eafec59347560893ae9ffb296be608c41` (12 August 2025).
- License: MIT, Copyright (c) 2024 Recep Oğuz Araz (`LICENSE`). The weights sit in the same
  repository under the same license, but **the model was trained on Discogs-VI-YT, audio from
  YouTube**: it is used only behind `AUDIO_NONCOMMERCIAL`, like stage D.
- Files: `cqtnet.py` holds `CQTNet` (`model/nets/cqtnet.py`), the `Linear` wrapper
  (`model/nets/aux.py`) and `l2_normalize` (`utilities/tensor_op.py`), only the options the
  checkpoint's config uses (`CONV_CHANNEL` 40, `NORMALIZATION` bn, `POOLING` adaptive_max,
  `PROJECTION` linear, `EMBEDDING_SIZE` 512). The layer order and the module names are upstream's,
  so the checkpoint's keys load **strictly**. Not vendored: IBN, GeM, SoftPool, training, mining,
  the dataset code. Changes (each marked `music_rights_agent patch`): the options above are fixed
  instead of chosen by string.
- The features (CQT with librosa, as upstream's `InferenceDataset`) are in `audio/vinet.py`. The
  checkpoint is a pickle: it is downloaded from the pinned commit, its SHA-256 is checked
  (`audio/constants.py`) and it is read with `torch.load(weights_only=True)`.
