"""Runs one check with a tool-calling agent and returns a verified Finding as a state update.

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
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import HumanMessage
from langgraph.runtime import get_runtime

from music_rights_agent.config import get_settings
from music_rights_agent.graph.checks import (
    reconcile_monetization,
    reconcile_verdict,
    verify_citations,
)
from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT, build_check_message
from music_rights_agent.graph.retry import NODE_MAX_ATTEMPTS, is_transient
from music_rights_agent.graph.tools import make_search_tool
from music_rights_agent.graph.usage import record_usage
from music_rights_agent.llm import get_llm
from music_rights_agent.schemas.report import Check, Finding, Verdict
from music_rights_agent.schemas.track import TrackInput

SEARCH_TOOL = "search_policy"
logger = logging.getLogger(__name__)


@lru_cache
def _check_agent(sources: tuple[str, ...]):
    settings = get_settings()
    return create_agent(
        model=get_llm(),
        tools=[make_search_tool(list(sources))],
        system_prompt=CHECK_SYSTEM_PROMPT,
        # Tool-based structured output: invalid Findings are sent back to the model to fix.
        response_format=ToolStrategy(Finding),
        # Order: the limits count completed calls in the before/after-model hooks and PII redacts
        # the user message in before_model, so both run once per logical call; the retry
        # middlewares sit last and wrap only the raw model/tool call, so a retried attempt is
        # never counted twice and re-sends the already redacted input.
        middleware=[
            # "error": raise instead of ending quietly, so the check is clearly marked as stopped.
            ModelCallLimitMiddleware(run_limit=settings.model_call_limit, exit_behavior="error"),
            ToolCallLimitMiddleware(
                tool_name=SEARCH_TOOL, run_limit=settings.tool_call_limit, exit_behavior="error"
            ),
            # Model input only (the user message with the track data); tool results (policy text,
            # URLs, quotes) stay intact. Built-in detectors only.
            *(PIIMiddleware(kind, strategy="redact") for kind in ("email", "credit_card", "ip")),
            # "error": after the last retry the exception reaches run_check (limits, node retry).
            ModelRetryMiddleware(
                max_retries=settings.max_retries,
                retry_on=is_transient,
                on_failure="error",
                initial_delay=settings.retry_initial_delay_s,
            ),
            ToolRetryMiddleware(
                max_retries=settings.max_retries,
                retry_on=is_transient,
                on_failure="error",
                initial_delay=settings.retry_initial_delay_s,
            ),
        ],
    )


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


def _with_retry_info(error: str, retries: int, attempt: int) -> str:
    parts = []
    if retries:
        parts.append(f"after {retries} retr{'y' if retries == 1 else 'ies'}")
    if attempt > 1:
        parts.append(f"node attempt {attempt} of {NODE_MAX_ATTEMPTS}")
    return f"{error} ({', '.join(parts)})" if parts else error


async def run_check(check: Check, sources: list[str], track: TrackInput) -> dict:
    settings = get_settings()
    node = "license_check" if check == "license" else str(check)
    finding: Finding | None = None
    note = error = None
    start = time.perf_counter()
    with record_usage() as usage:
        try:
            result = await asyncio.wait_for(
                _check_agent(tuple(sources)).ainvoke(
                    {"messages": [HumanMessage(build_check_message(check, track))]}
                ),
                timeout=settings.node_timeout_s,
            )
            # Calls of an interrupted attempt. A result without messages has nothing to add; the
            # accounting must never turn a successful agent result into an error.
            usage.include_earlier_calls(result.get("messages") or [])
            # The check name is fixed by the graph, not by the model.
            finding = result["structured_response"].model_copy(update={"check": check})
            finding = reconcile_verdict(reconcile_monetization(verify_citations(finding)))
        except TimeoutError:
            note = error = f"Check stopped: timed out after {settings.node_timeout_s:g} s."
            logger.warning("Check %s: %s", check, note)
        except ModelCallLimitExceededError:
            note = error = f"Check stopped: model call limit ({settings.model_call_limit}) reached."
            logger.warning("Check %s: %s", check, note)
        except ToolCallLimitExceededError:
            note = error = f"Check stopped: search call limit ({settings.tool_call_limit}) reached."
            logger.warning("Check %s: %s", check, note)
        except Exception as exc:  # one failing check must not stop the report
            attempt = _node_attempt()
            retrying = is_transient(exc) and attempt is not None and attempt < NODE_MAX_ATTEMPTS
            # The report only keeps "ExceptionType: message": the traceback belongs in the log.
            logger.exception(
                "Check %s failed (node attempt %s)%s", check, attempt or 1,
                "; the node is retried" if retrying else "",
            )
            if retrying:
                raise  # the node's RetryPolicy runs this check once more (graph/retry.py)
            note = "The check could not be completed."
            error = _with_retry_info(f"{type(exc).__name__}: {exc}", usage.retries, attempt or 1)
    update: dict = {
        "usage": [usage.snapshot(node, time.perf_counter() - start)],
        "total_cost_usd": usage.known_cost_usd,
    }
    if finding is not None:
        return {**update, "findings": [finding]}
    return {**update, "findings": [_unclear(check, note)], "errors": [f"{check}: {error}"]}
