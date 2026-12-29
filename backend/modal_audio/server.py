"""The Modal app of the audio check: one Server that runs the stages for `ModalWorker`.

    cd backend && uvx modal deploy modal_audio/server.py      # `uvx modal setup` once before

Settings come from the environment of the deploy shell (`AUDIO_MODAL_GPU`, ...) and from the Modal
secret `sorijigi-audio` (ACOUSTID_API_KEY and the AUDIO_* switches of the stages it runs).
docs/design/deploy_plan.md has the whole procedure, the volume to fill and the cost.

A Server (not a Function) on purpose: a Server has zero data retention for request and response
payloads; a Function keeps its inputs for up to 7 days. Modal's proxy checks the proxy token, so
the app inside has no login. stdout and stderr of a Server are kept as container logs: the code
inside logs no payloads, and uvicorn's access log is off.

NOT RUN against Modal from this repository (no Modal account or SDK was available when it was
written): the names below follow modal.com/docs/guide/servers and /docs/sdk/py/latest/App as read
on 17 December 2026. Check `modal deploy` and the first request before relying on it.
"""

import os
from pathlib import Path

import modal

APP_NAME = "sorijigi-audio"
DATA_VOLUME = "sorijigi-audio-data"  # landmark index, references, Hugging Face cache
GPU = os.environ.get("AUDIO_MODAL_GPU") or None  # "T4" or "L4" for stage C; unset: a CPU server
PORT = 8000
BACKEND_DIR = Path(__file__).resolve().parent.parent  # backend/, whatever the working directory

# torch first, from the default index (a CUDA build on Linux; pyproject.toml maps torch to the CPU
# wheel for `uv sync`, which a GPU container does not want). Then the project and the audio extras.
# demucs without its dependencies, like scripts/setup_audio.sh (its pins break the lock file).
EXTRAS = "audio,audio-acoustid,audio-detector,audio-stems"
image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libsndfile1", "libchromaprint-tools")  # soundfile; fpcalc (stage A)
    .uv_pip_install("torch>=2.5,<2.15")
    .add_local_dir(
        str(BACKEND_DIR), "/app", copy=True,
        ignore=[".venv", ".env", ".env.*", "tests", "evals", "scripts", "data/chroma", "data/*.db",
                "data/audio_refs/_cache", "data/audio_eval", "__pycache__", "**/__pycache__"],
    )
    .run_commands(f"cd /app && uv pip install --system '.[{EXTRAS}]' && "
                  "uv pip install --system --no-deps demucs==4.1.0")
    .env({
        "DATA_DIR": "/data", "HF_HOME": "/data/hf", "AUDIO_MODE": "check",
        "AUDIO_STAGE_TIMEOUT_S": "300",
    })
)
data = modal.Volume.from_name(DATA_VOLUME, create_if_missing=True)

app = modal.App(APP_NAME, image=image)


@app.server(
    port=PORT,
    gpu=GPU,
    cpu=1.0,  # one physical core (= 2 vCPU on Modal's price list); the cost estimate assumes it
    memory=8192,  # MiB: Demucs peaked at 2.9 GB on the CPU, CLAP and the landmark index add more
    volumes={"/data": data},
    secrets=[modal.Secret.from_name("sorijigi-audio")],
    min_containers=0,  # scale to zero: no cost while nobody checks a track
    max_containers=1,  # the backend runs one job at a time
    target_concurrency=1,
    max_concurrency=1,  # a second request is refused (429) and retried by the worker
    # Idle time is billed: 60 s warm after a job is cheap, 300 s costs about three times as much per
    # isolated job (docs/design/deploy_plan.md, section 2).
    scaledown_window=60,
    startup_timeout=600,  # the models load before the port opens
)
class AudioServer:
    @modal.enter()
    def start(self) -> None:
        import subprocess

        subprocess.Popen([
            "python", "-m", "uvicorn", "--factory",
            "music_rights_agent.audio.remote_server:build_app",
            "--host", "0.0.0.0", "--port", str(PORT), "--no-access-log",
        ])
