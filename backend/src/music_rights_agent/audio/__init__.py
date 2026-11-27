"""Audio similarity hint. Importing this package does not import torch: only `embed` loads the
model, lazily, on the first embedding. Nothing here is imported unless AUDIO_ENABLED is true."""
