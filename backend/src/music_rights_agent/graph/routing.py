"""Platform order and routing: after each step, go to the next SELECTED platform only.

Unselected platforms are never entered, so they produce no node execution and no checkpoint.
"""

from collections.abc import Callable

from music_rights_agent.config import get_settings
from music_rights_agent.graph.state import GraphState
from music_rights_agent.schemas.track import Platform

PLATFORM_ORDER: tuple[Platform, ...] = (
    Platform.YOUTUBE_CHANNEL,
    Platform.YOUTUBE_MUSIC_CID,
    Platform.SPOTIFY,
    Platform.APPLE_MUSIC,
    Platform.DEEZER,
    Platform.SOUNDCLOUD,
)

# Where the graph goes once no selected platform is left.
AFTER_PLATFORMS = "build_report"


def _remaining(after: Platform | None) -> tuple[Platform, ...]:
    start = 0 if after is None else PLATFORM_ORDER.index(after) + 1
    return PLATFORM_ORDER[start:]


def next_step(state: GraphState, after: Platform | None) -> str:
    """Node name of the next selected platform after `after` (None = before the first).

    Once the cost budget is reached, no further platform is entered (build_report marks them)."""
    if state.get("total_cost_usd", 0.0) >= get_settings().max_cost_usd:
        return AFTER_PLATFORMS
    selected = set(state["track"].target_platforms)
    for platform in _remaining(after):
        if platform in selected:
            return platform.value
    return AFTER_PLATFORMS


def make_router(after: Platform | None) -> Callable[[GraphState], str]:
    def route(state: GraphState) -> str:
        return next_step(state, after)

    return route


def destinations(after: Platform | None) -> list[str]:
    """Every node the router can reach from `after` (for the graph structure and drawing)."""
    return [platform.value for platform in _remaining(after)] + [AFTER_PLATFORMS]
