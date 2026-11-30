"""evals/baseline_eval.py: the simple loop under the crash (restart, completion, cost).

Fake checks and fake models, no API calls. The fault plan is in test_baseline_faults.py.
"""

import asyncio

import baseline_eval as be
import baseline_faults as bf
import pytest
from baseline_helpers import CASE, unclear
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from music_rights_agent.graph import agent
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.usage import record_usage


def fake_node_functions(case):
    """Fake node functions that call run_check through the node modules, as the real nodes do."""

    def node(name):
        async def run(state):
            module = license_node if name == "license_check" else platform_node
            check = "license" if name == "license_check" else name
            return await module.run_check(check, [], state["track"])
        return name, run

    return [node(name) for name in be.node_order(case)]


@pytest.fixture
def fake_checks(monkeypatch):
    """Fake run_check (the original behind the fault wrapper); the 3rd check's first run hangs
    until the crash cuts it."""
    log: list[tuple[str, bool]] = []
    script = {"armed_errors": False}

    async def original(check, sources, track):
        log.append((str(check), bf.ARMED.get() is not None))
        if str(check) == "apple_music" and len([c for c, _ in log if c == "apple_music"]) == 1:
            await asyncio.sleep(10)  # the first run of the 3rd check: the crash cuts it
        errors = ["apple_music: boom"] if script["armed_errors"] and log[-1][1] else []
        return {"findings": [unclear(str(check))], **({"errors": errors} if errors else {})}

    monkeypatch.setattr(agent, "run_check", original)
    monkeypatch.setattr(be, "node_functions", fake_node_functions)
    return log, script


async def test_the_loop_starts_again_from_the_first_check_after_the_crash(fake_checks) -> None:
    log, _ = fake_checks
    result = await be.run_simple(CASE, delay=0)
    assert [c for c, _ in log] == ["license", "spotify", "apple_music",
                                   "license", "spotify", "apple_music", "soundcloud"]
    assert [armed for _, armed in log] == [False] * 5 + [True, False]  # 2nd run of the 3rd check
    assert result.repeated == 3  # two finished checks and the 3rd, run twice
    assert result.completed is True and result.errors == [] and result.arm == "simple"
    assert result.cost_usd == 0.0 and result.seconds > 0


async def test_a_failed_check_in_the_second_pass_means_not_completed(fake_checks) -> None:
    _, script = fake_checks
    script["armed_errors"] = True  # the tool error of the 3rd check is not retried
    result = await be.run_simple(CASE, delay=0)
    assert result.completed is False and result.errors == ["apple_music: boom"]


async def test_with_crash_only_nothing_is_armed_and_the_loop_completes(fake_checks) -> None:
    log, script = fake_checks
    script["armed_errors"] = True  # would fail the check if the tool error were injected
    result = await be.run_simple(CASE, delay=0, tool_error=False)
    assert [armed for _, armed in log] == [False] * 7
    assert result.completed is True and result.errors == [] and result.repeated == 3


class PricedModel(BaseChatModel):
    """Every call costs $0.01, reported as OpenRouter does (response_metadata.token_usage)."""

    @property
    def _llm_type(self) -> str:
        return "priced"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        message = AIMessage(content="x", response_metadata={
            "token_usage": {"cost": 0.01, "prompt_tokens": 1, "completion_tokens": 1}})
        return ChatResult(generations=[ChatGeneration(message=message)])


async def test_the_simple_arm_counts_the_cost_of_both_passes_incl_the_cancelled_check(
    monkeypatch,
) -> None:
    calls: list[str] = []

    async def original(check, sources, track):
        calls.append(str(check))
        with record_usage():  # like run_check: its own recorder must not hide the arm's
            await PricedModel().ainvoke("q")
        if str(check) == "apple_music" and calls.count("apple_music") == 1:
            await asyncio.sleep(10)  # the model call of the 3rd check is done, then the crash
        return {"findings": [unclear(str(check))]}

    monkeypatch.setattr(agent, "run_check", original)
    monkeypatch.setattr(be, "node_functions", fake_node_functions)
    # The crash comes 0.3 s after the 3rd check started: its model call (a few ms) is finished.
    # With delay 0 the cancel would hit the call in flight, which reports no cost.
    result = await be.run_simple(CASE, delay=0.3)
    assert len(calls) == 7  # 3 before the crash, 4 after the restart
    assert result.cost_usd == pytest.approx(0.07)  # a lower bound: in-flight calls are missing


class HangingModel(PricedModel):
    """A call that never finishes: the crash always cuts it in flight."""

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        await asyncio.Event().wait()


async def test_a_call_cut_in_flight_by_the_crash_is_missing_from_the_cost(monkeypatch) -> None:
    calls: list[str] = []

    async def original(check, sources, track):
        calls.append(str(check))
        first_third = str(check) == "apple_music" and calls.count("apple_music") == 1
        await (HangingModel() if first_third else PricedModel()).ainvoke("q")
        return {"findings": [unclear(str(check))]}

    monkeypatch.setattr(agent, "run_check", original)
    monkeypatch.setattr(be, "node_functions", fake_node_functions)
    result = await be.run_simple(CASE, delay=0)
    assert len(calls) == 7
    assert result.cost_usd == pytest.approx(0.06)  # 2 finished calls before + 4 after the crash
