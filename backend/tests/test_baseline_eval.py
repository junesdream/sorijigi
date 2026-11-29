"""evals/baseline_eval.py: the fault plan, the simple loop and the scoring. Fakes, no API calls."""

import asyncio

import baseline_eval as be
import pytest
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables.config import var_child_runnable_config
from run_cases import load_cases

from music_rights_agent.config import Settings
from music_rights_agent.graph import agent, retry
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.retry import is_transient
from music_rights_agent.graph.usage import record_usage
from music_rights_agent.rag import retriever
from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.track import TrackInput

CASE = next(c for c in load_cases(None) if c.id == "ai_persona_multi")
NODES = be.node_order(CASE)  # license_check, spotify, apple_music, soundcloud
THIRD = NODES[2]
TRACK = TrackInput(title="S", artist="A", ai_tool="suno", target_platforms=["spotify"],
                   monetize=True)


def unclear(check: str) -> Finding:
    return Finding(check=check, verdict="unclear", reasoning="r", monetization="unclear",
                   monetization_note="n")


# --- the fault plan ------------------------------------------------------------------------


def test_repeated_checks_are_the_runs_beyond_the_first() -> None:
    faults = be.Faults(THIRD)
    faults.executions.update({"license_check": 2, "spotify": 2, "apple_music": 2, "soundcloud": 1})
    assert faults.repeated == 3


async def test_the_3rd_checks_second_run_is_armed_and_nothing_else() -> None:
    faults, armed = be.Faults(THIRD), []

    async def original(check, sources, track):
        armed.append((check, be.ARMED.get()))
        return {}

    run = be.counting(original, faults)
    for check in ("license", "spotify", "apple_music", "apple_music", "soundcloud"):
        await run(check, [], TRACK)
    assert [a is not None for _, a in armed] == [False, False, False, True, False]
    assert faults.executions == {"license_check": 1, "spotify": 1, "apple_music": 2,
                                 "soundcloud": 1}
    assert be.ARMED.get() is None  # reset after every run


def test_the_transient_error_is_raised_once_while_armed_and_is_retryable() -> None:
    hits = [(Document(page_content="x"), 0.9)]
    search = be.failing_once(lambda query, sources, k=None: hits)
    assert search("q", ["s"]) == hits  # not armed
    faults = be.Faults(THIRD)
    token = be.ARMED.set(faults)
    try:
        with pytest.raises(Exception) as caught:
            search("q", ["s"])
        assert is_transient(caught.value) and faults.fired
        assert search("q", ["s"]) == hits  # the second call (a retry) goes through
    finally:
        be.ARMED.reset(token)


def test_inject_patches_the_nodes_and_the_search_and_restores_them() -> None:
    before = (license_node.run_check, platform_node.run_check, retriever.search_policy)
    with be.inject(be.Faults(THIRD)):
        assert license_node.run_check is platform_node.run_check
        assert license_node.run_check is not before[0]
        assert retriever.search_policy is not before[2]
    assert (license_node.run_check, platform_node.run_check, retriever.search_policy) == before


def test_the_simple_loop_runs_without_call_retries_and_restores_the_setting(monkeypatch) -> None:
    settings = Settings(_env_file=None, max_retries=2)
    monkeypatch.setattr(be, "get_settings", lambda: settings)
    with be.without_retries():
        assert settings.max_retries == 0
    assert settings.max_retries == 2


# --- the simple loop under the crash -------------------------------------------------------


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
        log.append((str(check), be.ARMED.get() is not None))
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


async def test_the_counting_wrapper_arms_nothing_without_the_tool_error() -> None:
    faults, armed = be.Faults(THIRD, tool_error=False), []

    async def original(check, sources, track):
        armed.append(be.ARMED.get())
        return {}

    run = be.counting(original, faults)
    for check in ("license", "spotify", "apple_music", "apple_music"):
        await run(check, [], TRACK)
    assert armed == [None] * 4 and faults.executions["apple_music"] == 2


def test_the_simple_arm_keeps_its_call_retries_unless_the_tool_error_is_injected(
    monkeypatch,
) -> None:
    settings = Settings(_env_file=None, max_retries=2)
    monkeypatch.setattr(be, "get_settings", lambda: settings)
    with be.simple_arm_settings(tool_error=False):
        assert settings.max_retries == 2  # crash only: the arms differ in checkpoints alone
    with be.simple_arm_settings(tool_error=True):
        assert settings.max_retries == 0  # crash+tool: no retry in the simple loop
    assert settings.max_retries == 2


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


# --- the retry is what makes the difference for the tool error -----------------------------


class SearchThenAnswer(BaseChatModel):
    """Calls search_policy first, answers with a Finding once it has the tool result."""

    @property
    def _llm_type(self) -> str:
        return "search-then-answer"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if any(isinstance(m, ToolMessage) for m in messages):
            message = AIMessage(content="", tool_calls=[{"name": "Finding", "id": "f", "args": {
                "check": "spotify", "verdict": "unclear", "reasoning": "from the model",
                "monetization": "unclear", "monetization_note": "n"}}])
        else:
            message = AIMessage(content="", tool_calls=[
                {"name": "search_policy", "id": "s", "args": {"query": "q"}}])
        return ChatResult(generations=[ChatGeneration(message=message)])


def use_agent(monkeypatch, max_retries: int) -> be.Faults:
    settings = lambda: Settings(  # noqa: E731
        _env_file=None, retry_initial_delay_s=0, max_retries=max_retries)
    doc = Document(page_content="Policy text.", metadata={
        "chunk_id": "s::1", "file": "s.md", "url": "https://s", "section": "Rules"})
    monkeypatch.setattr(agent, "get_llm", lambda: SearchThenAnswer())
    monkeypatch.setattr(agent, "get_settings", settings)
    monkeypatch.setattr(retry, "get_settings", settings)
    monkeypatch.setattr(retriever, "search_policy",
                        be.failing_once(lambda query, sources, k=None: [(doc, 0.9)]))
    agent._check_agent.cache_clear()
    return be.Faults("spotify")


@pytest.fixture(autouse=True)
def clear_agent_cache():
    yield
    agent._check_agent.cache_clear()


async def test_the_harness_retries_the_tool_error_and_the_check_succeeds(monkeypatch) -> None:
    faults = use_agent(monkeypatch, max_retries=2)
    token = be.ARMED.set(faults)
    try:
        update = await agent.run_check("spotify", ["spotify"], TRACK)
    finally:
        be.ARMED.reset(token)
    assert faults.fired and "errors" not in update
    assert update["findings"][0].reasoning == "from the model"


async def test_the_simple_loop_loses_the_check_to_the_same_tool_error(monkeypatch) -> None:
    faults = use_agent(monkeypatch, max_retries=0)
    token = be.ARMED.set(faults)
    try:
        update = await agent.run_check("spotify", ["spotify"], TRACK)
    finally:
        be.ARMED.reset(token)
    assert faults.fired and update["errors"] and update["findings"][0].reasoning != "from the model"
    assert update["findings"][0].verdict.value == "unclear"


async def test_the_simple_arm_survives_the_tool_error_without_a_graph_config(monkeypatch) -> None:
    """Regression (crash+tool): the failed check reaches run_check's error path, which asks
    LangGraph for the node attempt. The arm must not leave a runnable config without the graph's
    keys behind: that raised KeyError: 'configurable' and ended every simple run at once."""
    settings = Settings(_env_file=None, retry_initial_delay_s=0, max_retries=2)
    doc = Document(page_content="Policy text.", metadata={
        "chunk_id": "s::1", "file": "s.md", "url": "https://s", "section": "Rules"})
    monkeypatch.setattr(agent, "get_llm", lambda: SearchThenAnswer())
    for module in (agent, retry, be):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(retriever, "search_policy", lambda query, sources, k=None: [(doc, 0.9)])
    agent._check_agent.cache_clear()
    with be.simple_arm_settings(tool_error=True):  # no call retry: the tool error fails the check
        result = await be.run_simple(CASE, delay=0, tool_error=True)
    assert result.completed is False and result.repeated >= 1
    assert len(result.errors) == 1
    assert result.errors[0].startswith("apple_music: APIConnectionError")
    assert var_child_runnable_config.get() is None and be.ARM_USAGE.get() is None  # nothing left


# --- the summary ---------------------------------------------------------------------------


def test_the_summary_counts_completion_cost_repeats_and_time_per_arm() -> None:
    results = [
        be.ArmResult("harness", "a", True, 0.10, 1, 20.0),
        be.ArmResult("harness", "b", True, None, 1, 30.0),
        be.ArmResult("harness", "c", None, None, 0, 0.0),  # not tested: left out
        be.ArmResult("simple", "a", False, 0.20, 3, 40.0, ["x: boom"]),
        be.ArmResult("simple", "b", True, 0.25, 3, 50.0),
    ]
    s = be.summarize(results)
    assert s["harness"] == {"cases": 2, "completed": 2, "completion_pct": 100.0, "cost_usd": 0.1,
                            "cost_unknown": 1, "repeated_checks": 2, "seconds": 50.0}
    assert s["simple"] == {"cases": 2, "completed": 1, "completion_pct": 50.0, "cost_usd": 0.45,
                           "cost_unknown": 0, "repeated_checks": 6, "seconds": 90.0}


def test_the_report_prints_every_arm_and_the_summary(capsys) -> None:
    results = [be.ArmResult("harness", "a", True, 0.1, 1, 2.0),
               be.ArmResult("simple", "a", False, None, 3, 4.0, ["a: boom"])]
    be.print_report(results, be.summarize(results))
    out = capsys.readouterr().out
    assert "harness | a | yes | 1 | $0.1000" in out and "simple | a | NO | 3 | n/a" in out
    assert "simple: completion 0/1 = 0.0%" in out
