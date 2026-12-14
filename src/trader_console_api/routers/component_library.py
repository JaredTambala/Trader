"""Bounded authenticated Library collection, exact definition and history routes."""

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..component_library_contracts import (
    ComponentEvidenceKind, ComponentEvidencePage, ComponentLibraryDetail, ComponentLibraryPage, ComponentLibraryQuery,
    ComponentSourceCheck, SourcePassage,
)
from ..contracts import ApiError, TraderPrincipal
from ..services.component_library import (
    ComponentLibraryAuthorityError, ComponentLibraryInvalid, ComponentLibraryNotFound,
    ComponentLibraryService, ConsoleDatabaseUnavailable,
)
from .paper_operator_commands import require_operator_principal

router = APIRouter(prefix="/api/library/components", tags=["component-library"])
_ERRORS: dict[int | str, dict[str, Any]] = {status: {"model": ApiError} for status in (401, 403, 404, 409, 422, 503)}
Identity = Annotated[str, Path(pattern=r"^component_[0-9a-f]{16}$")]
Principal = Annotated[TraderPrincipal, Depends(require_operator_principal)]


def get_component_library_service(request: Request) -> ComponentLibraryService:
    """Resolve the process-composed query service without database construction."""
    return cast(ComponentLibraryService, request.app.state.component_library_service)


Service = Annotated[ComponentLibraryService, Depends(get_component_library_service)]


def _failure(exc: Exception) -> JSONResponse:
    for kind, status, code in (
        (ComponentLibraryAuthorityError, 403, "library_human_required"),
        (ComponentLibraryNotFound, 404, "component_not_found"),
        (ComponentLibraryInvalid, 409, "component_library_invalid"),
        (ConsoleDatabaseUnavailable, 503, "database_unavailable"),
    ):
        if isinstance(exc, kind):
            message = "Component Library storage is unavailable" if status == 503 else str(exc)
            return JSONResponse(status_code=status, content=ApiError(code=code, message=message).model_dump(),
                                headers={"Cache-Control": "no-store"})
    raise exc


@router.get("", response_model=ComponentLibraryPage, responses=_ERRORS)
async def list_components(response: Response, principal: Principal, service: Service,
                          query: Annotated[ComponentLibraryQuery, Query()]) -> ComponentLibraryPage | JSONResponse:
    """Search and filter a stable page of all owner-visible semantic versions."""
    try:
        result = await service.list(principal, query)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{definition_id}", response_model=ComponentLibraryDetail, responses=_ERRORS)
async def get_component(definition_id: Identity, response: Response, principal: Principal,
                        service: Service) -> ComponentLibraryDetail | JSONResponse:
    """Reopen an exact canonical definition with independent check and decision facts."""
    try:
        result = await service.get(principal, definition_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{definition_id}/adoptions/{receipt_id}", response_model=ComponentLibraryDetail, responses=_ERRORS)
async def get_adoption(definition_id: Identity, receipt_id: Annotated[str, Path(min_length=1, max_length=160)],
                       response: Response, principal: Principal, service: Service) -> ComponentLibraryDetail | JSONResponse:
    """Reopen the exact human adoption used to prepare a study handoff."""
    try:
        result = await service.adoption(principal, definition_id, receipt_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{definition_id}/history", response_model=ComponentLibraryPage, responses=_ERRORS)
async def component_history(definition_id: Identity, response: Response, principal: Principal,
                            service: Service, query: Annotated[ComponentLibraryQuery, Query()]
                            ) -> ComponentLibraryPage | JSONResponse:
    """Page every immutable version in the selected definition's predecessor lineage."""
    try:
        result = await service.list(principal, query, history=definition_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{definition_id}/sources", response_model=ComponentSourceCheck, responses=_ERRORS)
async def component_sources(definition_id: Identity, response: Response, principal: Principal,
                            service: Service) -> ComponentSourceCheck | JSONResponse:
    """Read the recorded origins and citations for this exact revision."""
    try:
        result = await service.sources(principal, definition_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{definition_id}/sources/{citation_id}/document", response_class=Response, responses={
    **_ERRORS, 200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}},
})
async def component_document(definition_id: Identity, citation_id: Annotated[str, Path(pattern=r"^[a-f0-9]{64}$")],
                             principal: Principal, service: Service) -> Response:
    """Open a whole authorised textbook for local reading, without caching or executing its contents."""
    try:
        original = await service.document(principal, definition_id, citation_id)
    except Exception as exc:
        return _failure(exc)
    return Response(original, media_type="application/pdf", headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "attachment", "Content-Security-Policy": "sandbox; default-src 'none'",
    })


@router.get("/{definition_id}/sources/{citation_id}", response_model=SourcePassage, responses=_ERRORS)
async def component_passage(definition_id: Identity, citation_id: Annotated[str, Path(pattern=r"^[a-f0-9]{64}$")],
                            response: Response, principal: Principal, service: Service) -> SourcePassage | JSONResponse:
    """Recheck permission and open one exact passage without accepting browser file paths."""
    try:
        result = await service.passage(principal, definition_id, citation_id)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/formal-reports/{artifact_id}", response_model=ComponentEvidencePage, responses=_ERRORS)
async def formal_report(artifact_id: Annotated[str, Path(min_length=1, max_length=200)], response: Response,
                        principal: Principal, service: Service) -> ComponentEvidencePage | JSONResponse:
    """Reopen the cited formal report and the exact definition recorded by its validator."""
    try:
        result = await service.evidence(principal, None, "component_formal_report", artifact_id, offset=0, limit=1)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{definition_id}/evidence/{artifact_id}", response_model=ComponentEvidencePage, responses=_ERRORS)
async def component_evidence(definition_id: Identity, artifact_id: Annotated[str, Path(min_length=1, max_length=200)],
                             artifact_type: ComponentEvidenceKind, response: Response,
                             principal: Principal, service: Service,
                             offset: Annotated[int, Query(ge=0)] = 0,
                             limit: Annotated[int, Query(ge=1, le=20)] = 10) -> ComponentEvidencePage | JSONResponse:
    """Page complete expected or actual case results tied to one exact meaning."""
    try:
        result = await service.evidence(principal, definition_id, artifact_type, artifact_id, offset=offset, limit=limit)
    except Exception as exc:
        return _failure(exc)
    response.headers["Cache-Control"] = "no-store"
    return result
