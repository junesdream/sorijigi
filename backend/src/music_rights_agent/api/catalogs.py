"""Catalog mode: POST /catalogs (a CSV, one run per track) and GET /catalogs/{catalog_id}.

Thin on purpose. The runs it creates are ordinary runs (same table, same /runs/{id}/stream,
review and audio routes); the catalog adds the shared id and the shared budget. Like POST /runs,
creating a catalog never starts the graph.
"""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.api.budget import ensure_daily_budget
from music_rights_agent.api.catalog_csv import CatalogCsvError, parse_catalog_csv
from music_rights_agent.api.catalog_view import build_catalog_view
from music_rights_agent.api.uploads import MULTIPART_OVERHEAD, read_body, read_file_field
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.schemas.catalog import (
    CATALOG_MAX_BYTES,
    CatalogCreated,
    CatalogRejected,
    CatalogRowError,
    CatalogRunRef,
    CatalogView,
)
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.schemas.track import Language
from music_rights_agent.storage.catalogs import create_catalog, get_catalog


def _rejected(
    code: int, detail: str, errors: list[CatalogRowError] | None = None
) -> JSONResponse:
    body = CatalogRejected(detail=detail, errors=errors or [])
    return JSONResponse(body.model_dump(mode="json"), status_code=code)


async def _read_csv(request: Request) -> bytes | JSONResponse:
    """The CSV bytes of the `file` field (at most CATALOG_MAX_BYTES), or the error response."""
    too_large = f"The CSV is larger than {CATALOG_MAX_BYTES} bytes."
    body = await read_body(request, CATALOG_MAX_BYTES + MULTIPART_OVERHEAD)
    if body is None:
        return _rejected(413, too_large)
    data = await read_file_field(request, body, CATALOG_MAX_BYTES)
    if data is None:
        return _rejected(
            422,
            "Expected a multipart/form-data upload with a `file` field.",
        )
    if len(data) > CATALOG_MAX_BYTES:
        return _rejected(413, too_large)
    return data


def create_router(kit: AuthKit, limiter: Limiter, settings: Settings) -> APIRouter:
    """Router of the catalog routes (the rate limit of the POST comes from the settings)."""
    router = APIRouter(prefix="/catalogs", tags=["catalogs"])
    multipart = {"multipart/form-data": {"schema": {
        "type": "object",
        "properties": {"file": {"type": "string", "format": "binary"}},
        "required": ["file"],
    }}}

    @router.post(
        "",
        status_code=status.HTTP_201_CREATED,
        response_model=CatalogCreated,
        openapi_extra={"requestBody": {"required": True, "content": multipart}},
        responses={**responses.UNAUTHORIZED, **responses.CATALOG_TOO_LARGE,
                   **responses.CATALOG_REJECTED, **responses.RATE_LIMITED},
    )
    @limiter.limit(settings.rate_limit_catalogs)  # per user; needs the `request` argument
    async def post_catalog(
        request: Request, user: Annotated[User, Depends(kit.current_owner)],
        language: Language = Language.EN,
    ):
        db = request.app.state.db
        await ensure_daily_budget(db, settings, str(user.id))  # before the body is read
        data = await _read_csv(request)
        if isinstance(data, JSONResponse):
            return data
        try:
            tracks = parse_catalog_csv(data, language)
        except CatalogCsvError as exc:
            return _rejected(422, exc.detail, exc.errors)
        catalog_id = uuid4().hex
        runs = [(uuid4().hex, track.model_dump_json()) for track in tracks]  # run_id = thread_id
        await create_catalog(db, catalog_id, str(user.id), settings.catalog_budget_usd, runs)
        return CatalogCreated(
            catalog_id=catalog_id,
            budget_usd=settings.catalog_budget_usd,
            runs=[
                CatalogRunRef(
                    row=row, run_id=run_id, title=track.title, artist=track.artist,
                    target_platforms=track.target_platforms, status=RunStatus.CREATED,
                )
                for row, ((run_id, _), track) in enumerate(zip(runs, tracks, strict=True), 1)
            ],
        )

    @router.get(
        "/{catalog_id}",
        response_model=CatalogView,
        responses={**responses.UNAUTHORIZED, **responses.CATALOG_NOT_FOUND},
    )
    async def get_catalog_view(
        catalog_id: str, request: Request, user: Annotated[User, Depends(kit.current_owner)]
    ) -> CatalogView:
        state = request.app.state
        catalog = await get_catalog(state.db, catalog_id)
        if catalog is None or catalog["owner_id"] != str(user.id):  # like an unknown one
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown catalog")
        return await build_catalog_view(state.graph, state.db, state.settings, catalog)

    return router
