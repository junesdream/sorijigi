# syntax=docker/dockerfile:1
# Backend image for Railway (or any Docker host). Build context = this folder (backend/).
#
#   docker build -t music-rights-agent .                    # core: API + policy RAG, no audio
#   docker build --build-arg AUDIO=1 -t music-rights-agent-audio .
#       + audio similarity: CPU torch and the CLAP weights baked in, about +1.6 GB, 2 GB RAM or more
#
# Data lives in /app/data (mount a volume there: SQLite checkpoints + runs, Chroma index). No
# VOLUME instruction on purpose: Railway rejects it and attaches its volume in the service settings.
# The policies (and, with AUDIO=1, the audio references) ship in the image under /opt/seed and are
# copied into the volume at start, so a volume mounted over /app/data never hides them.

ARG PYTHON_VERSION=3.12

# ---- build: dependencies and the project into /app/.venv ------------------------------------
FROM python:${PYTHON_VERSION}-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.12.17 /uv /usr/local/bin/uv

ARG AUDIO=0
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app

# Dependencies first: this layer is cached until pyproject.toml or uv.lock change.
COPY pyproject.toml uv.lock README.md ./
RUN if [ "$AUDIO" = "1" ]; then EXTRA="--extra audio"; else EXTRA=""; fi \
    && uv sync --frozen --no-dev --no-install-project $EXTRA

# The project itself, installed (not editable), so the runtime stage needs only the venv.
COPY src ./src
RUN if [ "$AUDIO" = "1" ]; then EXTRA="--extra audio"; else EXTRA=""; fi \
    && uv sync --frozen --no-dev --no-editable $EXTRA

# CLAP weights at the pinned revision (audio/constants.py), loaded the way audio/embed.py loads
# them, so the container needs no download (and no network) at start.
RUN mkdir -p /opt/hf \
    && if [ "$AUDIO" = "1" ]; then \
         HF_HOME=/opt/hf /app/.venv/bin/python -c "\
from transformers import ClapFeatureExtractor, ClapModel; \
from music_rights_agent.audio.constants import MODEL_ID, MODEL_REVISION; \
ClapModel.from_pretrained(MODEL_ID, revision=MODEL_REVISION); \
ClapFeatureExtractor.from_pretrained(MODEL_ID, revision=MODEL_REVISION)"; \
       fi

# What the entrypoint copies into the data volume.
COPY data/policies /seed/policies
COPY data/audio_refs /tmp/audio_refs
RUN if [ "$AUDIO" = "1" ]; then mkdir -p /seed/audio_refs \
    && cp /tmp/audio_refs/manifest.json /tmp/audio_refs/embeddings.npy /tmp/audio_refs/mean.npy \
       /seed/audio_refs/; fi

# ---- runtime ----------------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim-bookworm

# The server process runs as "app" (uid 10001). The container starts as root only so that the
# entrypoint can give that user the mounted volume (volumes are mounted root-owned), then it drops
# to "app" with setpriv before anything else runs.
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app

ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATA_DIR=/app/data \
    HF_HOME=/opt/hf \
    FORWARDED_ALLOW_IPS=*
WORKDIR /app

COPY --from=build /app/.venv /app/.venv
COPY --from=build /opt/hf /opt/hf
COPY --from=build /seed /opt/seed
COPY --chmod=0755 docker-entrypoint.sh /app/docker-entrypoint.sh

# Railway sets PORT; locally it defaults to 8000. Railway ignores HEALTHCHECK: set the health
# check path to /health in the service settings.
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request as u; p = os.environ.get('PORT', '8000'); \
u.urlopen('http://127.0.0.1:%s/health' % p, timeout=3)"]

ENTRYPOINT ["/app/docker-entrypoint.sh"]
