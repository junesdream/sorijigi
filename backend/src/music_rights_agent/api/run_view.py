"""Service behind GET /runs/{run_id}: the runs table row combined with the graph checkpoint."""

from typing import Any

from music_rights_agent.audio.bands import parse_stored
from music_rights_agent.audio.check_bands import banded_job
from music_rights_agent.config import Settings
from music_rights_agent.graph.builder import run_config
from music_rights_agent.schemas.audio import AudioFileInfo
from music_rights_agent.schemas.audio_check import AudioJob
from music_rights_agent.schemas.run import FindingSummary, RecheckReason, RunView
from music_rights_agent.schemas.track import TrackInput


def check_verdicts(view: RunView) -> list[FindingSummary]:
    """The report's checks once there is a report (they carry the reviewer's changes),
    otherwise the checks finished so far."""
    if view.report is not None:
        return [
            FindingSummary(check=c.check, verdict=c.verdict, monetization=c.monetization)
            for c in view.report.checks
        ]
    return view.findings


async def build_run_view(
    graph: Any,
    run: dict,
    settings: Settings,
    rechecks: list[RecheckReason] | None = None,
    audio_job: AudioJob | None = None,
) -> RunView:
    snapshot = await graph.aget_state(run_config(run["run_id"]))
    values = snapshot.values or {}
    usage = values.get("usage", [])
    # A paused review carries the reason why the last decision was rejected, if it was.
    review_error = snapshot.interrupts[0].value.get("error") if snapshot.interrupts else None
    audio_json = run.get("audio_json")
    audio_info_json = run.get("audio_info_json")
    return RunView(
        run_id=run["run_id"],
        status=run["status"],
        created_at=run["created_at"],
        input=TrackInput.model_validate_json(run["input_json"]),
        report=values.get("report"),
        next=list(snapshot.next),
        findings=[
            FindingSummary(check=f.check, verdict=f.verdict, monetization=f.monetization)
            for f in values.get("findings", [])
        ],
        usage=usage,
        total_cost_usd=values.get("total_cost_usd", 0.0),
        cost_complete=all(u.cost_usd is not None for u in usage),
        review_error=review_error,
        audio=parse_stored(audio_json, settings) if audio_json else None,  # bands: current limits
        audio_file=AudioFileInfo.model_validate_json(audio_info_json) if audio_info_json else None,
        audio_check=banded_job(audio_job, settings) if audio_job else None,  # current limits
        needs_recheck=bool(rechecks),
        recheck_reasons=rechecks or [],
    )
