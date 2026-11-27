"""Collects token usage and OpenRouter's cost for all model calls made inside a check.

The recorder is registered as a LangChain callback through a context variable, so it sees the
model calls of the inner agent without being passed through any function. It also sees calls
that finished before a timeout or limit stopped the check. Costs are never estimated: only the
`cost` field returned by OpenRouter (in the response's `usage`) is summed.
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from langchain_core.tracers.context import register_configure_hook

from music_rights_agent.schemas.usage import NodeUsage


def _number(value: Any) -> int | float | None:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


class UsageRecorder(BaseCallbackHandler):
    run_inline = True  # update the totals before the model call returns

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self.calls_started = 0
        self.calls_priced = 0
        self.calls_completed = 0  # model calls that returned a message (no failed attempts)
        self.failed_attempts = 0  # failed model or tool calls (each retry attempt counts)
        self.tokens_in = 0
        self.tokens_out = 0
        self.known_cost_usd = 0.0

    def on_chat_model_start(self, serialized: Any, messages: Any, **kwargs: Any) -> None:
        with self._lock:
            self.calls_started += 1

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        with self._lock:
            self.failed_attempts += 1

    def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        with self._lock:
            self.failed_attempts += 1

    @property
    def retries(self) -> int:
        """Retried attempts in a run that ended with an error: every failure but the last."""
        return max(self.failed_attempts - 1, 0)

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        with self._lock:
            self.calls_completed += 1
        for generations in response.generations:
            for generation in generations:
                if isinstance(generation, ChatGeneration) and isinstance(
                    generation.message, AIMessage
                ):
                    self._add(generation.message, response.llm_output or {})

    def _add(self, message: AIMessage, llm_output: dict) -> None:
        # OpenRouter's raw usage object (incl. `cost`) is kept in response_metadata["token_usage"].
        raw = message.response_metadata.get("token_usage") or llm_output.get("token_usage") or {}
        meta = message.usage_metadata or {}
        tokens_in = _number(meta.get("input_tokens", raw.get("prompt_tokens"))) or 0
        tokens_out = _number(meta.get("output_tokens", raw.get("completion_tokens"))) or 0
        cost = _number(raw.get("cost"))
        with self._lock:
            self.tokens_in += int(tokens_in)
            self.tokens_out += int(tokens_out)
            if cost is not None:
                self.calls_priced += 1
                self.known_cost_usd += cost

    def include_earlier_calls(self, messages: list) -> None:
        """Add the model calls this run did not make itself.

        A node that is re-run after an interruption makes its inner agent continue from (or just
        return) its own checkpoint. The callbacks only see the calls made now, but the agent's
        messages still hold every earlier answer with its token usage and cost. Without this, a
        replayed check would report 0 tokens and 0.0 cost although it was paid for.
        """
        answers = [m for m in messages if isinstance(m, AIMessage)]
        with self._lock:
            earlier = answers[: max(len(answers) - self.calls_completed, 0)]
            self.calls_started += len(earlier)
        for message in earlier:  # chronological: the calls made now are the last ones
            self._add(message, {})

    def snapshot(self, node: str, duration_s: float) -> NodeUsage:
        with self._lock:
            # A call that started but delivered no cost (no cost field, error, cancelled by a
            # timeout) makes the node's cost unknown. No calls at all = nothing spent = 0.0.
            unpriced = self.calls_started - self.calls_priced
            return NodeUsage(
                node=node,
                tokens_in=self.tokens_in,
                tokens_out=self.tokens_out,
                cost_usd=self.known_cost_usd if unpriced <= 0 else None,
                duration_s=round(duration_s, 3),
            )


_recorder_var: ContextVar[UsageRecorder | None] = ContextVar("usage_recorder", default=None)
register_configure_hook(_recorder_var, inheritable=True)  # once, not per call


@contextmanager
def record_usage() -> Iterator[UsageRecorder]:
    """Record the model calls made in this block (including nested agent runs)."""
    recorder = UsageRecorder()
    token = _recorder_var.set(recorder)
    try:
        yield recorder
    finally:
        _recorder_var.reset(token)
