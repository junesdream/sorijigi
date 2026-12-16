"""Builds the upload pack of a finished, approved run: one structured-output model call, then the
code check (verify.py). A failed call raises UploadPackError; nothing is stored then.

Same building blocks as the checks (graph/agent.py): a tool-less agent with ToolStrategy, so an
invalid draft goes back to the model for a correction, plus the call limit, the PII masking and
the retries of check_middleware.
"""

import asyncio
import logging
import time
from datetime import UTC, datetime
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy

from music_rights_agent.config import get_settings
from music_rights_agent.graph.agent import check_middleware
from music_rights_agent.graph.usage import record_usage
from music_rights_agent.llm import get_llm
from music_rights_agent.schemas.report import Report
from music_rights_agent.schemas.track import Platform
from music_rights_agent.schemas.upload_pack import UploadPack, UploadPackDraft
from music_rights_agent.upload_pack.markdown import render_markdown
from music_rights_agent.upload_pack.prompts import PACK_SYSTEM_PROMPT, build_messages
from music_rights_agent.upload_pack.select import split_platforms, usable_results
from music_rights_agent.upload_pack.verify import verify_draft

logger = logging.getLogger(__name__)


class UploadPackError(RuntimeError):
    """The model call failed, timed out or returned no valid draft."""


@lru_cache
def _pack_agent():
    return create_agent(
        model=get_llm(),
        tools=[],
        system_prompt=PACK_SYSTEM_PROMPT,
        response_format=ToolStrategy(UploadPackDraft),
        middleware=check_middleware(with_tools=False),
    )


async def _draft(
    report: Report, eligible: list[Platform], usable: dict
) -> tuple[UploadPackDraft, float | None]:
    """The model's draft and the cost OpenRouter reported for it (None if not reported)."""
    messages = build_messages(report, eligible, usable)
    started = time.perf_counter()
    with record_usage() as usage:
        try:
            result = await asyncio.wait_for(
                _pack_agent().ainvoke({"messages": messages}),
                timeout=get_settings().node_timeout_s,
            )
        except Exception as exc:  # the log has the details, the API a fixed text
            logger.exception("Upload pack failed")
            raise UploadPackError("the model call failed or timed out") from exc
    draft = result.get("structured_response")
    if draft is None:
        raise UploadPackError("the model returned no structured answer")
    return draft, usage.snapshot("upload_pack", time.perf_counter() - started).cost_usd


async def build_upload_pack(run_id: str, report: Report) -> UploadPack:
    """The verified pack for the platforms the user chose. Without a platform that can get one
    (all stopped or not allowed) there is no model call."""
    eligible, skipped = split_platforms(report)
    usable = usable_results(report)
    packs, removed, cost = [], 0, 0.0  # no model call, no cost
    if eligible:
        draft, cost = await _draft(report, eligible, usable)
        packs, no_pack, removed = verify_draft(draft, eligible, usable, report.track.language)
        skipped += no_pack
    pack = UploadPack(
        run_id=run_id,
        generated_at=datetime.now(UTC),
        model=get_settings().agent_model,
        platforms=packs,
        skipped=skipped,
        removed_items=removed,
        cost_usd=cost,
        markdown="",
    )
    return pack.model_copy(update={"markdown": render_markdown(pack, report.track)})
