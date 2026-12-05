from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import FRONTEND_URL
from app.db import DATABASE_ERRORS, DatabaseUnavailableError, ensure_schema, get_session, shutdown
from app.routes import router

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

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL],
    allow_methods=["GET"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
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
def health():
    try:
        get_session().execute("SELECT release_version FROM system.local")
        return {"status": "ok", "database": "ok"}
    except (DatabaseUnavailableError, *DATABASE_ERRORS):
        return {"status": "ok", "database": "unavailable"}