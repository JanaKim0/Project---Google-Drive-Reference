from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.auth import check_users_service
from app.db import DATABASE_ERRORS, DatabaseUnavailableError, ensure_schema, get_session, shutdown
from app.routes import router
from app.security_log import RequestContextMiddleware, log_validation_failure

DEFAULT_MESSAGES = {
    "missing": "Polje je obavezno.",
    "extra_forbidden": "Polje nije dozvoljeno.",
    "string_type": "Polje mora biti tekst.",
    "string_too_long": "Vrednost je predugačka.",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema()
    yield
    shutdown()


app = FastAPI(title="Notifications Service", lifespan=lifespan)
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
        get_session().execute("SELECT release_version FROM system.local")
        database = "ok"
    except (DatabaseUnavailableError, *DATABASE_ERRORS):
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