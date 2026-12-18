"""Static API-key authentication."""

from __future__ import annotations

import hmac
from typing import Callable, Optional

from fastapi import Header

from app.schemas import GatewayError


def make_key_checker(keys: set[str]) -> Callable[..., str]:
    """Return a FastAPI dependency that validates `Authorization: Bearer <key>`."""

    def check_key(authorization: Optional[str] = Header(default=None)) -> str:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise GatewayError(401, "unauthorized", "Missing or invalid API key")
        token = authorization[7:].strip()
        if not any(hmac.compare_digest(token, k) for k in keys):
            raise GatewayError(401, "unauthorized", "Missing or invalid API key")
        return token

    return check_key
