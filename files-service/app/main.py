from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.auth import check_users_service, get_current_user
from app.db import client, ensure_indexes
from app.routes import router
from app.security_log import RequestContextMiddleware, log_validation_failure
from app.storage import ensure_bucket

DEFAULT_MESSAGES = {
    "missing": "Polje je obavezno.",
    "extra_forbidden": "Polje nije dozvoljeno.",
    "string_type": "Polje mora biti tekst.",
    "string_too_long": "Vrednost je predugačka.",
    "string_pattern_mismatch": "Vrednost nije u ispravnom formatu.",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_indexes()
    ensure_bucket()
    yield


app = FastAPI(title="Files Service", lifespan=lifespan)

app.add_middleware(RequestContextMiddleware)
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    log_validation_failure(exc)

    errors = {}
    for error in exc.errors():
        loc = error.get("loc", ())
        field = loc[1] if len(loc) > 1 and isinstance(loc[1], str) else "body"

        if error.get("type") == "value_error":
            message = str(error.get("ctx", {}).get("error", "Neispravna vrednost."))
        else:
            message = DEFAULT_MESSAGES.get(error.get("type"), "Neispravan zahtev.")

        errors.setdefault(field, message)

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": "Podaci nisu ispravni.", "errors": errors},
    )


@app.get("/health")
def health(response: Response):
    try:
        client.admin.command("ping")
        database = "ok"
    except Exception:
        database = "unavailable"
    users_service = check_users_service()

    healthy = database == "ok" and users_service == "ok"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ok" if healthy else "unavailable",
        "database": database,
        "users_service": users_service,
    }


@app.get("/whoami")
def whoami(user: dict = Depends(get_current_user)):
    return {"user_id": user["id"], "role": user["role"]}