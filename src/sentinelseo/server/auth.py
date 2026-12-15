"""API tokens, login and rate limiting for server mode (WS10)."""
from __future__ import annotations

import os
import re
import secrets
import time
from collections import defaultdict
from typing import Any

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from sentinelseo.db.models import Base


class ServerUser(Base):
    __tablename__ = "server_user"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)


class ApiToken(Base):
    __tablename__ = "api_token"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String, default="")
    scopes: Mapped[str] = mapped_column(String, default="read,write")
    created_at: Mapped[float] = mapped_column(default=time.time)


def _hash_token(token: str) -> str:
    import hashlib

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    from argon2 import PasswordHasher

    return str(PasswordHasher().hash(password))


def verify_password(stored: str, password: str) -> bool:
    from argon2 import PasswordHasher
    from argon2.exceptions import VerifyMismatchError

    try:
        return bool(PasswordHasher().verify(stored, password))
    except VerifyMismatchError:
        return False


def bootstrap_user(db: Any) -> ServerUser | None:
    """Create the admin account from env on first server-mode login."""
    if db.query(ServerUser).first() is not None:
        return None
    username = (os.environ.get("SCRAWLY_ADMIN_USER") or "").strip()
    password = os.environ.get("SCRAWLY_ADMIN_PASSWORD") or ""
    if not username or not password:
        return None
    user = ServerUser(username=username, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    return user


def authenticate(db: Any, username: str, password: str) -> ServerUser | None:
    user = db.query(ServerUser).filter(ServerUser.username == username).first()
    if user is None:
        user = bootstrap_user(db)
        if user is None or user.username != username:
            return None
    return user if verify_password(user.password_hash, password) else None


def create_token(db: Any, name: str = "", scopes: str = "read,write") -> str:
    token = secrets.token_urlsafe(32)
    db.add(ApiToken(token_hash=_hash_token(token), name=name or "token", scopes=scopes))
    db.commit()
    return token


def token_record(db: Any, token: str) -> ApiToken | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", token or ""):
        return None
    record: ApiToken | None = db.query(ApiToken).filter(ApiToken.token_hash == _hash_token(token)).first()
    return record


# Simple in-memory sliding-window limiter; per-process is enough for the local
# server, and the counters are small and bounded.
_hits: dict[str, list[float]] = defaultdict(list)


def rate_limited(key: str, limit: int = 120, window: float = 60.0) -> bool:
    now = time.monotonic()
    bucket = [t for t in _hits[key] if now - t < window]
    _hits[key] = bucket
    if len(bucket) >= limit:
        return True
    bucket.append(now)
    return False


def bearer_token(headers: Any) -> str:
    value = ""
    for key, item in headers.items():
        name = key.decode("latin-1") if isinstance(key, bytes) else str(key)
        if name.lower() == "authorization":
            value = item.decode("latin-1") if isinstance(item, bytes) else str(item)
            break
    if value.lower().startswith("bearer "):
        return value[7:].strip()
    return ""
