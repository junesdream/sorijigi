"""Service behind POST /policy-checks/{id}/review: a person accepts or dismisses relevant changes.

Accepting marks the finished runs whose approved report cites the changed snapshot file as
`needs_recheck` (storage/rechecks.py, shown in GET /runs/{id}). Nothing else happens: no snapshot
is edited, nothing is re-ingested, no run or report is touched. Decisions are final.
"""

import asyncio
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status

from music_rights_agent.api.upload_pack import APPROVED
from music_rights_agent.graph.builder import run_config
from music_rights_agent.schemas.policy_watch import (
    ChangeReview,
    PolicyCheck,
    PolicyReview,
    SnapshotCheck,
)
from music_rights_agent.schemas.run import RecheckReason
from music_rights_agent.storage.policy_checks import get_policy_check, update_policy_check
from music_rights_agent.storage.rechecks import mark_rechecks
from music_rights_agent.storage.runs import done_run_ids


async def runs_citing(graph: Any, db: Any, file: str) -> list[str]:
    """Ids of the finished runs whose approved (or edited) report has evidence from `file`.
    A rejected report was thrown away by a person, so its run is not marked."""
    cited: list[str] = []
    for run_id in await done_run_ids(db):
        values = (await graph.aget_state(run_config(run_id))).values or {}
        report = values.get("report")
        if report is None or report.status not in APPROVED:
            continue
        if any(e.file == file for check in report.checks for e in check.evidence):
            cited.append(run_id)
    return cited


def _undecided_changes(check: PolicyCheck, review: PolicyReview) -> dict[str, SnapshotCheck]:
    """The snapshot of every decision. 422: a file that is not a relevant change of this check.
    409: a change that was already decided. Nothing is applied before all pass."""
    by_file = {s.file: s for s in check.snapshots}
    found: dict[str, SnapshotCheck] = {}
    for decision in review.decisions:
        snapshot = by_file.get(decision.file)
        if snapshot is None or snapshot.assessment is None or not snapshot.assessment.relevant:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"{decision.file} is not a relevant change of this check",
            )
        if snapshot.review is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"{decision.file} was already reviewed"
            )
        found[decision.file] = snapshot
    return found


async def review_policy_check(
    graph: Any, db: Any, lock: asyncio.Lock, check_id: str, review: PolicyReview
) -> PolicyCheck:
    """The check with the new decisions. 404: unknown check. 409: the check is not finished, or
    a change was already reviewed. 422: a decision for a file that is not a relevant change.

    The lock serializes reviews: a review reads the check, awaits the run lookups and writes it
    back, so two reviews of one check would otherwise overwrite each other."""
    async with lock:
        check = await get_policy_check(db, check_id)
        if check is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown policy check")
        if check.status != "done":
            raise HTTPException(status.HTTP_409_CONFLICT, "the policy check is not finished")
        snapshots = _undecided_changes(check, review)
        decided: dict[str, SnapshotCheck] = {}
        now = datetime.now(UTC)
        for decision in review.decisions:
            snapshot = snapshots[decision.file]
            marked: list[str] = []
            if decision.decision == "accept" and snapshot.assessment is not None:
                marked = await runs_citing(graph, db, snapshot.file)
                await mark_rechecks(db, marked, RecheckReason(
                    file=snapshot.file, source=snapshot.source, title=snapshot.title,
                    check_id=check.check_id, summary=snapshot.assessment.summary, marked_at=now,
                ))
            decided[snapshot.file] = snapshot.model_copy(update={"review": ChangeReview(
                decision=decision.decision, note=decision.note, decided_at=now, runs_marked=marked,
            )})
        updated = check.model_copy(update={
            "snapshots": [decided.get(s.file, s) for s in check.snapshots]
        })
        await update_policy_check(db, updated)
        return updated
