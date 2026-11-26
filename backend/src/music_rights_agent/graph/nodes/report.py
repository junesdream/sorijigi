"""build_report node: deterministic aggregation of the findings into a draft Report.

No LLM call and no new judgement: verdicts, obligations and reasoning are copied from the
findings; evidence details (source, file, url, as_of) come from the indexed chunk metadata.
"""

from music_rights_agent.graph.state import GraphState
from music_rights_agent.rag.store import get_chunk_metadata
from music_rights_agent.schemas.report import (
    CheckResult,
    Citation,
    Evidence,
    Finding,
    Report,
)
from music_rights_agent.schemas.track import TrackInput


def _evidence(citation: Citation, metadata: dict) -> Evidence:
    # Index metadata is the source of truth; the LLM-written file/url are only a fallback.
    return Evidence(
        source=metadata.get("source"),
        file=metadata.get("file", citation.file),
        url=metadata.get("url", citation.url),
        quote=citation.quote,
        as_of=metadata.get("as_of"),
    )


def _check_result(finding: Finding, track: TrackInput, metadata: dict[str, dict]) -> CheckResult:
    return CheckResult(
        check=finding.check,
        verdict=finding.verdict,
        obligations=list(finding.required_actions),
        monetization=finding.monetization,
        monetization_note=finding.monetization_note,
        intended_monetization=track.monetize,
        reasoning=finding.reasoning,
        evidence=[_evidence(c, metadata.get(c.chunk_id, {})) for c in finding.citations],
    )


def build_report(state: GraphState) -> dict:
    track = state["track"]
    findings = state.get("findings", [])
    metadata = get_chunk_metadata([c.chunk_id for f in findings for c in f.citations])
    checks = [_check_result(f, track, metadata) for f in findings]
    policy_as_of = {e.file: e.as_of for r in checks for e in r.evidence if e.as_of}
    report = Report(
        track=track,
        checks=checks,
        policy_as_of=dict(sorted(policy_as_of.items())),
        errors=list(state.get("errors", [])),
    )
    return {"report": report}
