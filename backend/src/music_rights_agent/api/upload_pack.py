"""Service behind POST /runs/{run_id}/upload-pack: the pack of an approved run, cached."""

from typing import Any

from fastapi import HTTPException, status
from pydantic import ValidationError

from music_rights_agent.api.budget import ensure_daily_budget
from music_rights_agent.config import Settings
from music_rights_agent.graph.builder import run_config
from music_rights_agent.schemas.report import ReportStatus
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.schemas.upload_pack import UploadPack
from music_rights_agent.storage.runs import add_cost
from music_rights_agent.storage.upload_packs import get_pack_json, save_pack_json
from music_rights_agent.upload_pack.generate import UploadPackError, build_upload_pack

APPROVED = {ReportStatus.APPROVED, ReportStatus.EDITED}


async def _cached(db: Any, run_id: str) -> UploadPack | None:
    stored = await get_pack_json(db, run_id)
    if stored is None:
        return None
    try:
        return UploadPack.model_validate_json(stored)
    except ValidationError:  # written by an older version: generate it again
        return None


async def get_upload_pack(
    graph: Any, db: Any, settings: Settings, active: set[str], run: dict
) -> UploadPack:
    """The cached pack, or a new one. 409: the run is not done, its report was rejected, or the
    pack is being generated. 429: daily budget. 502: the model call failed (nothing stored).

    The run id is claimed like in the stream (check and add without an await in between), so a
    second request for the same run does not start a second model call."""
    run_id = run["run_id"]
    if (cached := await _cached(db, run_id)) is not None:
        return cached
    if run["status"] != RunStatus.DONE.value:
        raise HTTPException(status.HTTP_409_CONFLICT, "the upload pack needs a finished run")
    report = (await graph.aget_state(run_config(run_id))).values.get("report")
    if report is None or report.status not in APPROVED:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "the upload pack is only available after a human approved"
        )
    if run_id in active:
        raise HTTPException(status.HTTP_409_CONFLICT, "the upload pack is being generated")
    active.add(run_id)
    try:
        await ensure_daily_budget(db, settings, run["owner_id"])
        try:
            pack = await build_upload_pack(run_id, report)
        except UploadPackError as exc:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY, f"The upload pack could not be generated: {exc}."
            ) from exc
        await save_pack_json(db, run_id, pack.model_dump_json())
        if pack.cost_usd:
            await add_cost(db, run_id, pack.cost_usd)
        return pack
    finally:
        active.discard(run_id)
