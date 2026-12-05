import re
import sys
from datetime import datetime, timedelta, timezone

from cassandra.util import uuid_from_time

from app.db import DATABASE_ERRORS, DatabaseUnavailableError, prepare

SAMPLE_NOTIFICATIONS = [
    ("SHARED_WITH_YOU", "Marko Marković je podelio sa vama folder „Projekat“.", False),
    ("FILE_ADDED_TO_SHARED_FOLDER", "U folder „Projekat“ dodata je datoteka „plan.pdf“.", False),
    ("NEW_FILE_VERSION", "Otpremljena je nova verzija datoteke „plan.pdf“.", False),
    ("SHARED_WITH_YOU", "Jelena Jovanović je podelila sa vama datoteku „ispit.docx“.", True),
    ("NEW_FILE_VERSION", "Otpremljena je nova verzija datoteke „ispit.docx“.", True),
]

INSERT_NOTIFICATION = (
    "INSERT INTO notifications_by_user (user_id, notification_id, type, message, is_read) VALUES (?, ?, ?, ?, ?)"
)


def main() -> None:
    if len(sys.argv) != 2 or not re.fullmatch(r"[0-9a-f]{24}", sys.argv[1].strip()):
        print("Upotreba: python -m app.seed <user_id>  (24 heksadecimalna znaka, iz GET /users/me)")
        sys.exit(1)

    user_id = sys.argv[1].strip()
    try:
        session, statement = prepare(INSERT_NOTIFICATION)
    except (DatabaseUnavailableError, *DATABASE_ERRORS):
        print("Cassandra nije dostupna. Proverite da li je kontejner pokrenut.")
        sys.exit(1)

    now = datetime.now(timezone.utc)
    for index, (notification_type, message, is_read) in enumerate(SAMPLE_NOTIFICATIONS):
        notification_id = uuid_from_time(now - timedelta(hours=index * 5))
        session.execute(statement, (user_id, notification_id, notification_type, message, is_read))

    print(f"Dodato {len(SAMPLE_NOTIFICATIONS)} notifikacija za korisnika {user_id}.")


if __name__ == "__main__":
    main()