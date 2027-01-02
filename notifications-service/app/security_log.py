import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

from fastapi import Request
from fastapi.exceptions import RequestValidationError

from app.config import SECURITY_LOG_FILE

SERVICE_NAME = "notifications"

current_request: ContextVar[Request | None] = ContextVar("current_request", default=None)


class RequestContextMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            current_request.set(Request(scope))
        await self.app(scope, receive, send)


def _create_logger() -> logging.Logger:
    handlers = [logging.StreamHandler(sys.stdout)]
    if SECURITY_LOG_FILE:
        handlers.append(logging.FileHandler(SECURITY_LOG_FILE, encoding="utf-8"))

    security_logger = logging.getLogger("security")
    security_logger.setLevel(logging.INFO)
    security_logger.propagate = False
    for handler in handlers:
        security_logger.addHandler(handler)
    return security_logger


security_logger = _create_logger()


def client_ip() -> str | None:
    request = current_request.get()
    if request is None:
        return None
    return request.headers.get("X-Real-IP") or (request.client.host if request.client else None)


def _request_details() -> dict:
    request = current_request.get()
    if request is None:
        return {}
    route = request.scope.get("route")
    return {"ip": client_ip(), "method": request.method, "path": getattr(route, "path", None)}


def log_security_event(event: str, user_id=None, **details) -> None:
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "service": SERVICE_NAME,
        "event": event,
        "user_id": str(user_id) if user_id else None,
        **_request_details(),
        **details,
    }
    record = {key: value for key, value in record.items() if value is not None}
    security_logger.info(json.dumps(record, ensure_ascii=False))


def log_validation_failure(exc: RequestValidationError) -> None:
    fields = set()
    for error in exc.errors():
        loc = error.get("loc", ())
        if error.get("type") == "extra_forbidden":
            fields.add("unknown_field")
        elif len(loc) > 1 and isinstance(loc[1], str):
            fields.add(loc[1])
        else:
            fields.add("body")
    log_security_event("VALIDATION_FAILED", fields=sorted(fields))