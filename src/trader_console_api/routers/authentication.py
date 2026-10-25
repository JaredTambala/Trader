"""Browser sign-in challenge and non-prompting exact-principal status."""

from typing import Any, cast

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

router = APIRouter(tags=["authentication"])


class AuthenticationStatus(BaseModel):
    """Public credential-check result with no password or connection information."""

    authenticated: bool
    principal_id: str | None = None
    scope_id: str | None = None


@router.get("/api/authentication", response_model=AuthenticationStatus)
async def get_authentication(
    request: Request, response: Response, sign_in: bool = False
) -> Any:
    """Check identity without prompting, or challenge and return to Connection.

    The explicit sign-in navigation uses the browser's native HTTP Basic dialog.
    Its /api/ credential scope covers later same-origin API fetches. Status checks
    omit a challenge so merely opening Connection never opens a password dialog.
    """
    response.headers["Cache-Control"] = "no-store"
    provider = cast(Any, getattr(request.app.state, "authentication_provider", None))
    if provider is None:
        if sign_in:
            raise HTTPException(401, "This deployment has no authentication provider")
        return AuthenticationStatus(authenticated=False)
    try:
        principal = await provider.authenticate(request)
    except HTTPException as exc:
        if exc.status_code != 401 or sign_in:
            raise
        return AuthenticationStatus(authenticated=False)
    if sign_in:
        return RedirectResponse(
            "/", status_code=303, headers={"Cache-Control": "no-store"}
        )
    return AuthenticationStatus(
        authenticated=True,
        principal_id=principal.principal_id,
        scope_id=request.app.state.scope.scope_id,
    )
