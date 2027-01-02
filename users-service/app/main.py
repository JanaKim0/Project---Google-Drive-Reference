from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.db import client, ensure_indexes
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
    ensure_indexes()
    yield


app = FastAPI(title="Users Service", lifespan=lifespan)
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
        return {"status": "ok", "database": "ok"}
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "database": "unavailable"}