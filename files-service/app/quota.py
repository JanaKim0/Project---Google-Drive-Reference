import logging

import httpx

from app.auth import users_client
from app.config import INTERNAL_API_KEY

logger = logging.getLogger(__name__)

INTERNAL_HEADERS = {"X-Internal-Api-Key": INTERNAL_API_KEY}


class InsufficientStorageError(Exception):
    pass


class UsersServiceUnavailableError(Exception):
    pass


def reserve_storage(user_id: str, size: int) -> None:
    try:
        response = users_client.post(
            f"/internal/users/{user_id}/storage/reserve",
            headers=INTERNAL_HEADERS,
            json={"size_bytes": size},
        )
    except httpx.HTTPError as e:
        logger.warning("Users servis nije dostupan pri rezervaciji prostora: %s", e)
        raise UsersServiceUnavailableError from e

    if response.status_code == httpx.codes.CONFLICT:
        raise InsufficientStorageError

    if response.status_code != httpx.codes.OK:
        logger.warning("Neočekivan odgovor Users servisa pri rezervaciji prostora: %s", response.status_code)
        raise UsersServiceUnavailableError


def release_storage(user_id: str, size: int) -> None:
    try:
        response = users_client.post(
            f"/internal/users/{user_id}/storage/release",
            headers=INTERNAL_HEADERS,
            json={"size_bytes": size},
        )
    except httpx.HTTPError as e:
        logger.warning("Oslobađanje %s bajtova za korisnika %s nije uspelo: %s", size, user_id, e)
        return

    if response.status_code != httpx.codes.OK:
        logger.warning(
            "Oslobađanje %s bajtova za korisnika %s nije uspelo: %s", size, user_id, response.status_code
        )