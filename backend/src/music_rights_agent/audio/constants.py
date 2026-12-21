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
# 2^21 buckets of LANDMARK_DEPTH slots, uint32: 800 MB in RAM. The whole audited FMA pack (5,825
# tracks) drops 13.5 % of its hashes into full buckets (docs/evaluation/audio_landmark_index.md).
LANDMARK_HASHBITS = 21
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

# Stage A2, a commercial recognition service (audio/recognition.py, research and terms:
# docs/evaluation/audio_recognition_apis.md). AudD's standard endpoint reads the first 12 s of
# what it gets (one request each, $5 per 1,000 on its smallest plan), so the stage sends a few
# 12 s excerpts, never the file: at these places of the track, as 16-bit mono WAV at 22.05 kHz
# (about 0.5 MB each; the endpoint takes up to 10 MB). No score comes back, so no band.
AUDD_URL = "https://api.audd.io/"
RECOGNITION_EXCERPT_S = 12.0
RECOGNITION_AT = (0.2, 0.5, 0.8)  # share of the track where an excerpt starts (3 requests)
RECOGNITION_RATE = 22050
RECOGNITION_MIN_S = 3.0  # shorter audio is not sent (AudD: "the audio file is too small")
RECOGNITION_TIMEOUT_S = 20.0

# Bands of the audio check (audio/check_bands.py). Landmark: the lowest score that at most 1 % of
# the held-out negatives reach, by the length of the query; high = twice that. Measured on the
# production index, the whole audited pack (5,825 tracks; held-out run of
# evals/audio_landmark_eval.py --index, docs/evaluation/audio_landmark_index.md section 6):
# full length 30 (361 tracks: 23), 30 s 11 (10). Under 20 s the negatives cut to 10 s and 5 s gave
# no match at all at that rate, so the limit is the matcher's own floor, LANDMARK_MIN_COUNT (5;
# 361 tracks: 8). The four strongest negatives share audio with a pack track (an instrumental, a
# remix), so the full-length limit is conservative.
LANDMARK_LIMITS = ((20.0, 5), (60.0, 11), (float("inf"), 30))  # (query shorter than s, limit)
# Stage G against its own set (data/audio_style, the landmark index's tracks): (high, low) band
# limits of the top-1 score, or None for no bands. Bar G (evals/audio_set_bars.py) gives bands
# only when copies are told from unrelated songs with an AUC >= 0.90 at the size users see. The
# dev AUC was 0.79 at 496 references and 0.69 at 5,825 (evals/audio_style_eval.py,
# docs/evaluation/audio_style.md): unrelated songs reach a median of 0.85 there. So the hits are
# shown as the nearest references, without a strength.
STYLE_BAND_LIMITS: tuple[float, float] | None = None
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

# --- Stage D v2: neural cover model (audio/vinet.py, docs/evaluation/audio_cover_vinet.md) -----
# Discogs-VINet (MIREX 2024 checkpoint), MIT, trained on YouTube audio: non-commercial flag.
# The checkpoint is a pickle: only from this commit, with this SHA-256, weights_only=True.
VINET_COMMIT = "7975d06eafec59347560893ae9ffb296be608c41"
VINET_URL = (
    "https://raw.githubusercontent.com/raraz15/Discogs-VINet/{commit}/logs/checkpoints/"
    "Discogs-VINet-MIREX-full_set/model_checkpoint.pth"
)
# The checkpoint's git blob in that commit is 38d3439 (checked when it was pinned).
VINET_SHA256 = "c203dc85b6bd79a05d9927ebe9cdd8e2fe0d330e85a3ae3f75249c873bc56416"
VINET_RATE = 22_050  # upstream's InferenceDataset: CQT at 22.05 kHz, hop 512, 84 bins, 12/octave
VINET_HOP = 512
VINET_BINS = 84
VINET_DOWNSAMPLE = 20  # CQT frames averaged into one (0.46 s)
VINET_CONTEXT = 7600  # CQT frames a shorter input is zero-padded to (176 s), as upstream
VINET_CHUNK_S = 60  # reference chunks for the "chunk" way (a cover may be one part of a song)
VINET_CHUNK_HOP_S = 30
# Chosen on the dev partition by evals/audio_vinet_eval.py before its one held-out run: the way
# with the most covers found (chunk_z: 1 of 12; the others 0 of 12) and its 1 % limit.
VINET_WAY = "chunk_z"
VINET_LIMIT_DEV = 4.2953
