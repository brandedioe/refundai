"""Shared FastAPI dependencies.

Admin authentication: a single shared token (X-Admin-Token header) guards
the admin endpoints and the admin-facing refund reads. It is demo-grade
auth for a take-home — a shared token, not per-user accounts — and it is
documented as such in the README. The default token is the documented dev
value "change-me"; set ADMIN_TOKEN in the environment for anything real.
"""

from fastapi import Header, HTTPException

from .config import settings


def require_admin(
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> bool:
    """Require the admin token on an endpoint. Missing or wrong token gets
    a 401. An empty configured token matches nothing (fail closed)."""
    if not settings.admin_token or x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="Admin token required")
    return True
