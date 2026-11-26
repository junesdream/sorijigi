"""Runs one check with a tool-calling agent and returns a verified Finding as a state update.

Every check is limited in model calls, search calls and time. Hitting a limit never crashes the
graph: the check becomes an "unclear" finding with a note, and the reason is recorded in errors.
"""

import asyncio
import time
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import HumanMessage

from music_rights_agent.config import get_settings
from music_rights_agent.graph.checks import verify_citations
from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT, build_check_message
from music_rights_agent.graph.tools import make_search_tool
from music_rights_agent.graph.usage import record_usage
from music_rights_agent.llm import get_llm
from music_rights_agent.schemas.report import Check, Finding, Verdict
from music_rights_agent.schemas.track import TrackInput

SEARCH_TOOL = "search_policy"


@lru_cache
def _check_agent(sources: tuple[str, ...]):
    settings = get_settings()
    return create_agent(
        model=get_llm(),
        tools=[make_search_tool(list(sources))],
        system_prompt=CHECK_SYSTEM_PROMPT,
        # Tool-based structured output: invalid Findings are sent back to the model to fix.
        response_format=ToolStrategy(Finding),
        middleware=[
            # "error": raise instead of ending quietly, so the check is clearly marked as stopped.
            ModelCallLimitMiddleware(run_limit=settings.model_call_limit, exit_behavior="error"),
            ToolCallLimitMiddleware(
                tool_name=SEARCH_TOOL, run_limit=settings.tool_call_limit, exit_behavior="error"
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
            # The check name is fixed by the graph, not by the model.
            finding = result["structured_response"].model_copy(update={"check": check})
            finding = verify_citations(finding)
        except TimeoutError:
            note = error = f"Check stopped: timed out after {settings.node_timeout_s:g} s."
        except ModelCallLimitExceededError:
            note = error = f"Check stopped: model call limit ({settings.model_call_limit}) reached."
        except ToolCallLimitExceededError:
            note = error = f"Check stopped: search call limit ({settings.tool_call_limit}) reached."
        except Exception as exc:  # one failing check must not stop the report
            note = "The check could not be completed."
            error = f"{type(exc).__name__}: {exc}"
    update: dict = {
        "usage": [usage.snapshot(node, time.perf_counter() - start)],
        "total_cost_usd": usage.known_cost_usd,
    }
    if finding is not None:
        return {**update, "findings": [finding]}
    return {**update, "findings": [_unclear(check, note)], "errors": [f"{check}: {error}"]}
