"""The checkpoint serializer knows every type of the graph state. No API calls.

LangGraph warns about a type that is not allowed (once per process and type) and then hands back
the raw value, which pydantic re-validates; so a missing type shows up only as a log line.
"""

import enum
import inspect
import logging
import typing

import pytest
from langgraph.checkpoint.serde import jsonplus
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from music_rights_agent.graph.state import GraphState
from music_rights_agent.schemas.track import Distributor, TrackInput
from music_rights_agent.storage.checkpoints import STATE_TYPES, open_checkpointer

THREAD = {"configurable": {"thread_id": "serde-test"}}


def _reachable(tp, found: set[type]) -> None:
    for arg in typing.get_args(tp):
        _reachable(arg, found)
    if inspect.isclass(tp) and issubclass(tp, BaseModel | enum.Enum) and tp not in found:
        found.add(tp)
        if issubclass(tp, BaseModel):
            for field in tp.model_fields.values():
                _reachable(field.annotation, found)


def test_every_schema_type_reachable_from_the_graph_state_is_allowed() -> None:
    found: set[type] = set()
    for tp in typing.get_type_hints(GraphState).values():
        _reachable(tp, found)
    missing = sorted(t.__name__ for t in found - set(STATE_TYPES))
    assert not missing, f"add to STATE_TYPES in storage/checkpoints.py: {missing}"


def _noop_graph(checkpointer):
    builder = StateGraph(GraphState)
    builder.add_node("noop", lambda state: {})
    builder.add_edge(START, "noop")
    builder.add_edge("noop", END)
    return builder.compile(checkpointer=checkpointer)


@pytest.mark.parametrize("distributor", [Distributor.AMUSE, Distributor.NONE])
async def test_the_distributor_survives_a_checkpoint_without_a_warning(
    distributor, tmp_path, caplog
) -> None:
    # The warning is logged once per process; forget earlier ones so this test sees it.
    jsonplus._warned_blocked_types.clear()
    track = TrackInput(
        title="Song", artist="Artist", ai_tool="suno", target_platforms=["spotify"],
        monetize=True, distributor=distributor,
    )
    db = tmp_path / "checkpoints.db"
    async with open_checkpointer(db) as saver:
        await _noop_graph(saver).ainvoke({"track": track}, THREAD)

    caplog.set_level(logging.WARNING)
    async with open_checkpointer(db) as saver:  # a new connection, as after a restart
        state = await _noop_graph(saver).aget_state(THREAD)

    loaded = state.values["track"]
    assert loaded == track
    assert loaded.distributor is distributor
    assert "Blocked deserialization" not in caplog.text
