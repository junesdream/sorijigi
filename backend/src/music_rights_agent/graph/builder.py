"""Builds the compliance graph: START -> license_check -> youtube_channel -> END."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from music_rights_agent.graph.nodes.license import license_check
from music_rights_agent.graph.nodes.platform import make_platform_node
from music_rights_agent.graph.state import GraphState
from music_rights_agent.schemas.track import Platform
from music_rights_agent.storage.checkpoints import open_checkpointer


def _workflow() -> StateGraph:
    workflow = StateGraph(GraphState)
    workflow.add_node("license_check", license_check)
    workflow.add_node("youtube_channel", make_platform_node(Platform.YOUTUBE_CHANNEL))
    workflow.add_edge(START, "license_check")
    workflow.add_edge("license_check", "youtube_channel")
    workflow.add_edge("youtube_channel", END)
    return workflow


@asynccontextmanager
async def build_graph() -> AsyncIterator[CompiledStateGraph]:
    """Compiled graph with a SQLite checkpointer; the connection closes on exit."""
    async with open_checkpointer() as checkpointer:
        yield _workflow().compile(checkpointer=checkpointer)
