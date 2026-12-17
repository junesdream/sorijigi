#!/usr/bin/env bash
# One command for everything the audio features need (local development):
#
#     cd backend && scripts/setup_audio.sh [--install-fpcalc] [--check]
#
# 1. uv sync with every audio extra (audio: CLAP and the check; audio-build: pyarrow for the
#    shards; audio-spike, audio-eval, audio-synth: the spikes, charts and the synthetic eval cases;
#    audio-acoustid: pyacoustid; audio-detector: soxr; audio-stems: what demucs imports; audio-cover:
#    essentia, AGPL, stage D).
# 2. basic-pitch and demucs, installed AFTER the sync and without their dependencies: basic-pitch
#    requires TensorFlow (no wheel for Python 3.12 on macOS), demucs 4.1 pins numpy<2 on Intel
#    Macs; either makes the lock unsolvable, so neither is in pyproject.toml. Every later plain `uv sync` removes them again: run this script (or
#    `uv run --extra ...`, which does not remove anything) instead of a bare `uv sync`.
# 3. fpcalc (Chromaprint, stage A): checked; --install-fpcalc runs `brew install chromaprint`.
# 4. a check that every package imports, and what is still to do (index, references, .env).
#
# --check only does 3 and 4. Nothing here needs the network except the installs.
set -euo pipefail
cd "$(dirname "$0")/.."

EXTRAS=(audio audio-build audio-spike audio-eval audio-synth audio-acoustid audio-detector audio-stems audio-cover)
BASIC_PITCH="basic-pitch==0.4.0"
DEMUCS="demucs==4.1.0"
INSTALL_FPCALC=0
CHECK_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --install-fpcalc) INSTALL_FPCALC=1 ;;
    --check) CHECK_ONLY=1 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

command -v uv >/dev/null || { echo "uv is not installed (https://docs.astral.sh/uv/)" >&2; exit 1; }

if [ "$CHECK_ONLY" -eq 0 ]; then
  flags=()
  for extra in "${EXTRAS[@]}"; do flags+=(--extra "$extra"); done
  echo "==> uv sync ${flags[*]}"
  uv sync "${flags[@]}"
  echo "==> $BASIC_PITCH (no dependencies: its TensorFlow requirement is skipped)"
  uv pip install --no-deps "$BASIC_PITCH"
  echo "==> $DEMUCS (no dependencies: v4.1 pins numpy<2 on Intel Macs, which breaks the lock;"
  echo "    what its inference path needs is in the audio-stems extra)"
  uv pip install --no-deps "$DEMUCS"
fi

if ! command -v fpcalc >/dev/null; then
  if [ "$INSTALL_FPCALC" -eq 1 ] && command -v brew >/dev/null; then
    echo "==> brew install chromaprint"
    brew install chromaprint
  fi
fi

missing=0
echo "==> checking the packages"
# module name : what to install if it is missing
checks=(
  "soundfile:audio" "scipy:audio" "torch:audio" "transformers:audio" "chromadb:core"
  "pyarrow:audio-build" "librosa:audio-spike" "matplotlib:audio-eval"
  "onnxruntime:audio-synth" "pretty_midi:audio-synth" "basic_pitch:basic-pitch (this script)"
  "acoustid:audio-acoustid" "soxr:audio-detector" "huggingface_hub:audio"
  "julius:audio-stems" "einops:audio-stems" "demucs:demucs (this script)"
  "essentia:audio-cover"
)
for entry in "${checks[@]}"; do
  module="${entry%%:*}"; source="${entry#*:}"
  if uv run --no-sync python -c "import $module" 2>/dev/null; then
    echo "  ok       $module"
  else
    echo "  MISSING  $module  ($source)"; missing=1
  fi
done
if command -v fpcalc >/dev/null; then
  echo "  ok       fpcalc ($(fpcalc -version | head -1))"
else
  echo "  MISSING  fpcalc  (stage A: brew install chromaprint, or re-run with --install-fpcalc;"
  echo "                   Linux: apt install libchromaprint-tools)"
  missing=1
fi

echo
echo "Still to do, once:"
[ -f data/audio_refs/embeddings.npy ] || echo "  - references of the style stage:  python scripts/build_audio_refs.py"
[ -f data/audio_landmark/index.json ] || echo "  - landmark index (stage B):       python scripts/landmark_index.py build"
[ -f data/audio_landmark/references.json ] || echo "  - its descriptions:               python scripts/landmark_index.py references"
[ -f data/audio_cover/chroma.npz ] || echo "  - stage D index (AUDIO_COVER=true):    python scripts/cover_index.py build"
ls "${HF_HOME:-$HOME/.cache/huggingface}"/hub/models--awsaf49--sonics-spectttra-* >/dev/null 2>&1 \
  || echo "  - stage F weights (75 MB, hash-checked):  python -m music_rights_agent.audio.detector"
echo "  - .env:  AUDIO_MODE=check   AUDIO_NONCOMMERCIAL=true   ACOUSTID_API_KEY=...   (stage A)"
echo "           AUDIO_NONCOMMERCIAL also switches on stage C (Demucs, with AUDIO_STEMS); AUDIO_DETECTOR=true
           stage F; AUDIO_COVER=true stage D (Essentia)"
exit "$missing"
