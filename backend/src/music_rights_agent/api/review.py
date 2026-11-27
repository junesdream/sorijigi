"""Service behind POST /runs/{run_id}/review: resume the paused graph with the decision."""

from typing import Any

from fastapi import HTTPException, status
from langgraph.types import Command

from music_rights_agent.graph.builder import run_config
from music_rights_agent.graph.runner import run_kwargs
from music_rights_agent.schemas.report import Report
from music_rights_agent.schemas.review import ReviewDecision
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.storage.runs import set_status


async def submit_review(
    graph: Any, db: Any, active: set[str], run: dict, decision: ReviewDecision
) -> Report:
    """Final report on success. 409: not paused at the review or busy. 422: decision rejected.

    The run id is claimed like in the stream (check and add without an await in between), so a
    stream or a second review of the same run is refused while this one resumes the graph.
    """
    run_id = run["run_id"]
    if run_id in active:
        raise HTTPException(status.HTTP_409_CONFLICT, "this run is busy (streaming or reviewing)")
    active.add(run_id)
    try:
        snapshot = await graph.aget_state(run_config(run_id))
        if not snapshot.interrupts:  # not started, still running, or already reviewed
            raise HTTPException(status.HTTP_409_CONFLICT, "this run is not waiting for a review")
        state = await graph.ainvoke(
            Command(resume=decision.model_dump(mode="json")), **run_kwargs(run_id)
        )
        if interrupts := state.get("__interrupt__"):
            # human_review paused again: the decision does not fit the report (decision 35).
            # Nothing was applied; the run stays paused and the reviewer can send a new decision.
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                interrupts[0].value.get("error") or "invalid review decision",
            )
        await set_status(db, run_id, RunStatus.DONE)
        return state["report"]
    finally:
        active.discard(run_id)
