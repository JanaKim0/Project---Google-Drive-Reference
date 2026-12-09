import logging
from datetime import datetime, timezone

import httpx
from pymongo.errors import PyMongoError

from app.auth import users_client
from app.config import INTERNAL_API_KEY
from app.db import items_collection, storage_sync_collection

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
        _mark_sync_pending(user_id)
        return

    if response.status_code != httpx.codes.OK:
        logger.warning(
            "Oslobađanje %s bajtova za korisnika %s nije uspelo: %s", size, user_id, response.status_code
        )
        _mark_sync_pending(user_id)


def _mark_sync_pending(user_id: str) -> None:
    """Beleži da zauzeće korisnika kod Users servisa više nije tačno."""
    try:
        storage_sync_collection.update_one(
            {"user_id": user_id},
            {"$set": {"requested_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
    except PyMongoError as e:
        logger.error("Nije moguće zabeležiti usklađivanje zauzeća za korisnika %s: %s", user_id, e)


def _actual_usage(user_id: str) -> int:
    result = list(
        items_collection.aggregate(
            [
                {"$match": {"owner_id": user_id, "type": "file"}},
                {"$group": {"_id": None, "total": {"$sum": "$size"}}},
            ]
        )
    )
    return result[0]["total"] if result else 0


def sync_storage_if_pending(user_id: str) -> None:
    """Ako je ranije oslobađanje prostora propalo, šalje Users servisu stvarno zauzeće.

    Postavljanje tačne vrednosti je idempotentno, pa se poziv bezbedno ponavlja
    sve dok ne uspe. Greška se samo beleži – otpremanje se nastavlja.
    """
    pending = storage_sync_collection.find_one({"user_id": user_id})
    if not pending:
        return

    used_bytes = _actual_usage(user_id)
    try:
        response = users_client.put(
            f"/internal/users/{user_id}/storage/usage",
            headers=INTERNAL_HEADERS,
            json={"used_bytes": used_bytes},
        )
    except httpx.HTTPError as e:
        logger.warning("Usklađivanje zauzeća za korisnika %s nije uspelo: %s", user_id, e)
        return

    if response.status_code != httpx.codes.OK:
        logger.warning("Usklađivanje zauzeća za korisnika %s nije uspelo: %s", user_id, response.status_code)
        return

    # Briše se samo ako u međuvremenu nije zabeležen novi neuspeh oslobađanja.
    storage_sync_collection.delete_one({"_id": pending["_id"], "requested_at": pending["requested_at"]})
    logger.info("Zauzeće skladišta korisnika %s usklađeno: %s bajtova", user_id, used_bytes)