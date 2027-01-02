"""Sinhrona komunikacija sa Users servisom.

Files i Notifications servis koriste isti modul: jedan deljeni HTTP klijent
(ponovno korišćenje konekcija), isti timeout i ista obrada grešaka.
- Users odgovori 401          -> korisniku 401
- greška mreže, timeout, bilo koji drugi status
  ili neispravan odgovor       -> korisniku 503 (fail closed)
"""
import logging
import ssl

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import (
    TLS_CA_FILE,
    TLS_CERT_FILE,
    TLS_ENABLED,
    TLS_KEY_FILE,
    USERS_SERVICE_TIMEOUT_SECONDS,
    USERS_SERVICE_URL,
)
from app.security_log import client_ip, log_security_event

logger = logging.getLogger(__name__)

NOT_AUTHENTICATED_MESSAGE = "Niste prijavljeni ili je sesija istekla."
USERS_UNAVAILABLE_MESSAGE = "Servis za korisnike trenutno nije dostupan. Pokušajte kasnije."
TOO_MANY_REQUESTS_MESSAGE = "Previše zahteva. Pokušajte ponovo za minut."

bearer_scheme = HTTPBearer(auto_error=False)


class UsersServiceTransport(httpx.HTTPTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        ip = client_ip()
        if ip:
            request.headers["X-Real-IP"] = ip
        try:
            return super().handle_request(request)
        except httpx.TransportError as e:
            _log_tls_failure(e)
            raise


def _log_tls_failure(error: BaseException | None) -> None:
    while error is not None:
        if isinstance(error, ssl.SSLError):
            log_security_event(
                "TLS_CONNECTION_FAILED", direction="OUTGOING", target="users", reason=error.reason
            )
            return
        error = error.__cause__ or error.__context__


def _create_users_client() -> httpx.Client:
    """Pravi klijenta koji veruje samo našem CA i predstavlja se sertifikatom servisa."""
    if not TLS_ENABLED:
        return httpx.Client(
            base_url=USERS_SERVICE_URL,
            timeout=USERS_SERVICE_TIMEOUT_SECONDS,
            transport=UsersServiceTransport(),
        )

    context = ssl.create_default_context(cafile=TLS_CA_FILE)
    context.load_cert_chain(TLS_CERT_FILE, TLS_KEY_FILE)
    return httpx.Client(
        base_url=USERS_SERVICE_URL,
        timeout=USERS_SERVICE_TIMEOUT_SECONDS,
        transport=UsersServiceTransport(verify=context),
    )


users_client = _create_users_client()


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=NOT_AUTHENTICATED_MESSAGE,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _users_unavailable() -> HTTPException:
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=USERS_UNAVAILABLE_MESSAGE)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if credentials is None:
        log_security_event("ACCESS_DENIED", reason="NO_TOKEN")
        raise _unauthorized()

    try:
        response = users_client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {credentials.credentials}"},
        )
    except httpx.HTTPError:
        logger.warning("Users servis nije dostupan pri proveri tokena.")
        raise _users_unavailable()

    if response.status_code == status.HTTP_401_UNAUTHORIZED:
        raise _unauthorized()
    
    if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=TOO_MANY_REQUESTS_MESSAGE,
            headers={"Retry-After": response.headers.get("Retry-After", "60")},
        )

    if response.status_code != status.HTTP_200_OK:
        logger.warning("Neočekivan odgovor Users servisa: %s", response.status_code)
        raise _users_unavailable()

    try:
        user = response.json()
        return {"id": str(user["id"]), "role": str(user["role"])}
    except (ValueError, KeyError, TypeError):
        logger.warning("Users servis je vratio neispravan odgovor pri proveri tokena.")
        raise _users_unavailable()


def check_users_service() -> str:
    """Sinhrono proverava da li je Users servis spreman (koristi se u /health)."""
    try:
        response = users_client.get("/health")
    except httpx.HTTPError:
        return "unavailable"
    return "ok" if response.status_code == status.HTTP_200_OK else "unavailable"
