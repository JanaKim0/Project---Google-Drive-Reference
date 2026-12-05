import logging
from datetime import timezone

from cassandra.util import datetime_from_uuid1
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import get_current_user
from app.db import DATABASE_ERRORS, DatabaseUnavailableError, prepare
from app.schemas import NotificationResponse

logger = logging.getLogger(__name__)

router = APIRouter()

DEFAULT_LIMIT = 50
MAX_LIMIT = 100
DATABASE_UNAVAILABLE_MESSAGE = "Servis za notifikacije trenutno nije dostupan. Pokušajte kasnije."

SELECT_NOTIFICATIONS = (
    "SELECT notification_id, type, message, is_read FROM notifications_by_user WHERE user_id = ? LIMIT ?"
)


@router.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    user: dict = Depends(get_current_user),
):
    try:
        session, statement = prepare(SELECT_NOTIFICATIONS)
        rows = session.execute(statement, (user["id"], limit))
    except (DatabaseUnavailableError, *DATABASE_ERRORS):
        logger.warning("Čitanje notifikacija nije uspelo za korisnika %s", user["id"])
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=DATABASE_UNAVAILABLE_MESSAGE)

    return [
        NotificationResponse(
            id=str(row.notification_id),
            type=row.type,
            message=row.message,
            is_read=bool(row.is_read),
            created_at=datetime_from_uuid1(row.notification_id).replace(tzinfo=timezone.utc),
        )
        for row in rows
    ]