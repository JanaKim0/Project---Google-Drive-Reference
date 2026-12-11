import logging

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.config import MONGO_URI, MONGO_DB_NAME

logger = logging.getLogger(__name__)

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000, tz_aware=True)
db = client[MONGO_DB_NAME]
users_collection = db["users"]
revoked_tokens_collection = db["revoked_tokens"]
audit_log_collection = db["audit_log"]
quota_requests_collection = db["quota_requests"]
rate_limits_collection = db["rate_limits"]


def ensure_indexes():

    try:
        users_collection.create_index("email", unique=True)
    except PyMongoError as e:
        logger.warning("Nije moguće kreirati indeks za imejl: %s", e)

    try:
        revoked_tokens_collection.create_index("jti", unique=True)
        revoked_tokens_collection.create_index("expires_at", expireAfterSeconds=0)
    except PyMongoError as e:
        logger.warning("Nije moguće kreirati indekse za poništene tokene: %s", e)

    try:
        audit_log_collection.create_index([("user_id", 1), ("created_at", -1)])
    except PyMongoError as e:
        logger.warning("Nije moguće kreirati indeks za audit log: %s", e)

    
    try:
        quota_requests_collection.create_index([("user_id", 1), ("created_at", -1)])
        quota_requests_collection.create_index(
            "user_id",
            unique=True,
            partialFilterExpression={"status": "PENDING"},
            name="one_pending_request_per_user",
        )
    except PyMongoError as e:
        logger.warning("Nije moguće kreirati indekse za zahteve za kvotu: %s", e)

    try:
        rate_limits_collection.create_index("expires_at", expireAfterSeconds=0)
    except PyMongoError as e:
        logger.warning("Nije moguće kreirati indeks za ograničenje broja zahteva: %s", e)
        