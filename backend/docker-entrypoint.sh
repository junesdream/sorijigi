#!/bin/sh
# Container start: prepare /app/data, build the policy index if it is missing or outdated, then
# run uvicorn. Arguments replace the server (docker run IMAGE python -m ... for a one-off job).
set -eu

DATA_DIR="${DATA_DIR:-/app/data}"

# As root (the container start): hand the volume to "app", then run this script again as "app".
if [ "$(id -u)" = "0" ]; then
    mkdir -p "$DATA_DIR"
    chown -R app:app "$DATA_DIR"
    exec setpriv --reuid=app --regid=app --init-groups "$0" "$@"
fi

# setpriv keeps root's HOME; libraries that write a cache need a home they can write to.
export HOME=/home/app
mkdir -p "$DATA_DIR"

# Policies (and audio references in the AUDIO=1 image) are part of the code: the image's copy wins
# over whatever the volume holds. The index below is rebuilt only if their hash changed.
rm -rf "$DATA_DIR/policies"
cp -R /opt/seed/policies "$DATA_DIR/policies"
if [ -d /opt/seed/audio_refs ]; then
    mkdir -p "$DATA_DIR/audio_refs"
    cp /opt/seed/audio_refs/* "$DATA_DIR/audio_refs/"
    export HF_HUB_OFFLINE=1  # the CLAP weights are baked into the image
fi

# Idempotent: "skipped" when the stored hash matches. A rebuild embeds the policies through
# OpenRouter, so OPENROUTER_API_KEY must be set on the first start and after a policy change.
python -m music_rights_agent.rag.ingest

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

# Retention (RUN_RETENTION_DAYS, default 90): delete old runs with their checkpoints at every
# server start (not for one-off jobs). A failure is logged and does not stop the server from
# starting (docs/design/security.md#retention).
python -m music_rights_agent.storage.retention || echo "retention: cleanup failed, see above" >&2

# One worker: the rate limit counters are in memory and SQLite is a single file.
# --proxy-headers + FORWARDED_ALLOW_IPS (default *) make the client IP come from X-Forwarded-For,
# which the per-IP rate limit needs behind Railway's proxy (docs/design/security.md). Only set
# FORWARDED_ALLOW_IPS=* where nothing but the proxy can reach the port.
exec uvicorn music_rights_agent.api.main:app \
    --host 0.0.0.0 --port "${PORT:-8000}" \
    --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}"
