"""Model and audio constants shared by the embedding pipeline, the build script and the tests.
No imports: usable without the audio extra."""

MODEL_ID = "laion/clap-htsat-unfused"
# Pinned commit of the LAION repo. The weights are a pickle (pytorch_model.bin): never load an
# unpinned or other repository (docs/design/security.md).
MODEL_REVISION = "8fa0f1c6d0433df6e97c127f64b2a1d6c0dcda8a"

REF_RATE = 16_000  # the reference audio is a 16 kHz pack; uploads take the same round trip
MODEL_RATE = 48_000  # CLAP's sampling rate
WINDOW_S = 10  # CLAP's input length
MIN_TAIL_S = 5  # a shorter last window is dropped
MAX_WINDOWS = 12  # long songs: windows spread evenly over the whole track
MIN_AUDIO_S = 2
EMBEDDING_DIM = 512
