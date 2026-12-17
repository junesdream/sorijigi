"""Cost guards of the API, answered with 429 before any graph is started.

Both sum the costs stored in the `runs` table when a stream ends, so runs still in flight count
as 0 and concurrent starts can overshoot by their cost (docs/design/security.md).
"""

from typing import Any

from fastapi import HTTPException, status

from music_rights_agent.config import Settings
from music_rights_agent.money import format_usd
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.storage.catalogs import catalog_spent, get_catalog
from music_rights_agent.storage.policy_checks import policy_cost_today
from music_rights_agent.storage.runs import todays_cost


async def ensure_daily_budget(db: Any, settings: Settings, owner_id: str | None) -> None:
    """429 once the user's share of the day (USER_DAILY_BUDGET_USD) or the whole service's
    (DAILY_BUDGET_USD) is spent, UTC. Used by every route that spends on a model: POST /runs,
    /catalogs, /runs/{id}/upload-pack and /policy-checks, and GET /runs/{id}/stream for a run
    that has not started (ensure_start_budget). The user's share is their runs; a policy check
    is nobody's (`owner_id=None`) and only counts for the service."""
    mine = 0.0 if owner_id is None else await todays_cost(db, owner_id)
    if owner_id is not None and mine >= settings.user_daily_budget_usd:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Your daily budget of {format_usd(settings.user_daily_budget_usd)} is used up "
            f"({format_usd(mine)} spent today, UTC). Try again tomorrow.",
        )
    spent = await todays_cost(db) + await policy_cost_today(db)
    if spent >= settings.daily_budget_usd:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Daily budget of {format_usd(settings.daily_budget_usd)} reached "
            f"({format_usd(spent)} spent today, UTC). Try again tomorrow.",
        )


async def ensure_catalog_budget(db: Any, run: dict) -> None:
    """429 when a run of a catalog has not started and the catalog's total budget is used up.

    A run that has started (running, paused, interrupted, finished) is never refused here, so
    it can be resumed and reviewed; its own cost is limited by MAX_COST_USD."""
    catalog_id = run.get("catalog_id")
    if catalog_id is None or run["status"] != RunStatus.CREATED.value:
        return
    catalog = await get_catalog(db, catalog_id)
    if catalog is None:  # cannot happen (rows are created together); do not block a run on it
        return
    spent = await catalog_spent(db, catalog_id)
    if spent >= catalog["budget_usd"]:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Catalog budget of {format_usd(catalog['budget_usd'])} reached "
            f"({format_usd(spent)} spent). The remaining tracks are not started.",
        )


async def ensure_start_budget(db: Any, settings: Settings, run: dict) -> None:
    """429 before the first stream of a run when the daily budgets or its catalog's budget are
    used up. A run is created earlier (POST /runs, or 20 at once by a catalog) and may be started
    on another day or after other runs spent the budget, so the check at creation is not enough.
    A run that has started is never refused, so it can be resumed and reviewed."""
    if run["status"] != RunStatus.CREATED.value:
        return
    await ensure_daily_budget(db, settings, run["owner_id"])
    await ensure_catalog_budget(db, run)
