"""Runs one check with a tool-calling agent and returns a verified Finding as a state update."""

from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import HumanMessage

from music_rights_agent.graph.checks import verify_citations
from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT, build_check_message
from music_rights_agent.graph.tools import make_search_tool
from music_rights_agent.llm import get_llm
from music_rights_agent.schemas.report import Check, Finding, Verdict
from music_rights_agent.schemas.track import TrackInput


@lru_cache
def _check_agent(sources: tuple[str, ...]):
    return create_agent(
        model=get_llm(),
        tools=[make_search_tool(list(sources))],
        system_prompt=CHECK_SYSTEM_PROMPT,
        # Tool-based structured output: invalid Findings are sent back to the model to fix.
        response_format=ToolStrategy(Finding),
    )


async def run_check(check: Check, sources: list[str], track: TrackInput) -> dict:
    try:
        result = await _check_agent(tuple(sources)).ainvoke(
            {"messages": [HumanMessage(build_check_message(check, track))]}
        )
        finding: Finding = result["structured_response"]
        # The check name is fixed by the graph, not by the model.
        finding = finding.model_copy(update={"check": check})
        return {"findings": [verify_citations(finding)]}
    except Exception as exc:  # one failing check must not stop the report
        failed = Finding(
            check=check,
            verdict=Verdict.UNCLEAR,
            reasoning="The check could not be completed.",
            monetization="unclear",
            monetization_note="The check could not be completed.",
        )
        return {"findings": [failed], "errors": [f"{check}: {type(exc).__name__}: {exc}"]}
