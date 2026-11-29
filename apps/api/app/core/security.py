"""Password hashing and JWT issue/verify."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from jose import JWTError, jwt

from app.core.config import get_settings
from app.core.errors import Unauthorized

_hasher = PasswordHasher()
TokenType = Literal["access", "refresh"]


def hash_password(raw: str) -> str:
    return _hasher.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, raw)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def _create_token(subject: str, token_type: TokenType, ttl: timedelta) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "typ": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def create_access_token(user_id: uuid.UUID) -> str:
    s = get_settings()
    return _create_token(str(user_id), "access", timedelta(minutes=s.access_token_ttl_minutes))


def create_refresh_token(user_id: uuid.UUID) -> str:
    s = get_settings()
    return _create_token(str(user_id), "refresh", timedelta(days=s.refresh_token_ttl_days))


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    jti: str
    expires_at: datetime


def decode_token(token: str, expected: TokenType) -> uuid.UUID:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except JWTError as exc:
        raise Unauthorized("令牌无效或已过期") from exc
    if payload.get("typ") != expected:
        raise Unauthorized("令牌类型不匹配")
    try:
        return uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise Unauthorized("令牌主体无效") from exc


def decode_claims(token: str, expected: TokenType) -> TokenClaims:
    """Full claims, needed for refresh-token rotation (jti + sub)."""
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
        if payload.get("typ") != expected:
            raise Unauthorized("令牌类型不匹配")
        return TokenClaims(
            user_id=uuid.UUID(payload["sub"]),
            jti=str(payload["jti"]),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=UTC),
        )
    except Unauthorized:
        raise
    except (JWTError, KeyError, ValueError, TypeError) as exc:
        raise Unauthorized("令牌无效或已过期") from exc
