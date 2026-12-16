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

# Stage B, landmark fingerprints (audio/landmark.py, docs/evaluation/audio_landmark_spike.md)
LANDMARK_RATE = 11_025  # audfprint's analysis rate
LANDMARK_FRAME_S = 256 / LANDMARK_RATE  # one time step of a hash (its N_HOP)
LANDMARK_HASHBITS = 20  # 2^20 buckets of LANDMARK_DEPTH slots, uint32: 400 MB in RAM
LANDMARK_DEPTH = 100
LANDMARK_MAXTIME = 2**15  # frames: 760 s; longer audio would alias (audfprint's default: 380 s)
LANDMARK_DENSITY = 40.0  # landmarks per second; the spike used 20 (audfprint's default)
LANDMARK_MIN_COUNT = 5  # audfprint drops a match with fewer aligned hashes than this
LANDMARK_MIN_AUDIO_S = 3
VENDORED_AUDFPRINT_COMMIT = "cb03ba99feafd41b8874307f0f4e808a6ce34362"

# Stage A, AcoustID (audio/acoustid_lookup.py): the service is non-commercial only
ACOUSTID_URL = "https://api.acoustid.org/v2/"  # pyacoustid defaults to plain http
ACOUSTID_MAX_SECONDS = 120  # fpcalc fingerprints the first 120 s (pyacoustid's default)
ACOUSTID_TIMEOUT_S = 15.0
ACOUSTID_MIN_SCORE = 0.8  # a start; docs/evaluation/audio_acoustid.md measures it

# Bands of the audio check (audio/check_bands.py). Landmark: the lowest score that at most 1 % of
# the held-out negatives reach, by the length of the query (the density-40 held-out run,
# docs/evaluation/audio_landmark_spike.md section 7); high = twice that (the best negative of
# 327 scored 38, the full-length limit is 23). The limits were measured on a 361-track
# collection: a bigger collection raises them (docs/evaluation/audio_landmark_index.md).
LANDMARK_LIMITS = ((20.0, 8), (60.0, 10), (float("inf"), 23))  # (query shorter than s, limit)
ACOUSTID_HIGH = 0.90  # the lowest correct exact-copy hit was 0.85, the cut is 0.8 (above)

# The job API (api/audio_check.py)
AUDIO_JOB_QUEUE = 2  # jobs that may wait while one runs (each holds its upload in memory)
AUDIO_STAGE_TIMEOUT_S = 300.0  # one stage; a longer one is failed, not waited for
