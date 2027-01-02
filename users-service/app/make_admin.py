import sys
from datetime import datetime, timezone

from app.auth import ADMIN_ROLE
from app.db import audit_log_collection, users_collection
from app.schemas import validate_email_value
from app.security_log import log_security_event

USAGE_MESSAGE = "Upotreba: python -m app.make_admin <imejl>"


def make_admin(email: str) -> tuple[bool, str]:
    try:
        email = validate_email_value(email)
    except ValueError as e:
        return False, str(e)

    user = users_collection.find_one({"email": email}, {"role": 1, "is_verified": 1})
    if not user:
        return False, "Korisnik sa ovim imejlom nije pronađen."
    if not user.get("is_verified"):
        return False, "Nalog nije potvrđen. Korisnik prvo mora da potvrdi imejl."
    if user.get("role") == ADMIN_ROLE:
        return True, "Korisnik je već administrator."

    users_collection.update_one({"_id": user["_id"]}, {"$set": {"role": ADMIN_ROLE}})
    audit_log_collection.insert_one(
        {"user_id": str(user["_id"]), "event": "ADMIN_ROLE_GRANTED", "created_at": datetime.now(timezone.utc)}
    )
    log_security_event("ADMIN_ROLE_GRANTED", user["_id"])
    return True, f"Korisnik {email} je sada administrator."


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(USAGE_MESSAGE)
        return 2

    success, message = make_admin(argv[1])
    print(message)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))