"""Builds the compliance graph.

START -> license_check -> (each selected platform, in PLATFORM_ORDER) -> AFTER_PLATFORMS
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.graph import START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from music_rights_agent.graph.nodes.license import license_check
from music_rights_agent.graph.nodes.platform import make_platform_node
from music_rights_agent.graph.routing import PLATFORM_ORDER, destinations, make_router
from music_rights_agent.graph.state import GraphState
from music_rights_agent.storage.checkpoints import open_checkpointer


def build_workflow() -> StateGraph:
    workflow = StateGraph(GraphState)
    workflow.add_node("license_check", license_check)
    workflow.add_edge(START, "license_check")
    workflow.add_conditional_edges("license_check", make_router(None), destinations(None))
    for platform in PLATFORM_ORDER:
        workflow.add_node(platform.value, make_platform_node(platform))
        workflow.add_conditional_edges(
            platform.value, make_router(platform), destinations(platform)
        )
    return workflow


@asynccontextmanager
async def build_graph() -> AsyncIterator[CompiledStateGraph]:
    """Compiled graph with a SQLite checkpointer; the connection closes on exit."""
    async with open_checkpointer() as checkpointer:
        yield build_workflow().compile(checkpointer=checkpointer)
