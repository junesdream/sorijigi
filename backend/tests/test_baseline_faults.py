"""evals/baseline_faults.py: the fault plan, the transient tool error, the simple arm's settings.

Fakes, no API calls. The simple loop under the crash is in test_baseline_simple_loop.py.
"""

import baseline_faults as bf
import pytest
from baseline_helpers import THIRD, TRACK
from langchain_core.documents import Document

from music_rights_agent.config import Settings
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.retry import is_transient
from music_rights_agent.rag import retriever


def test_repeated_checks_are_the_runs_beyond_the_first() -> None:
    faults = bf.Faults(THIRD)
    faults.executions.update({"license_check": 2, "spotify": 2, "apple_music": 2, "soundcloud": 1})
    assert faults.repeated == 3


async def test_the_3rd_checks_second_run_is_armed_and_nothing_else() -> None:
    faults, armed = bf.Faults(THIRD), []

    async def original(check, sources, track):
        armed.append((check, bf.ARMED.get()))
        return {}

    run = bf.counting(original, faults)
    for check in ("license", "spotify", "apple_music", "apple_music", "soundcloud"):
        await run(check, [], TRACK)
    assert [a is not None for _, a in armed] == [False, False, False, True, False]
    assert faults.executions == {"license_check": 1, "spotify": 1, "apple_music": 2,
                                 "soundcloud": 1}
    assert bf.ARMED.get() is None  # reset after every run


async def test_the_counting_wrapper_arms_nothing_without_the_tool_error() -> None:
    faults, armed = bf.Faults(THIRD, tool_error=False), []

    async def original(check, sources, track):
        armed.append(bf.ARMED.get())
        return {}

    run = bf.counting(original, faults)
    for check in ("license", "spotify", "apple_music", "apple_music"):
        await run(check, [], TRACK)
    assert armed == [None] * 4 and faults.executions["apple_music"] == 2


def test_the_transient_error_is_raised_once_while_armed_and_is_retryable() -> None:
    hits = [(Document(page_content="x"), 0.9)]
    search = bf.failing_once(lambda query, sources, k=None: hits)
    assert search("q", ["s"]) == hits  # not armed
    faults = bf.Faults(THIRD)
    token = bf.ARMED.set(faults)
    try:
        with pytest.raises(Exception) as caught:
            search("q", ["s"])
        assert is_transient(caught.value) and faults.fired
        assert search("q", ["s"]) == hits  # the second call (a retry) goes through
    finally:
        bf.ARMED.reset(token)


def test_inject_patches_the_nodes_and_the_search_and_restores_them() -> None:
    before = (license_node.run_check, platform_node.run_check, retriever.search_policy)
    with bf.inject(bf.Faults(THIRD)):
        assert license_node.run_check is platform_node.run_check
        assert license_node.run_check is not before[0]
        assert retriever.search_policy is not before[2]
    assert (license_node.run_check, platform_node.run_check, retriever.search_policy) == before


def test_the_simple_loop_runs_without_call_retries_and_restores_the_setting(monkeypatch) -> None:
    settings = Settings(_env_file=None, max_retries=2)
    monkeypatch.setattr(bf, "get_settings", lambda: settings)
    with bf.without_retries():
        assert settings.max_retries == 0
    assert settings.max_retries == 2


def test_the_simple_arm_keeps_its_call_retries_unless_the_tool_error_is_injected(
    monkeypatch,
) -> None:
    settings = Settings(_env_file=None, max_retries=2)
    monkeypatch.setattr(bf, "get_settings", lambda: settings)
    with bf.simple_arm_settings(tool_error=False):
        assert settings.max_retries == 2  # crash only: the arms differ in checkpoints alone
    with bf.simple_arm_settings(tool_error=True):
        assert settings.max_retries == 0  # crash+tool: no retry in the simple loop
    assert settings.max_retries == 2
