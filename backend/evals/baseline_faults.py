"""The fault plan of the baseline eval (evals/baseline_eval.py): crash counting, the transient
tool error and the settings of the simple arm. Eval-only wrappers; the product code is unchanged.
"""

from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, field

import httpx
import openai
from langchain_core.tracers.context import register_configure_hook

from music_rights_agent.config import get_settings
from music_rights_agent.graph import agent
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.usage import UsageRecorder
from music_rights_agent.rag import retriever


@dataclass
class Faults:
    """The fault plan of one arm and one case, and what happened."""

    third: str  # the node that is running when the crash comes, and that gets the tool error
    tool_error: bool = True  # also inject the transient tool error (--faults crash+tool)
    executions: Counter = field(default_factory=Counter)  # check runs per node (retries too)
    fired: bool = False  # the transient tool error was raised

    @property
    def repeated(self) -> int:
        return sum(n - 1 for n in self.executions.values() if n > 1)


ARMED: ContextVar[Faults | None] = ContextVar("baseline_transient_armed", default=None)

# The simple arm's usage recorder reaches every model call as a callback through its own context
# variable (the hook way of graph/usage.py), so run_check's own record_usage() cannot hide it.
# Not through var_child_runnable_config: a config without the graph's keys breaks get_runtime()
# in run_check's error path (KeyError: 'configurable'); outside a graph there must be none.
ARM_USAGE: ContextVar[UsageRecorder | None] = ContextVar("baseline_arm_usage", default=None)
register_configure_hook(ARM_USAGE, inheritable=True)


def transient_error() -> Exception:
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    return openai.APIConnectionError(request=request)  # is_transient(...) is True


def counting(original: Callable, faults: Faults) -> Callable:
    """run_check that counts the runs per node and, with faults.tool_error, arms the transient
    tool error for the 3rd node's run after the crash (its 2nd run)."""

    async def run_check(check, sources, track):
        node = "license_check" if check == "license" else str(check)
        faults.executions[node] += 1
        after_crash = node == faults.third and faults.executions[node] >= 2
        token = ARMED.set(faults if after_crash and faults.tool_error else None)
        try:
            return await original(check, sources, track)
        finally:
            ARMED.reset(token)

    return run_check


def failing_once(original: Callable) -> Callable:
    """search_policy that raises one transient error while a check run is armed."""

    def search(query, sources, k=None):
        faults = ARMED.get()
        if faults is not None and not faults.fired:
            faults.fired = True
            raise transient_error()
        return original(query, sources, k)

    return search


@contextmanager
def inject(faults: Faults) -> Iterator[None]:
    saved = (license_node.run_check, platform_node.run_check, retriever.search_policy)
    counted = counting(agent.run_check, faults)
    license_node.run_check = platform_node.run_check = counted
    retriever.search_policy = failing_once(saved[2])
    try:
        yield
    finally:
        license_node.run_check, platform_node.run_check, retriever.search_policy = saved


@contextmanager
def without_retries() -> Iterator[None]:
    """The simple loop's agent has no call retry (the node retry only exists in the graph)."""
    settings = get_settings()
    saved = settings.max_retries
    settings.max_retries = 0
    agent._check_agent.cache_clear()
    agent._fixed_agent.cache_clear()
    try:
        yield
    finally:
        settings.max_retries = saved
        agent._check_agent.cache_clear()
        agent._fixed_agent.cache_clear()


def simple_arm_settings(tool_error: bool) -> AbstractContextManager[None]:
    """Without the tool error the simple loop keeps its call retries, so that the arms differ
    only in checkpoint and resume; with it, the loop has no retry (the retry effect)."""
    return without_retries() if tool_error else nullcontext()
