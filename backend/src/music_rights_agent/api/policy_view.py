"""What a user sees of a policy check: the check is shared, the runs it marked are not.

A policy check belongs to nobody (it reads the policy pages, not a user's data), so every signed-in
user can read it. `ChangeReview.runs_marked` lists run ids of all users, so it is cut down to the
runs of the one who asks.
"""

from typing import Any

from music_rights_agent.schemas.policy_watch import PolicyCheck
from music_rights_agent.storage.runs import owned_run_ids


async def check_for_user(db: Any, check: PolicyCheck, owner_id: str) -> PolicyCheck:
    marked = [
        run_id for snapshot in check.snapshots if snapshot.review
        for run_id in snapshot.review.runs_marked
    ]
    if not marked:
        return check
    mine = await owned_run_ids(db, owner_id, marked)
    snapshots = [
        s.model_copy(update={"review": s.review.model_copy(update={
            "runs_marked": [r for r in s.review.runs_marked if r in mine]
        })}) if s.review else s
        for s in check.snapshots
    ]
    return check.model_copy(update={"snapshots": snapshots})
