"""Service behind POST /policy-checks: store a `running` check, finish it in a background task.

The POST only claims the slot, checks the budget and stores the check; the answer (202) carries
its id and the caller polls GET /policy-checks/{id}. One check runs at a time per process (like
the other services the claim has no await between the check and the set).
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status

from music_rights_agent.api.budget import ensure_daily_budget
from music_rights_agent.config import Settings
from music_rights_agent.policy_watch.fetch import make_client
from music_rights_agent.policy_watch.runner import run_policy_check
from music_rights_agent.schemas.policy_watch import PolicyCheck
from music_rights_agent.storage.policy_checks import (
    INTERRUPTED,
    insert_policy_check,
    latest_policy_check,
    update_policy_check,
)

logger = logging.getLogger(__name__)

FAILED = "the check failed unexpectedly; the server log has the details"


async def _finish_with_error(db: Any, check: PolicyCheck, message: str) -> None:
    failed = check.model_copy(
        update={"status": "error", "error": message, "finished_at": datetime.now(UTC)}
    )
    try:
        await update_policy_check(db, failed)
    except Exception:  # the row stays `running` until the next startup marks it
        logger.exception("Could not store the failed policy check %s", check.check_id)


async def _run(state: Any, settings: Settings, running: PolicyCheck, previous: Any) -> None:
    try:
        async with make_client(settings.policy_fetch_timeout_s) as client:
            done = await run_policy_check(
                settings, client, previous, check_id=running.check_id,
                created_at=running.created_at,
            )
        await update_policy_check(state.db, done)
    except asyncio.CancelledError:  # the server is shutting down
        await _finish_with_error(state.db, running, INTERRUPTED)
        raise
    except Exception:
        logger.exception("Policy check %s failed", running.check_id)
        await _finish_with_error(state.db, running, FAILED)
    finally:
        state.policy_check_active = False


async def start_policy_check(state: Any, settings: Settings) -> PolicyCheck:
    """The new check (status `running`); it is finished by a task in `state.policy_tasks`.
    409: a check is already running. 429: daily budget."""
    if state.policy_check_active:  # claimed before any await
        raise HTTPException(status.HTTP_409_CONFLICT, "a policy check is already running")
    state.policy_check_active = True
    try:
        await ensure_daily_budget(state.db, settings, None)  # a check is nobody's
        previous = await latest_policy_check(state.db, status="done")
        running = PolicyCheck(
            check_id=uuid4().hex, status="running", created_at=datetime.now(UTC),
            model=settings.agent_model,
        )
        await insert_policy_check(state.db, running)
    except BaseException:
        state.policy_check_active = False
        raise
    task = asyncio.create_task(_run(state, settings, running, previous))
    state.policy_tasks.add(task)  # the loop only holds weak references to tasks
    task.add_done_callback(state.policy_tasks.discard)
    return running
