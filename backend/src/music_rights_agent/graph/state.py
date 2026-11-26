"""Shared LangGraph state: one track in, findings and errors accumulate from every node.

`report` is set by build_report (draft) and replaced by finalize; `review` by human_review.
"""

import operator
from typing import Annotated, NotRequired, TypedDict

from music_rights_agent.schemas.report import Finding, Report
from music_rights_agent.schemas.review import ReviewDecision
from music_rights_agent.schemas.track import TrackInput


class GraphState(TypedDict):
    track: TrackInput
    findings: Annotated[list[Finding], operator.add]
    errors: Annotated[list[str], operator.add]
    report: NotRequired[Report]
    review: NotRequired[ReviewDecision]
