"""Shared LangGraph state: one track in, findings and errors accumulate from every node.

`report` is set by build_report (draft) and replaced by finalize; `review` by human_review.
"""

import operator
from typing import Annotated, NotRequired, TypedDict

from music_rights_agent.schemas.report import Finding, Report
from music_rights_agent.schemas.review import ReviewDecision
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.schemas.usage import NodeUsage


class GraphState(TypedDict):
    track: TrackInput
    findings: Annotated[list[Finding], operator.add]
    errors: Annotated[list[str], operator.add]
    usage: Annotated[list[NodeUsage], operator.add]
    # Sum of the costs OpenRouter reported so far (a lower bound if a node reported none).
    total_cost_usd: Annotated[float, operator.add]
    report: NotRequired[Report]
    review: NotRequired[ReviewDecision]
