"""Shared LangGraph state: one track in, findings and errors accumulate from every node."""

import operator
from typing import Annotated, TypedDict

from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.track import TrackInput


class GraphState(TypedDict):
    track: TrackInput
    findings: Annotated[list[Finding], operator.add]
    errors: Annotated[list[str], operator.add]
