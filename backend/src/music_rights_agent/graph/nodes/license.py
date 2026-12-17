"""license_check node: judges the track against the AI tool's own terms."""

from music_rights_agent.graph.agent import run_check
from music_rights_agent.graph.state import GraphState
from music_rights_agent.notes import text
from music_rights_agent.schemas.report import Finding, Verdict
from music_rights_agent.schemas.track import AiTool

# AI tools with terms in the knowledge base; the enum value equals the policy `source`.
TOOLS_WITH_TERMS = {AiTool.SUNO, AiTool.UDIO}


async def license_check(state: GraphState) -> dict:
    track = state["track"]
    if track.ai_tool is AiTool.NONE:
        return {}
    if track.ai_tool not in TOOLS_WITH_TERMS:
        finding = Finding(
            check="license",
            verdict=Verdict.UNCLEAR,
            reasoning=text("no_terms", track.language),
            monetization="unclear",
            monetization_note=text("no_terms", track.language),
        )
        return {"findings": [finding]}
    return await run_check("license", [track.ai_tool.value], track)

