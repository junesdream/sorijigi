"""Service behind GET /catalogs/{catalog_id}: each run of the catalog as the run view sees it."""

from typing import Any

from music_rights_agent.api.run_view import build_run_view, check_verdicts
from music_rights_agent.config import Settings
from music_rights_agent.schemas.catalog import CatalogTrack, CatalogView
from music_rights_agent.storage.catalogs import catalog_run_ids
from music_rights_agent.storage.runs import get_run


async def build_catalog_view(graph: Any, db: Any, settings: Settings, catalog: dict) -> CatalogView:
    tracks: list[CatalogTrack] = []
    for row, run_id in enumerate(await catalog_run_ids(db, catalog["catalog_id"]), start=1):
        run = await get_run(db, run_id)
        if run is None:  # cannot happen: runs are never deleted
            continue
        view = await build_run_view(graph, run, settings)
        tracks.append(
            CatalogTrack(
                row=row,
                run_id=run_id,
                title=view.input.title,
                artist=view.input.artist,
                target_platforms=view.input.target_platforms,
                status=view.status,
                ai_tool=view.input.ai_tool,
                verdicts=check_verdicts(view),
                total_cost_usd=view.total_cost_usd,
                cost_complete=view.cost_complete,
            )
        )
    return CatalogView(
        catalog_id=catalog["catalog_id"],
        created_at=catalog["created_at"],
        budget_usd=catalog["budget_usd"],
        total_cost_usd=sum(t.total_cost_usd for t in tracks),
        cost_complete=all(t.cost_complete for t in tracks),
        tracks=tracks,
    )
