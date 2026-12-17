"""Service behind GET /runs/{run_id}/stream: start, resume or just report a run as events."""

import logging
from collections.abc import AsyncIterator
from typing import Any

import anyio

from music_rights_agent.api.events import (
    Event,
    done_event,
    error_event,
    map_chunk,
    review_required_event,
)
from music_rights_agent.graph.builder import run_config
from music_rights_agent.graph.runner import initial_state, stream_run
from music_rights_agent.schemas.events import ErrorEvent
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.runs import finish_run, set_status
from music_rights_agent.storage.upload_packs import pack_cost

logger = logging.getLogger(__name__)


def to_sse(event: Event) -> dict[str, str]:
    return {"event": event.name, "data": event.data.model_dump_json()}


async def _decide(graph: Any, run: dict) -> tuple[Event | None, Any]:
    """(event to emit right away, graph input) from the checkpoint of this run's thread."""
    snapshot = await graph.aget_state(run_config(run["run_id"]))
    if not snapshot.values:  # nothing checkpointed yet: start with the stored input
        track = TrackInput.model_validate_json(run["input_json"])
        return None, initial_state(track)
    if snapshot.interrupts:  # paused at human_review: do not run any node
        return review_required_event(snapshot.interrupts[0].value), None
    if not snapshot.next:  # finished
        return done_event(snapshot.values["report"].status), None
    return None, None  # interrupted mid-run: continue from the last checkpoint


async def run_events(
    graph: Any, db: Any, active: set[str], run: dict
) -> AsyncIterator[dict[str, str]]:
    """SSE events of one run. `active` holds the run ids with a stream that really started.

    The id is claimed here, as the first statement of the generator (no await between the check
    and the add), so a generator that is never started never holds it; the route only does an
    early check for a clean 409. A client disconnect cancels this generator: the finally block
    then closes the graph stream, which cancels the running node and waits until it has ended
    (shielded, because the cancellation of this task is still active). Finished nodes stay
    checkpointed, the run is marked "interrupted" and the next stream call resumes it.
    """
    run_id = run["run_id"]
    if run_id in active:
        yield to_sse(Event("error", ErrorEvent(message="This run is already streaming.")))
        return
    active.add(run_id)
    status = RunStatus.INTERRUPTED
    stream = None
    try:
        try:
            immediate, graph_input = await _decide(graph, run)
            if immediate is not None:
                status = (RunStatus.REVIEW_REQUIRED if immediate.name == "review_required"
                          else RunStatus.DONE)
                yield to_sse(immediate)
                return
            await set_status(db, run_id, RunStatus.RUNNING)
            paused = False
            stream = stream_run(graph, run_id, graph_input)
            async for mode, chunk in stream:
                for event in map_chunk(mode, chunk):
                    paused = paused or event.name == "review_required"
                    yield to_sse(event)
            if paused:
                status = RunStatus.REVIEW_REQUIRED
            else:
                final = await graph.aget_state(run_config(run_id))
                status = RunStatus.DONE
                yield to_sse(done_event(final.values["report"].status))
        except Exception as exc:  # a failed node: checkpoints stay, the stream can be resumed
            # the client only gets the exception type and a fixed text; the log gets the full
            # exception text and the traceback
            logger.exception("Run %s failed while streaming", run_id)
            status = RunStatus.ERROR
            yield to_sse(error_event(exc))
    finally:
        with anyio.CancelScope(shield=True):
            if stream is not None:
                await stream.aclose()  # cancels the running node task and waits for it
            active.discard(run_id)
            snapshot = await graph.aget_state(run_config(run_id))
            cost = (snapshot.values or {}).get("total_cost_usd", 0.0)
            # The pack's cost is not in the graph state: without it a reopened stream of a done
            # run would overwrite the stored total and the budgets would forget the pack.
            await finish_run(db, run_id, status, cost + await pack_cost(db, run_id))
