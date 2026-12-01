"""config.export_langsmith_env: LANGSMITH_* of the .env file reach os.environ, real env wins."""

import os

from music_rights_agent.config import export_langsmith_env


def unset(monkeypatch, *names: str) -> None:
    """Make the variables absent and let monkeypatch remove them again after the test."""
    for name in names:
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)


def test_only_langsmith_entries_of_the_file_reach_the_environment(tmp_path, monkeypatch) -> None:
    unset(monkeypatch, "LANGSMITH_API_KEY", "LANGSMITH_PROJECT", "ACCESS_CODE")
    env_file = tmp_path / ".env"
    env_file.write_text("LANGSMITH_API_KEY=ls-test\nLANGSMITH_PROJECT=demo\nACCESS_CODE=x\n")
    export_langsmith_env(env_file)
    assert os.environ["LANGSMITH_API_KEY"] == "ls-test"
    assert os.environ["LANGSMITH_PROJECT"] == "demo"
    assert "ACCESS_CODE" not in os.environ  # the rest of the file stays with Settings


def test_a_variable_that_is_already_set_wins_over_the_file(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    env_file = tmp_path / ".env"
    env_file.write_text("LANGSMITH_TRACING=true\n")
    export_langsmith_env(env_file)
    assert os.environ["LANGSMITH_TRACING"] == "false"


def test_empty_values_and_a_missing_file_change_nothing(tmp_path, monkeypatch) -> None:
    unset(monkeypatch, "LANGSMITH_API_KEY")
    env_file = tmp_path / ".env"
    env_file.write_text("LANGSMITH_API_KEY=\n")
    export_langsmith_env(env_file)
    export_langsmith_env(tmp_path / "missing.env")
    assert "LANGSMITH_API_KEY" not in os.environ
