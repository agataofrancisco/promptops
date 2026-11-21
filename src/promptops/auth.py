"""Demo Bearer authentication and role dependencies."""

import hmac
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import Depends, Header, HTTPException, status
from pydantic import BaseModel

from promptops.config import Settings, get_settings

Role = Literal["viewer", "maintainer"]


class Principal(BaseModel):
    """Fixed demo identity associated with a configured server-side token."""

    user_id: str
    tenant_id: str
    role: Role


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing bearer token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_principal(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    """Resolve a demo principal; request-supplied identity fields are ignored."""

    if not settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo auth disabled",
        )
    if not settings.demo_viewer_token or not settings.demo_maintainer_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo auth unconfigured",
        )
    scheme, separator, credentials = (authorization or "").partition(" ")
    credentials = credentials.lstrip(" ")
    if scheme.lower() != "bearer" or not separator or not credentials:
        raise _unauthorized()

    token = credentials
    viewer_token = settings.demo_viewer_token.get_secret_value()
    maintainer_token = settings.demo_maintainer_token.get_secret_value()
    token_bytes = token.encode("utf-8")
    viewer_match = hmac.compare_digest(token_bytes, viewer_token.encode("utf-8"))
    maintainer_match = hmac.compare_digest(token_bytes, maintainer_token.encode("utf-8"))
    if maintainer_match:
        return Principal(user_id="demo-maintainer", tenant_id="demo", role="maintainer")
    if viewer_match:
        return Principal(user_id="demo-viewer", tenant_id="demo", role="viewer")
    raise _unauthorized()


def require_roles(*allowed_roles: Role) -> Callable[..., Principal]:
    """Build a dependency that requires one of the listed roles."""

    def dependency(principal: Annotated[Principal, Depends(get_current_principal)]) -> Principal:
        if principal.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role",
            )
        return principal

    return dependency
