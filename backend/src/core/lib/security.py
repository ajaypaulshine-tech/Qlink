"""Password hashing (argon2id) and access tokens (JWT, HS256).

    hashed = hash_password(plain)            verify_password(plain, hashed) -> bool
    token, jti = create_token(user_id)       claims = decode_token(token)   # raises ValueError

Tokens carry only the user id and a token id (`jti`): role and tenant come from the
user row on every request (`dependencies/auth.py`), so a deactivated or edited user is
cut off at once. `jti` lets logout revoke one token.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from src.core.artifacts.constants.default import SECURITY
from src.core.config import get_settings
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter

_hasher = PasswordHasher()


def hash_password(plain: str) -> str:
    m = Meter(SECURITY.METER_HASH_PASSWORD)
    try:
        return _hasher.hash(plain)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def verify_password(plain: str, hashed: str) -> bool:
    """False for a wrong password or an unreadable hash; never raises for those."""
    m = Meter(SECURITY.METER_VERIFY_PASSWORD)
    try:
        return _hasher.verify(hashed, plain)
    except (VerificationError, InvalidHashError):
        return False
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _secret() -> str:
    secret = get_settings().jwt_secret
    if not secret:
        raise ValueError(SECURITY.MSG_NO_SECRET)
    return secret


def create_token(user_id: str) -> tuple[str, str]:
    """A signed token for the user and its `jti`."""
    m = Meter(SECURITY.METER_CREATE_TOKEN)
    try:
        now = datetime.now(UTC)
        jti = new_id(SECURITY.JTI_PREFIX)
        claims = {
            SECURITY.CLAIM_SUB: user_id,
            SECURITY.CLAIM_JTI: jti,
            SECURITY.CLAIM_IAT: now,
            SECURITY.CLAIM_EXP: now + timedelta(minutes=get_settings().jwt_ttl_minutes),
        }
        return jwt.encode(claims, _secret(), algorithm=SECURITY.JWT_ALGORITHM), jti
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def decode_token(token: str) -> dict[str, Any]:
    """The verified claims; ValueError when the token is malformed, tampered with or expired."""
    m = Meter(SECURITY.METER_DECODE_TOKEN)
    try:
        return jwt.decode(
            token, _secret(), algorithms=[SECURITY.JWT_ALGORITHM], options=dict(require=list(SECURITY.REQUIRED_CLAIMS))
        )
    except jwt.PyJWTError as exc:
        m.warn(exc)
        raise ValueError(str(exc)) from exc
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def new_device_secret() -> str:
    """A random secret issued once to a device at registration."""
    m = Meter(SECURITY.METER_DEVICE_SECRET)
    try:
        return secrets.token_urlsafe(SECURITY.DEVICE_SECRET_BYTES)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def hash_device_secret(secret: str) -> str:
    """SHA-256 of a high-entropy random secret (a slow password hash adds nothing for 256 random bits)."""
    return hashlib.sha256(secret.encode(SECURITY.ENCODING)).hexdigest()


def verify_device_secret(secret: str, stored_hash: str | None) -> bool:
    """Constant-time check of a presented device secret."""
    m = Meter(SECURITY.METER_DEVICE_SECRET)
    try:
        if not stored_hash:
            return False
        return hmac.compare_digest(hash_device_secret(secret), stored_hash)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
