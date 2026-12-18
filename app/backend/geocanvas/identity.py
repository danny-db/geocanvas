"""Who is calling, and the two workspace clients.

Every SQL statement runs as the signed-in user: the Apps proxy forwards the user's
token in `x-forwarded-access-token` when the app requests the `sql` user scope. The app's
service principal is used only for the model endpoint. Running locally, the CLI profile
stands in for the user.
"""
from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

from databricks.sdk import WorkspaceClient
from fastapi import HTTPException, Request

from .settings import load_settings


@dataclass(frozen=True)
class UserContext:
    email: str | None
    client: WorkspaceClient
    key: str
    """Stable per user, for caches. Never the token itself."""


_lock = threading.Lock()
_clients: dict[str, tuple[float, WorkspaceClient]] = {}


@lru_cache(maxsize=1)
def _local_client() -> WorkspaceClient:
    return WorkspaceClient(profile=load_settings().local_profile)


@lru_cache(maxsize=1)
def _local_email() -> str | None:
    try:
        return _local_client().current_user.me().user_name
    except Exception:
        return None


def _user_client(token: str) -> WorkspaceClient:
    """One client per token, kept for ten minutes. auth_type="pat" stops the SDK from also
    picking up the app principal's OAuth env vars, which would collide."""
    key = hashlib.sha256(token.encode()).hexdigest()
    now = time.time()
    with _lock:
        hit = _clients.get(key)
        if hit and now - hit[0] < 600:
            return hit[1]
        client = WorkspaceClient(host=load_settings().host, token=token, auth_type="pat")
        _clients[key] = (now, client)
        for k in [k for k, (t, _) in _clients.items() if now - t > 600]:
            del _clients[k]
        return client


def user_context(request: Request) -> UserContext:
    settings = load_settings()
    token = request.headers.get("x-forwarded-access-token")
    email = request.headers.get("x-forwarded-email") or request.headers.get("x-forwarded-preferred-username")
    if token:
        return UserContext(email, _user_client(token), hashlib.sha256((email or token).encode()).hexdigest()[:16])
    if settings.in_apps:
        raise HTTPException(401, "No user token. Enable user authorization with the sql scope for this app.")
    return UserContext(_local_email(), _local_client(), "local")


@lru_cache(maxsize=1)
def app_client() -> WorkspaceClient:
    """The app service principal in Databricks Apps; the CLI profile locally."""
    settings = load_settings()
    return WorkspaceClient() if settings.in_apps else _local_client()
