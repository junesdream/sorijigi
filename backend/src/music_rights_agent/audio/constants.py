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

# Stage F, SONICS (audio/detector.py, docs/evaluation/audio_detector.md). The weights are a pickle
# (pytorch_model.bin): only these revisions, SHA-256 checked, loaded with weights_only=True.
# Code and weights are MIT; the dataset (CC BY-NC) is not used.
SONICS_REPO = "awsaf49/sonics-spectttra-{variant}"
SONICS_VARIANTS = {  # variant: (model repository revision, SHA-256 of pytorch_model.bin)
    "alpha-120s": ("094b32a5545098a71c113f6ae9d5c55310564268",
                   "082df7e387041b654315656efb891c07f831dcb01f9c047b74d33b2777a8373b"),
    "beta-120s": ("cc49422a98b5b92700876c608d0f9cdf27214a3e",
                  "4c70035ad28941bd35941a0648b5e49cceefb169734c08386da4c6ea42223d2e"),
    "gamma-120s": ("57659d8cb04767893537bbeb89da973e2e5a0290",
                   "bd50a6f2f120d3911470933c0d2d7135f89b451e2446b42b3d96ecf7c8255371"),
}
SONICS_RATE = 16_000  # the models' sampling rate (config.json audio.sample_rate)
VENDORED_SONICS_COMMIT = "9156ffad151f797c71556923c4a02fa01fa8fc91"
# Chosen on the dev partition and fixed in this file BEFORE the one held-out run of
# evals/audio_detector_eval.py (docs/evaluation/audio_detector.md): the variant with the best dev
# AUC in the headline row (all three were near chance), and the lowest threshold at which at most
# 0.5 % of the 312 dev human tracks are flagged. The rates are those of the held-out run.
DETECTOR_VARIANT = "alpha-120s"
DETECTOR_THRESHOLD = 0.78  # a score at or above it is "flagged"
DETECTOR_RATES = {
    "evaluation": (
        "Measured on the held-out part of our frozen test set: 688 human tracks and 97 Suno tracks "
        "(v3.5 to v5.5), all as 16 kHz mono MP3 at 24 kbps. For better audio quality we have no "
        "human tracks, so false positives there are not measured."
    ),
    "human_tracks": 688, "human_flagged": 2, "false_positive_rate": 0.0029,
    "false_positive_upper95": 0.0091, "ai_tracks": 97, "ai_detected": 2, "detection_rate": 0.0206,
    "detection_lower95": 0.0025,
}

# --- Stage C: Demucs stems (audio/stems.py) ---------------------------------------------------
# The htdemucs model of the maintained repository adefossez/demucs (v4.1.0 hosts it on Hugging Face
# as safetensors: no pickle). Code is MIT; the weights' licence is unclear (MUSDB has research-only
# data), so the stage is `noncommercial`. Only this revision, SHA-256 checked, is loaded.
DEMUCS_REPO = "adefossez/HTDemucs"
DEMUCS_REVISION = "cbc8a9b1a87023b7fd74e7b3412e6321c0eab003"
DEMUCS_WEIGHTS = "955717e8.safetensors"  # the one model of the `htdemucs` bag
DEMUCS_SHA256 = "d9fa14133cfcc034a6758923bb3a8ca9f8dfd0b582134643bbf83f72c17576dd"
DEMUCS_RATE = 44_100  # the model's sampling rate
# Separating takes about as long as the audio on this CPU (measured: 120 s in 129 s, model load
# 18 s), and a stage has AUDIO_STAGE_TIMEOUT_S: only the first stretch of a longer upload is split.
DEMUCS_MAX_SECONDS = 120

# --- Stage E: melody (audio/melody.py) ---------------------------------------------------------
# Chosen on the dev partition (docs/evaluation/audio_cover.md), before the one held-out run.
MELODY_GAP_S = 0.08  # notes that start within this of each other are one onset: the top one stays
MELODY_CLIP = 2  # a step of more than +-2 semitones counts as +-2 (a contour, not exact intervals)

# --- Stage D: cover and harmony (audio/cover.py, docs/evaluation/audio_cover.md) ----------------
COVER_RATE = 16_000  # the references are a 16 kHz pack
COVER_FRAME = 4096  # HPCP frame (0.26 s) and hop (0.13 s)
COVER_HOP = 2048
COVER_POOL = 4  # frames averaged into one: 0.51 s per chroma frame
COVER_STACK = 5  # chroma frames stacked into one feature of the cross-similarity (2.6 s)
COVER_MAX_SECONDS = 90  # the first stretch of an upload that is searched
# The z (robust standard deviations above the other references' median) that at most 1 % of the
# negatives exceed, per way (D: harmony; E: melody alone; D+E: the sum of both).
# COVER_LIMITS_DEV: fixed from the 177 dev negatives (135 references) BEFORE the one held-out run
# of evals/audio_cover_eval.py, which used these and had 5.5 % false alarms on 327 held-out
# negatives (361 references): the limit grows with the number of references.
# COVER_LIMITS: what the bands use, taken from those held-out negatives AFTER that run, so it is
# calibrated on them and no longer an unbiased estimate (docs/evaluation/audio_cover.md). It is
# valid for about 361 references; re-derive it at another size. A hit is "high" from
# COVER_HIGH_MARGIN above it (the best held-out negative reached the limit plus 6.7).
COVER_LIMITS_DEV = {"D": 6.47, "E": 3.14, "D+E": 6.77}
COVER_LIMITS = {"D": 7.9, "E": 7.22, "D+E": 13.12}
COVER_HIGH_MARGIN = 7.0
