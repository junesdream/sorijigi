"""build_report node: deterministic aggregation of the findings into a draft Report.

No LLM call and no new judgement: verdicts, obligations and reasoning are copied from the
findings; evidence details (source, file, url, as_of) come from the indexed chunk metadata.
"""

from music_rights_agent.config import get_settings
from music_rights_agent.graph.routing import PLATFORM_ORDER
from music_rights_agent.graph.state import GraphState
from music_rights_agent.money import format_usd
from music_rights_agent.notes import text
from music_rights_agent.rag.store import get_chunk_metadata
from music_rights_agent.schemas.report import (
    CheckResult,
    Citation,
    Evidence,
    Finding,
    Report,
    Verdict,
)
from music_rights_agent.schemas.track import TrackInput

NOT_CHECKED_NOTE = text("not_checked")  # English; _not_checked uses the run's language


def _evidence(citation: Citation, metadata: dict) -> Evidence:
    # Index metadata is the source of truth; the LLM-written file/url are only a fallback.
    return Evidence(
        source=metadata.get("source"),
        file=metadata.get("file", citation.file),
        url=metadata.get("url", citation.url),
        quote=citation.quote,
        as_of=metadata.get("as_of"),
    )


def _errors_by_check(errors: list[str], checks: set[str]) -> dict[str, str]:
    """The error of each stopped or failed check; the state errors read 'check: message'."""
    by_check: dict[str, str] = {}
    for entry in errors:
        name, separator, message = entry.partition(": ")
        if separator and name in checks:
            by_check.setdefault(name, message)
    return by_check


def _check_result(
    finding: Finding, track: TrackInput, metadata: dict[str, dict], error: str | None = None
) -> CheckResult:
    return CheckResult(
        check=finding.check,
        verdict=finding.verdict,
        obligations=list(finding.required_actions),
        monetization=finding.monetization,
        monetization_note=finding.monetization_note,
        monetization_conditions=list(finding.monetization_conditions),
        original_monetization=finding.original_monetization,
        model_verdict=finding.original_verdict,
        intended_monetization=track.monetize,
        reasoning=finding.reasoning,
        evidence=[_evidence(c, metadata.get(c.chunk_id, {})) for c in finding.citations],
        error=error,
    )


def _not_checked(platform: str, track: TrackInput) -> CheckResult:
    note = text("not_checked", track.language)
    return CheckResult(
        check=platform,
        verdict=Verdict.UNCLEAR,
        monetization="unclear",
        monetization_note=note,
        intended_monetization=track.monetize,
        reasoning=note,
        error=note,
    )


def build_report(state: GraphState) -> dict:
    track = state["track"]
    findings = state.get("findings", [])
    errors = list(state.get("errors", []))
    metadata = get_chunk_metadata([c.chunk_id for f in findings for c in f.citations])
    failed = _errors_by_check(errors, {str(f.check) for f in findings})
    checks = [_check_result(f, track, metadata, failed.get(str(f.check))) for f in findings]

    # A selected platform without a finding was skipped by the budget limit in the router.
    checked = {str(f.check) for f in findings}
    skipped = [p.value for p in PLATFORM_ORDER if p in track.target_platforms]
    skipped = [name for name in skipped if name not in checked]
    new_errors = []
    if skipped:
        cost, limit = state.get("total_cost_usd", 0.0), get_settings().max_cost_usd
        new_errors.append(text(
            "budget", track.language,
            cost=format_usd(cost), limit=format_usd(limit), names=", ".join(skipped),
        ))
        checks += [_not_checked(name, track) for name in skipped]

    usage = state.get("usage", [])
    priced = [u for u in usage if u.cost_usd is not None]
    policy_as_of = {e.file: e.as_of for r in checks for e in r.evidence if e.as_of}
    report = Report(
        track=track,
        checks=checks,
        policy_as_of=dict(sorted(policy_as_of.items())),
        errors=errors + new_errors,
        usage=list(usage),
        total_tokens_in=sum(u.tokens_in for u in usage),
        total_tokens_out=sum(u.tokens_out for u in usage),
        total_cost_usd=sum(u.cost_usd for u in priced) if priced or not usage else None,
        cost_complete=len(priced) == len(usage),
    )
    return {"report": report, "errors": new_errors}
