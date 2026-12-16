"""Runs one check and returns a verified Finding as a state update.

retrieval_mode=agent (default): a tool-calling agent writes its own search queries.
retrieval_mode=fixed: two fixed searches run first (graph/fixed_search.py) and the model answers
with a structured-output call and no tool. Prompt, limits, error handling and code checks are the
same.

Every check is limited in model calls, search calls and time, retries transient errors, and sees
the track data with emails, credit card numbers and IP addresses redacted. Hitting a limit or a
failure never crashes the graph: the check becomes an "unclear" finding with a note, and the
reason is recorded in errors.
"""

import asyncio
import logging
import time
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    PIIMiddleware,
    ToolCallLimitMiddleware,
    ToolRetryMiddleware,
)
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain.agents.structured_output import ProviderStrategy, ToolStrategy
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.runtime import get_runtime

from music_rights_agent.config import get_settings
from music_rights_agent.graph import fixed_search
from music_rights_agent.graph.checks import (
    reconcile_monetization,
    reconcile_verdict,
    verify_citations,
)
from music_rights_agent.graph.prompts import (
    CHECK_SYSTEM_PROMPT,
    FIXED_SYSTEM_PROMPT,
    build_check_message,
)
from music_rights_agent.graph.retry import NODE_MAX_ATTEMPTS, is_transient
from music_rights_agent.graph.tools import make_search_tool
from music_rights_agent.graph.usage import record_usage
from music_rights_agent.llm import get_llm
from music_rights_agent.notes import text
from music_rights_agent.schemas.report import CHECK_ERROR_MAX_LENGTH, Check, Finding, Verdict
from music_rights_agent.schemas.track import Language, TrackInput

SEARCH_TOOL = "search_policy"
# What the report and the UI say about a check that failed unexpectedly. The exception text
# itself (provider messages, request details) stays in the server log.
FAILED_NOTE = text("failed")  # English; run_check writes the text of the run's language
logger = logging.getLogger(__name__)


# What the provider reports when it, not the model, ended the answer: OpenAI's (and OpenRouter's)
# `finish_reason` and Anthropic's `stop_reason`. The reply then holds only a refusal sentence.
REFUSAL_SIGNALS = {"finish_reason": "content_filter", "stop_reason": "refusal"}
REFUSED_NOTE = text("refused")  # English; run_check writes the text of the run's language


class NoStructuredAnswerError(RuntimeError):
    """The agent ended without a structured Finding, so there is nothing to verify."""


class ProviderRefusedError(NoStructuredAnswerError):
    """The provider refused the request (content filter), so the model never answered."""


def provider_refused(result: dict) -> bool:
    """True if the last model message ended with a refusal signal of the provider."""
    for message in reversed(result.get("messages") or []):
        if isinstance(message, AIMessage):
            meta = message.response_metadata or {}
            return any(meta.get(key) == value for key, value in REFUSAL_SIGNALS.items())
    return False


def check_middleware(with_tools: bool) -> list:
    """Limits, PII masking and retries (also used by the upload pack). Order: the limits count
    completed calls in the before/after-model hooks and PII redacts the last user message in
    before_model, so both run once per logical call; the retry middlewares sit last and wrap
    only the raw model/tool call, so a retried attempt is never counted twice and re-sends the
    already redacted input.
    Without tools (fixed retrieval) the tool limit and tool retry have nothing to do."""
    settings = get_settings()
    # "error": after the last retry the exception reaches run_check (limits, node retry).
    retry = {
        "max_retries": settings.max_retries,
        "retry_on": is_transient,
        "on_failure": "error",
        "initial_delay": settings.retry_initial_delay_s,
    }
    return [
        # "error": raise instead of ending quietly, so the check is clearly marked as stopped.
        ModelCallLimitMiddleware(run_limit=settings.model_call_limit, exit_behavior="error"),
        *(
            [
                ToolCallLimitMiddleware(
                    tool_name=SEARCH_TOOL, run_limit=settings.tool_call_limit, exit_behavior="error"
                )
            ]
            if with_tools
            else []
        ),
        # Model input only (the last user message with the track data); tool results and the
        # fixed policy text (URLs, quotes) stay intact. Built-in detectors only.
        *(PIIMiddleware(kind, strategy="redact") for kind in ("email", "credit_card", "ip")),
        ModelRetryMiddleware(**retry),
        *([ToolRetryMiddleware(**retry)] if with_tools else []),
    ]


def finding_format(provider: str) -> ToolStrategy | ProviderStrategy:
    """How the model returns its Finding.

    anthropic: the API's native structured output (ProviderStrategy). ToolStrategy forces a tool
    call (tool_choice "any"), which some Claude models reject with a 400.
    openrouter: ToolStrategy, so an invalid Finding is sent back to the model to fix. With the
    native format an invalid answer is an error instead (nothing is sent back)."""
    if provider == "anthropic":
        return ProviderStrategy(Finding)
    return ToolStrategy(Finding)


# The provider is part of the cache key of the builders: an agent holds the model and the
# response format. _check_agent and _fixed_agent keep their old signatures (tests replace them).
@lru_cache
def _build_check_agent(sources: tuple[str, ...], provider: str):
    return create_agent(
        model=get_llm(),
        tools=[make_search_tool(list(sources))],
        system_prompt=CHECK_SYSTEM_PROMPT,
        response_format=finding_format(provider),
        middleware=check_middleware(with_tools=True),
    )


@lru_cache
def _build_fixed_agent(provider: str):
    """No search tool: the first model call is the structured answer. Same response format as in
    agent mode (see finding_format)."""
    return create_agent(
        model=get_llm(),
        tools=[],
        system_prompt=FIXED_SYSTEM_PROMPT,
        response_format=finding_format(provider),
        middleware=check_middleware(with_tools=False),
    )


def _check_agent(sources: tuple[str, ...]):
    return _build_check_agent(sources, get_settings().agent_provider)


def _fixed_agent():
    return _build_fixed_agent(get_settings().agent_provider)


# The cache lives in the builders; clearing it (tests do) goes through the same names.
_check_agent.cache_clear = _build_check_agent.cache_clear  # type: ignore[attr-defined]
_fixed_agent.cache_clear = _build_fixed_agent.cache_clear  # type: ignore[attr-defined]


async def _invoke(check: Check, sources: list[str], track: TrackInput) -> dict:
    settings = get_settings()
    if settings.retrieval_mode == "fixed":
        messages = await fixed_search.build_messages(check, sources, track)
        return await _fixed_agent().ainvoke({"messages": messages})
    message = HumanMessage(build_check_message(check, track))
    return await _check_agent(tuple(sources)).ainvoke({"messages": [message]})


def _unclear(check: Check, note: str) -> Finding:
    return Finding(
        check=check,
        verdict=Verdict.UNCLEAR,
        reasoning=note,
        monetization="unclear",
        monetization_note=note,
    )


def _node_attempt() -> int | None:
    """Attempt number of the running node (1 = first); None outside a graph run (direct calls)."""
    try:
        info = get_runtime().execution_info
    except RuntimeError:
        return None
    return info.node_attempt if info else None


def _with_retry_info(error: str, retries: int, attempt: int, language: Language) -> str:
    parts = []
    if retries:
        key = "retry_one" if retries == 1 else "retry_many"
        parts.append(text(key, language, count=retries))
    if attempt > 1:
        parts.append(text("node_attempt", language, attempt=attempt, total=NODE_MAX_ATTEMPTS))
    return f"{error} ({', '.join(parts)})" if parts else error


async def run_check(check: Check, sources: list[str], track: TrackInput) -> dict:
    settings = get_settings()
    language = track.language  # the language of the notes the code writes
    node = "license_check" if check == "license" else str(check)
    finding: Finding | None = None
    note = error = None
    start = time.perf_counter()
    with record_usage() as usage:
        try:
            result = await asyncio.wait_for(
                _invoke(check, sources, track), timeout=settings.node_timeout_s
            )
            # Calls of an interrupted attempt. A result without messages has nothing to add; the
            # accounting must never turn a successful agent result into an error.
            usage.include_earlier_calls(result.get("messages") or [])
            answer = result.get("structured_response")
            if answer is None:
                if provider_refused(result):
                    raise ProviderRefusedError(text("refused", language))
                raise NoStructuredAnswerError(text("no_answer", language))
            # The check name is fixed by the graph, not by the model.
            finding = answer.model_copy(update={"check": check})
            finding = reconcile_verdict(
                reconcile_monetization(verify_citations(finding, language), language), language
            )
        except TimeoutError:
            note = error = text("timeout", language, seconds=f"{settings.node_timeout_s:g}")
            logger.warning("Check %s: %s", check, note)
        except ModelCallLimitExceededError:
            note = error = text("model_limit", language, limit=settings.model_call_limit)
            logger.warning("Check %s: %s", check, note)
        except ToolCallLimitExceededError:
            note = error = text("tool_limit", language, limit=settings.tool_call_limit)
            logger.warning("Check %s: %s", check, note)
        except ProviderRefusedError as exc:
            note = error = str(exc)  # a fixed text; the provider's own message is not shown
            logger.warning("Check %s: refused by the provider (content filter).", check)
        except NoStructuredAnswerError as exc:
            note = error = str(exc)
            logger.warning("Check %s: %s", check, note)
        except Exception as exc:  # one failing check must not stop the report
            attempt = _node_attempt()
            retrying = is_transient(exc) and attempt is not None and attempt < NODE_MAX_ATTEMPTS
            # The log gets the traceback and the full text; the report only the type and a fixed
            # text (bounded), because the message can hold provider details.
            logger.exception(
                "Check %s failed (node attempt %s)%s", check, attempt or 1,
                "; the node is retried" if retrying else "",
            )
            if retrying:
                raise  # the node's RetryPolicy runs this check once more (graph/retry.py)
            note = text("failed", language)
            error = _with_retry_info(
                f"{type(exc).__name__}: {note}", usage.retries, attempt or 1, language
            )[:CHECK_ERROR_MAX_LENGTH]
    update: dict = {
        "usage": [usage.snapshot(node, time.perf_counter() - start)],
        "total_cost_usd": usage.known_cost_usd,
    }
    if finding is not None:
        return {**update, "findings": [finding]}
    return {**update, "findings": [_unclear(check, note)], "errors": [f"{check}: {error}"]}
