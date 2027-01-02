import math
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.config import INTERNAL_API_KEY, USER_RATE_LIMIT_REQUESTS, USER_RATE_LIMIT_WINDOW_SECONDS
from app.db import audit_log_collection, rate_limits_collection, revoked_tokens_collection, users_collection
from app.security import decode_access_token, is_password_expired
from app.security_log import log_security_event

NOT_AUTHENTICATED_MESSAGE = "Niste prijavljeni ili je sesija istekla."
INTERNAL_ACCESS_DENIED_MESSAGE = "Pristup nije dozvoljen."
ADMIN_ACCESS_DENIED_MESSAGE = "Nemate dozvolu za ovu akciju."
ADMIN_ROLE = "admin"
TOO_MANY_REQUESTS_MESSAGE = "Previše zahteva. Pokušajte ponovo za minut."

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=NOT_AUTHENTICATED_MESSAGE,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _increment_request_counter(counter_id: str, expires_at: datetime) -> int:
    counter = rate_limits_collection.find_one_and_update(
        {"_id": counter_id},
        {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires_at}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return counter["count"]


def _enforce_rate_limit(user_id: str) -> None:
    now = datetime.now(timezone.utc)
    window = int(now.timestamp()) // USER_RATE_LIMIT_WINDOW_SECONDS
    window_end = datetime.fromtimestamp((window + 1) * USER_RATE_LIMIT_WINDOW_SECONDS, timezone.utc)
    counter_id = f"{user_id}:{window}"
    expires_at = window_end + timedelta(minutes=1)
    try:
        count = _increment_request_counter(counter_id, expires_at)
    except DuplicateKeyError:
        count = _increment_request_counter(counter_id, expires_at)

    if count <= USER_RATE_LIMIT_REQUESTS:
        return

    if count == USER_RATE_LIMIT_REQUESTS + 1:
        audit_log_collection.insert_one(
            {
                "user_id": user_id,
                "event": "RATE_LIMIT_EXCEEDED",
                "limit": USER_RATE_LIMIT_REQUESTS,
                "window_seconds": USER_RATE_LIMIT_WINDOW_SECONDS,
                "created_at": now,
            }
        )
        log_security_event("RATE_LIMIT_EXCEEDED", user_id)
    retry_after = max(1, math.ceil((window_end - now).total_seconds()))
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=TOO_MANY_REQUESTS_MESSAGE,
        headers={"Retry-After": str(retry_after)},
    )


def _invalid_token(reason: str, user_id=None) -> HTTPException:
    log_security_event("INVALID_TOKEN", user_id, reason=reason)
    return _unauthorized()


def get_current_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if credentials is None:
        log_security_event("ACCESS_DENIED", reason="NO_TOKEN")
        raise _unauthorized()

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _invalid_token("EXPIRED")
    except jwt.InvalidSignatureError:
        raise _invalid_token("INVALID_SIGNATURE")
    except jwt.InvalidTokenError:
        raise _invalid_token("MALFORMED")

    if revoked_tokens_collection.find_one({"jti": payload["jti"]}, {"_id": 1}):
        raise _invalid_token("REVOKED", payload["sub"])

    try:
        user_id = ObjectId(payload["sub"])
    except (InvalidId, TypeError):
        raise _invalid_token("MALFORMED")

    user = users_collection.find_one({"_id": user_id}, {"password_changed_at": 1})
    if not user:
        raise _invalid_token("USER_NOT_FOUND", user_id)

    password_changed_at = user.get("password_changed_at")
    if password_changed_at and payload["iat"] < password_changed_at.timestamp():
        raise _invalid_token("ISSUED_BEFORE_PASSWORD_CHANGE", user_id)

    if is_password_expired(password_changed_at):
        raise _invalid_token("PASSWORD_EXPIRED", user_id)

    _enforce_rate_limit(str(user_id))
    return payload


def require_admin(token: dict = Depends(get_current_token)) -> dict:
    user = users_collection.find_one({"_id": ObjectId(token["sub"])}, {"role": 1})
    if not user or user.get("role") != ADMIN_ROLE:
        log_security_event("ACCESS_DENIED", token["sub"], reason="NOT_ADMIN")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ADMIN_ACCESS_DENIED_MESSAGE)
    return token


def require_internal_service(x_internal_api_key: str | None = Header(default=None)) -> None:
    if not x_internal_api_key or not secrets.compare_digest(
        x_internal_api_key.encode("utf-8"), INTERNAL_API_KEY.encode("utf-8")
    ):
        log_security_event("ACCESS_DENIED", reason="INVALID_INTERNAL_KEY")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=INTERNAL_ACCESS_DENIED_MESSAGE)