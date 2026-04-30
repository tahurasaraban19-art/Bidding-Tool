"""
Security primitives: password hashing, JWT, role guards, cookies.

Extracted from ``server.py`` to make the auth surface easier to reason about
and to enable unit-testing of the helpers without spinning up FastAPI.

NOTE: ``server.py`` continues to import the symbols directly from this module,
so route handlers do not need to change to start using these helpers.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Set

import bcrypt
import jwt
from fastapi import HTTPException, Request, Response

JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALGO = "HS256"

ROLES_BUYER: Set[str] = {
    "buyer_admin", "buyer_creator", "buyer_reviewer",
    "buyer_approver", "buyer_observer",
}
ROLES_SUPPLIER: Set[str] = {"supplier_admin", "supplier_bidder"}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": now_utc() + timedelta(hours=12),
        "type": "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)


def decode_access_token(token: str) -> dict:
    payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("type != access")
    return payload


def extract_token(request: Request) -> str:
    """Cookie first, ``Authorization: Bearer`` fallback."""
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(401, "Not authenticated")
    return token


def set_auth_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(
        key="access_token", value=token, httponly=True,
        secure=True, samesite="none", max_age=12 * 3600, path="/",
    )


def clear_auth_cookie(resp: Response) -> None:
    resp.delete_cookie("access_token", path="/")
