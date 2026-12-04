"""Audio features. Importing this package does not import torch: only `embed` loads the model,
lazily, on the first embedding. AUDIO_MODE=light uses only `metadata` (mutagen, core install);
everything else here is imported only in AUDIO_MODE=full."""
