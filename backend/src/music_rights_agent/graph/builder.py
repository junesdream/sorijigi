"""Builds the compliance graph.

START -> license_check -> (each selected platform, in PLATFORM_ORDER)
      -> build_report -> human_review (interrupt) -> finalize -> END
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from music_rights_agent.config import get_settings
from music_rights_agent.graph.nodes.finalize import finalize
from music_rights_agent.graph.nodes.license import license_check
from music_rights_agent.graph.nodes.platform import make_platform_node
from music_rights_agent.graph.nodes.report import build_report
from music_rights_agent.graph.nodes.review import human_review
from music_rights_agent.graph.retry import node_retry_policy
from music_rights_agent.graph.routing import (
    AFTER_PLATFORMS,
    PLATFORM_ORDER,
    destinations,
    make_router,
)
from music_rights_agent.graph.state import GraphState
from music_rights_agent.storage.checkpoints import open_checkpointer

REVIEW_NODE = "human_review"


def run_config(thread_id: str) -> dict:
    """Config for every graph run: the thread plus the recursion limit from the settings."""
    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": get_settings().recursion_limit,
    }


def build_workflow() -> StateGraph:
    workflow = StateGraph(GraphState)
    retry = node_retry_policy()  # transient errors only; see graph/retry.py
    workflow.add_node("license_check", license_check, retry_policy=retry)
    workflow.add_edge(START, "license_check")
    workflow.add_conditional_edges("license_check", make_router(None), destinations(None))
    for platform in PLATFORM_ORDER:
        workflow.add_node(platform.value, make_platform_node(platform), retry_policy=retry)
        workflow.add_conditional_edges(
            platform.value, make_router(platform), destinations(platform)
        )
    workflow.add_node(AFTER_PLATFORMS, build_report)
    workflow.add_node(REVIEW_NODE, human_review)
    workflow.add_node("finalize", finalize)
    workflow.add_edge(AFTER_PLATFORMS, REVIEW_NODE)
    workflow.add_edge(REVIEW_NODE, "finalize")
    workflow.add_edge("finalize", END)
    return workflow


@asynccontextmanager
async def build_graph() -> AsyncIterator[CompiledStateGraph]:
    """Compiled graph with a SQLite checkpointer; the connection closes on exit.

    The graph pauses at human_review; resume it with Command(resume=<ReviewDecision as dict>).
    """
    async with open_checkpointer() as checkpointer:
        yield build_workflow().compile(checkpointer=checkpointer)
