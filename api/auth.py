"""Small cookie-session helpers for local accounts and private guest history."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Request, Response

SESSION_COOKIE = "guanxiang_session"
GUEST_COOKIE = "guanxiang_guest"
SESSION_DAYS = int(os.getenv("GUANXIANG_SESSION_DAYS", "30"))
SESSION_SHORT_HOURS = int(os.getenv("GUANXIANG_SESSION_SHORT_HOURS", "12"))
PRIMARY_ADMIN_EMAIL = "ayuegege26@gmail.com"


def is_primary_admin(user) -> bool:
    """Return whether a row belongs to the hard-coded role owner."""
    return bool(user and str(user["email"] or "").strip().lower() == PRIMARY_ADMIN_EMAIL)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    rounds = 260_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return f"pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds_text, salt_hex, digest_hex = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds_text)
        ).hex()
        return hmac.compare_digest(candidate, digest_hex)
    except (TypeError, ValueError):
        return False


def _secure_cookie() -> bool:
    return os.getenv("GUANXIANG_COOKIE_SECURE", "false").lower() in {"1", "true", "yes"}


def set_guest_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        GUEST_COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True,
        samesite="lax", secure=_secure_cookie(), path="/",
    )


def ensure_guest_token(request: Request, response: Response) -> str:
    token = request.cookies.get(GUEST_COOKIE)
    if token:
        return token
    token = secrets.token_urlsafe(32)
    set_guest_cookie(response, token)
    return token


def issue_session(connection, response: Response, user_id: int, remember_device: bool = True) -> None:
    token = secrets.token_urlsafe(32)
    created_at = now_iso()
    lifetime = timedelta(days=SESSION_DAYS) if remember_device else timedelta(hours=SESSION_SHORT_HOURS)
    expires_at = (datetime.now(timezone.utc) + lifetime).isoformat()
    connection.execute(
        "INSERT INTO auth_sessions(token_hash, user_id, created_at, expires_at, last_seen_at) VALUES (?, ?, ?, ?, ?)",
        (hash_token(token), user_id, created_at, expires_at, created_at),
    )
    cookie_options = {
        "httponly": True,
        "samesite": "lax",
        "secure": _secure_cookie(),
        "path": "/",
    }
    if remember_device:
        cookie_options["max_age"] = SESSION_DAYS * 86400
    response.set_cookie(SESSION_COOKIE, token, **cookie_options)


def clear_session(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def current_user(connection, request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    row = connection.execute(
        """SELECT users.id, users.email, users.username, users.role, users.status,
                  users.ai_analysis_enabled, users.suspension_reason_code,
                  users.suspension_reason, users.suspended_at,
                  users.created_at, users.last_login_at
           FROM auth_sessions JOIN users ON users.id=auth_sessions.user_id
           WHERE auth_sessions.token_hash=? AND auth_sessions.expires_at>?""",
        (hash_token(token), now_iso()),
    ).fetchone()
    if row:
        connection.execute(
            "UPDATE auth_sessions SET last_seen_at=? WHERE token_hash=?", (now_iso(), hash_token(token))
        )
        connection.commit()
    return row


def is_admin(user) -> bool:
    return bool(user and user["role"] == "admin")
