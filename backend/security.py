"""Encrypted HttpOnly cookies, demo login and a small rate limiter.

Vercel functions keep no memory between requests, so session state travels in
cookies that are compressed and encrypted. The browser stores them but cannot
read or alter them.
"""
import base64
import hashlib
import json
import time
import uuid
import zlib
from collections import defaultdict, deque

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, Response

from . import config

COOKIE_LIMIT = 3800


def _fernet() -> Fernet:
    if len(config.SESSION_SECRET) < 32:
        raise HTTPException(503, "Server is not configured: SESSION_SECRET is missing or short.")
    digest = hashlib.sha256(config.SESSION_SECRET.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def seal(data: dict) -> str:
    raw = zlib.compress(json.dumps(data, separators=(",", ":")).encode())
    return _fernet().encrypt(raw).decode()


def read_cookie(request: Request, name: str) -> dict:
    token = request.cookies.get(name)
    if not token:
        return {}
    try:
        raw = _fernet().decrypt(token.encode(), ttl=config.SESSION_TTL)
        return json.loads(zlib.decompress(raw))
    except (InvalidToken, ValueError, zlib.error):
        return {}


def write_cookie(response: Response, name: str, data: dict) -> None:
    response.set_cookie(
        name,
        seal(data),
        max_age=config.SESSION_TTL,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite="strict",
        path="/api",
    )


def new_session(response: Response) -> None:
    write_cookie(response, "demo_auth", {"sid": str(uuid.uuid4())})


def require_session(request: Request) -> str:
    sid = read_cookie(request, "demo_auth").get("sid")
    if not sid:
        raise HTTPException(401, "Please sign in.")
    return sid


_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(key: str, limit: int, window: int = 60) -> None:
    """Best effort: each serverless instance counts separately."""
    now = time.monotonic()
    bucket = _hits[key]
    while bucket and now - bucket[0] > window:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(429, "Too many requests. Wait a minute and try again.")
    bucket.append(now)
