"""Service behind GET /runs: a page of the run history, one summary per run."""

from typing import Any

from music_rights_agent.api.run_view import build_run_view, check_verdicts
from music_rights_agent.config import Settings
from music_rights_agent.schemas.run import RunList, RunStatus, RunSummary
from music_rights_agent.storage.rechecks import rechecked_run_ids
from music_rights_agent.storage.runs import list_runs


async def build_run_list(
    graph: Any, db: Any, settings: Settings, owner_id: str, limit: int, offset: int,
    status: RunStatus | None,
) -> RunList:
    rows, total = await list_runs(db, owner_id, limit, offset, status)
    marked = await rechecked_run_ids(db, [row["run_id"] for row in rows])
    runs: list[RunSummary] = []
    for row in rows:
        view = await build_run_view(graph, row, settings)  # same cost and verdict rules as a run
        runs.append(
            RunSummary(
                run_id=view.run_id,
                title=view.input.title,
                artist=view.input.artist,
                status=view.status,
                verdicts=check_verdicts(view),
                total_cost_usd=view.total_cost_usd,
                cost_complete=view.cost_complete,
                needs_recheck=view.run_id in marked,
                catalog_id=row["catalog_id"],
                created_at=view.created_at,
            )
        )
    return RunList(runs=runs, total=total, limit=limit, offset=offset)
