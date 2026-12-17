"""scripts/setup_audio.sh: it is valid shell, it names every audio extra of pyproject.toml, and
it installs basic-pitch after the sync (a sync removes it). The script itself is not run here:
it installs packages."""

import subprocess
import tomllib
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts/setup_audio.sh"


def audio_extras() -> set[str]:
    pyproject = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))
    return {e for e in pyproject["project"]["optional-dependencies"] if e.startswith("audio")}


def listed_extras() -> set[str]:
    line = next(x for x in SCRIPT.read_text().splitlines() if x.startswith("EXTRAS=("))
    return set(line.removeprefix("EXTRAS=(").removesuffix(")").split())


def test_the_script_is_valid_shell_and_executable() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)]).returncode == 0
    assert SCRIPT.stat().st_mode & 0o111


def test_every_audio_extra_of_pyproject_is_installed_by_the_script() -> None:
    assert listed_extras() == audio_extras()  # a new extra must be added to the script


def test_basic_pitch_is_installed_after_the_sync_and_without_dependencies() -> None:
    text = SCRIPT.read_text()
    sync = text.index('uv sync "${flags[@]}"')
    pip = text.index('uv pip install --no-deps "$BASIC_PITCH"')
    assert sync < pip  # a sync after it would remove it again
    assert 'BASIC_PITCH="basic-pitch==0.4.0"' in text


def test_demucs_is_installed_after_the_sync_without_dependencies_and_pinned() -> None:
    text = SCRIPT.read_text()
    sync = text.index('uv sync "${flags[@]}"')
    pip = text.index('uv pip install --no-deps "$DEMUCS"')
    assert sync < pip  # a sync after it would remove it again
    assert 'DEMUCS="demucs==4.1.0"' in text
    assert "demucs" not in (BACKEND / "pyproject.toml").read_text().split("[project.optional")[0]


def test_the_pinned_basic_pitch_matches_the_one_the_synthetic_eval_documents() -> None:
    pyproject = (BACKEND / "pyproject.toml").read_text()
    assert "basic-pitch==0.4.0" in pyproject  # the comment next to the audio-synth extra


def test_help_and_unknown_options_do_not_install_anything() -> None:
    helped = subprocess.run([str(SCRIPT), "--help"], capture_output=True, text=True)
    assert helped.returncode == 0 and "setup_audio.sh" in helped.stdout
    unknown = subprocess.run([str(SCRIPT), "--nope"], capture_output=True, text=True)
    assert unknown.returncode == 2 and "unknown option" in unknown.stderr
