"""Platform check nodes: one node per target platform, each searching only its own sources."""

from collections.abc import Awaitable, Callable

from music_rights_agent.graph.agent import run_check
from music_rights_agent.graph.state import GraphState
from music_rights_agent.schemas.track import Platform

PLATFORM_SOURCES: dict[Platform, list[str]] = {
    Platform.YOUTUBE_CHANNEL: ["youtube"],
    Platform.YOUTUBE_MUSIC_CID: ["youtube_music", "youtube_cid", "distributor"],
    Platform.SPOTIFY: ["spotify"],
    Platform.APPLE_MUSIC: ["apple_music"],
    Platform.DEEZER: ["deezer"],
    Platform.SOUNDCLOUD: ["soundcloud"],
}


def make_platform_node(platform: Platform) -> Callable[[GraphState], Awaitable[dict]]:
    sources = PLATFORM_SOURCES[platform]

    # Only reached when the platform is selected (see graph/routing.py), so no skip check here.
    async def platform_check(state: GraphState) -> dict:
        return await run_check(platform, sources, state["track"])

    platform_check.__name__ = f"{platform.value}_check"
    return platform_check
