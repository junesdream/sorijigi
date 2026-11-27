"""How a graph run is started and continued: shared by the CLI and the API.

Every run on the persistent graph uses the same thread config (recursion limit from the settings)
and durability="sync" (see builder.DURABILITY). The cost budget needs no extra input: it is read
from the settings inside the graph.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import anyio
from langgraph.graph.state import CompiledStateGraph

from music_rights_agent.graph.builder import DURABILITY, run_config
from music_rights_agent.schemas.track import TrackInput

# "tasks": node start (and result); "updates": what each node returned, incl. the review
# interrupt; "custom": reserved for get_stream_writer events (none are written yet).
STREAM_MODES = ["tasks", "updates", "custom"]


_END = object()  # queue marker: the graph stream is finished


def initial_state(track: TrackInput) -> dict[str, Any]:
    return {"track": track}


def run_kwargs(thread_id: str) -> dict[str, Any]:
    """Keyword arguments for every ainvoke/astream call of a run."""
    return {"config": run_config(thread_id), "durability": DURABILITY}


async def stream_run(
    graph: CompiledStateGraph, thread_id: str, graph_input: Any
) -> AsyncIterator[tuple[str, Any]]:
    """Stream a run as (mode, chunk). graph_input: initial_state(...), None (resume) or Command.

    The graph runs in its own task and hands its chunks over through a queue. Why: a client
    disconnect cancels the consumer through an anyio cancel scope, which re-cancels at every
    await. LangGraph's cleanup on cancel (cancel the running nodes, wait for them) runs in a
    child task that such a cancel kills before it starts, so the node would keep running
    detached and its result would be lost. In its own task the graph gets a single, normal
    cancel and cleans up completely; finished steps stay checkpointed.
    """
    queue: asyncio.Queue[Any] = asyncio.Queue()

    async def pump() -> None:
        try:
            async for item in graph.astream(
                graph_input, stream_mode=STREAM_MODES, **run_kwargs(thread_id)
            ):
                queue.put_nowait(item)
            queue.put_nowait(_END)
        except Exception as exc:  # re-raised in the consumer
            queue.put_nowait(exc)

    task = asyncio.create_task(pump())
    try:
        while (item := await queue.get()) is not _END:
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        task.cancel()
        with anyio.CancelScope(shield=True):  # let the graph finish its own cleanup
            await asyncio.wait({task})
