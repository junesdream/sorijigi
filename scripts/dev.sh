#!/usr/bin/env bash
# Local start in one command: backend (http://localhost:8000) and frontend (http://localhost:3000).
#
#     scripts/dev.sh
#
# - backend/.env gets a generated AUTH_SECRET (and ACCESS_CODE, the invite code of the sign-up)
#   if it has none; the server refuses to start without them. Existing values are never changed.
# - The backend runs with the login on and the full audio check: AUDIO_MODE=check,
#   AUDIO_NONCOMMERCIAL=true (local only, never on the live service). The stage switches keep
#   their defaults: C (Demucs stems) auto, D/E (cover, melody) and F (detector) off.
# - `uv run --no-sync`: a plain `uv run` would sync and remove demucs and basic-pitch, which
#   backend/scripts/setup_audio.sh installs outside the lock. Run that script once first.
# - frontend/.env.local is created from .env.example if it is missing (the API on :8000).
# Ctrl+C stops both.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT/backend/.env"

for port in 8000 3000; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "port $port is in use: stop what runs there first (lsof -nP -iTCP:$port)" >&2
    exit 1
  fi
done

[ -f "$ENV_FILE" ] || cp "$ROOT/backend/.env.example" "$ENV_FILE"

# Append KEY=<random> to backend/.env unless the key is set there already.
ensure_secret() {
  local key="$1" bytes="$2"
  if ! grep -qE "^${key}=.+" "$ENV_FILE"; then
    printf '\n%s=%s\n' "$key" "$(openssl rand -base64 "$bytes" | tr -d '\n=+/')" >>"$ENV_FILE"
    echo "==> added a generated $key to backend/.env"
  fi
}
ensure_secret AUTH_SECRET 48
ensure_secret ACCESS_CODE 18

if [ ! -f "$ROOT/frontend/.env.local" ]; then
  cp "$ROOT/frontend/.env.example" "$ROOT/frontend/.env.local"
  echo "==> created frontend/.env.local from .env.example"
fi
[ -d "$ROOT/frontend/node_modules" ] || (cd "$ROOT/frontend" && npm install)

pids=()
cleanup() {
  trap - INT TERM EXIT
  # children first: npm starts next, uvicorn --reload starts a worker
  for pid in ${pids[@]+"${pids[@]}"}; do
    pkill -TERM -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

(
  cd "$ROOT/backend"
  # The process environment wins over backend/.env (pydantic-settings).
  AUTH_DISABLED=false AUDIO_MODE=check AUDIO_NONCOMMERCIAL=true \
    exec uv run --no-sync uvicorn music_rights_agent.api.main:app --reload --port 8000
) &
pids+=($!)

(cd "$ROOT/frontend" && exec npm run dev) &
pids+=($!)

echo "==> backend http://localhost:8000 (docs: /docs), frontend http://localhost:3000"
echo "    sign up with the invite code ACCESS_CODE from backend/.env, or log in"
# bash 3.2 (macOS) has no `wait -n`: stop both as soon as one of them ends.
while kill -0 "${pids[0]}" 2>/dev/null && kill -0 "${pids[1]}" 2>/dev/null; do sleep 1; done
echo "==> one of the servers stopped (see above); stopping the other" >&2
