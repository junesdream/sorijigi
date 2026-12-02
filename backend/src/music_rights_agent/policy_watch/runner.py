"""One policy check over all snapshots: fetch, convert, compare, assess, summarize.

Code does everything but the judgement: the model only says whether a difference matters
(assess.py). A failing snapshot never stops the others. Nothing is written to data/policies and
nothing is re-ingested: a relevant change is a hint for a human to read the page and update the
snapshot by hand.
"""

import asyncio
import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

import httpx

from music_rights_agent.config import Settings
from music_rights_agent.policy_watch.assess import AssessmentError, assess_change
from music_rights_agent.policy_watch.convert import ConvertError, html_to_markdown
from music_rights_agent.policy_watch.diff import MIN_FOUND_SHARE, compare
from music_rights_agent.policy_watch.fetch import FetchError, allowed_hosts, fetch_page
from music_rights_agent.policy_watch.snapshots import Snapshot, load_snapshots
from music_rights_agent.schemas.policy_watch import (
    PolicyCheck,
    PolicyCheckSummary,
    SectionChange,
    SnapshotCheck,
)

logger = logging.getLogger(__name__)

FETCH_CONCURRENCY = 5
ASSESS_CONCURRENCY = 3
NO_URL = "the snapshot has no url in its front matter"
NOT_COMPARABLE = (
    "less than {share:.0%} of the snapshot's text was found on the page; it may be another page, "
    "need JavaScript, block the watcher or be rewritten. Check it by hand."
)
COST_CAP = "not assessed: the cost limit of a check (MAX_COST_USD) was reached"


@dataclass
class _Spend:
    total: float = 0.0
    unpriced: bool = False  # a call came back without a cost

    def add(self, cost: float | None) -> None:
        if cost is None:
            self.unpriced = True
        else:
            self.total += cost


def diff_hash(changes: list[SectionChange]) -> str:
    """Same differences, same hash: the earlier assessment is reused instead of a new call."""
    digest = hashlib.sha256()
    for change in changes:
        digest.update(f"{change.section}|{change.kind}|{change.diff}\n".encode())
    return digest.hexdigest()


async def _assess(
    snapshot: Snapshot, base: dict, changes: list[SectionChange], omitted: int, share: float,
    earlier: SnapshotCheck | None, limiter: asyncio.Semaphore, spend: _Spend, settings: Settings,
) -> SnapshotCheck:
    digest = diff_hash(changes)
    result = SnapshotCheck(
        **base, status="changed", found_share=share, changes=changes, changes_omitted=omitted,
        diff_hash=digest,
    )
    if earlier is not None and earlier.diff_hash == digest and earlier.assessment is not None:
        # The same differences: the assessment and the person's decision on them still hold.
        return result.model_copy(update={"assessment": earlier.assessment,
                                         "assessment_reused": True, "review": earlier.review})
    async with limiter:
        if spend.total >= settings.max_cost_usd:
            return result.model_copy(update={"note": COST_CAP})
        try:
            assessment, cost = await assess_change(snapshot, changes)
        except AssessmentError as exc:
            return result.model_copy(update={"note": f"not assessed: {exc}"})
        spend.add(cost)
    return result.model_copy(update={"assessment": assessment})


async def _check_snapshot(
    snapshot: Snapshot, hosts: set[str], client: httpx.AsyncClient, earlier: SnapshotCheck | None,
    fetching: asyncio.Semaphore, assessing: asyncio.Semaphore, spend: _Spend, settings: Settings,
) -> SnapshotCheck:
    base = {
        "file": snapshot.file, "source": snapshot.source, "title": snapshot.title,
        "url": snapshot.url, "as_of": snapshot.as_of,
    }
    if not snapshot.url:
        return SnapshotCheck(**base, status="error", note=NO_URL)
    try:
        async with fetching:
            page = await fetch_page(client, snapshot.url, hosts, settings.policy_fetch_timeout_s)
        markdown = await asyncio.to_thread(html_to_markdown, page.body, page.charset)
        comparison = await asyncio.to_thread(compare, snapshot.text, markdown)
    except (FetchError, ConvertError) as exc:
        return SnapshotCheck(**base, status="error", note=f"not checked: {exc}")
    except Exception as exc:  # one broken page must not stop the others; the log has the details
        logger.exception("Policy check failed for %s", snapshot.file)
        return SnapshotCheck(
            **base, status="error", note=f"not checked: unexpected {type(exc).__name__}"
        )
    share = comparison.found_share
    if share < MIN_FOUND_SHARE:
        return SnapshotCheck(
            **base, status="not_comparable", found_share=share,
            note=NOT_COMPARABLE.format(share=MIN_FOUND_SHARE),
        )
    if not comparison.changes:
        return SnapshotCheck(**base, status="unchanged", found_share=share)
    return await _assess(
        snapshot, base, comparison.changes, comparison.omitted, share, earlier, assessing, spend,
        settings,
    )


def summarize(snapshots: list[SnapshotCheck]) -> PolicyCheckSummary:
    def count(status: str) -> int:
        return sum(1 for s in snapshots if s.status == status)

    return PolicyCheckSummary(
        total=len(snapshots),
        unchanged=count("unchanged"),
        changed=count("changed"),
        relevant=sum(1 for s in snapshots if s.assessment is not None and s.assessment.relevant),
        not_comparable=count("not_comparable"),
        errors=count("error"),
    )


async def run_policy_check(
    settings: Settings, client: httpx.AsyncClient, previous: PolicyCheck | None = None, *,
    check_id: str | None = None, created_at: datetime | None = None,
) -> PolicyCheck:
    """Checks every snapshot of data/policies against its live page. `previous` (the latest
    finished check) lets an unchanged difference reuse its earlier assessment and its review.
    The id and start time of a check that was already stored as running can be passed."""
    started = created_at or datetime.now(UTC)
    snapshots = load_snapshots(settings.policies_dir)
    hosts = allowed_hosts([snapshot.url for snapshot in snapshots])
    earlier = {s.file: s for s in previous.snapshots} if previous else {}
    fetching, assessing, spend = (
        asyncio.Semaphore(FETCH_CONCURRENCY), asyncio.Semaphore(ASSESS_CONCURRENCY), _Spend()
    )
    results = await asyncio.gather(*(
        _check_snapshot(
            snapshot, hosts, client, earlier.get(snapshot.file), fetching, assessing, spend,
            settings,
        )
        for snapshot in snapshots
    ))
    return PolicyCheck(
        check_id=check_id or uuid4().hex,
        status="done",
        created_at=started,
        finished_at=datetime.now(UTC),
        model=settings.agent_model,
        summary=summarize(results),
        snapshots=list(results),
        cost_usd=None if spend.unpriced else round(spend.total, 6),
    )
