import logging
import smtplib
from datetime import datetime, timedelta, timezone
from typing import Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Response, status
from fastapi.responses import JSONResponse
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.auth import NOT_AUTHENTICATED_MESSAGE, get_current_token, require_admin, require_internal_service
from app.config import (
    DEFAULT_STORAGE_QUOTA_BYTES,
    JWT_EXPIRE_MINUTES,
    MAGIC_LINK_EXPIRE_MINUTES,
    MAX_STORAGE_QUOTA_BYTES,
    OTP_EXPIRE_MINUTES,
    OTP_MAX_ATTEMPTS,
    PASSWORD_EXPIRY_WARNING_MINUTES,
    PASSWORD_MAX_AGE_MINUTES,
    PASSWORD_MIN_AGE_MINUTES,
    PASSWORD_RESET_EXPIRE_MINUTES,
    VERIFICATION_TOKEN_EXPIRE_MINUTES,
)
from app.db import (
    audit_log_collection,
    quota_requests_collection,
    revoked_tokens_collection,
    users_collection,
)
from app.email_service import (
    send_magic_link_email,
    send_otp_email,
    send_password_expired_email,
    send_password_reset_email,
    send_quota_request_decision_email,
    send_verification_email,
)
from app.schemas import (
    AdminQuotaRequestResponse,
    AdminUserResponse,
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    MagicLinkRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    QuotaIncreaseRequestCreate,
    QuotaIncreaseRequestListResponse,
    QuotaIncreaseRequestResponse,
    QuotaResponse,
    RegisterRequest,
    StorageChangeRequest,
    StorageUsageRequest,
    TokenResponse,
    UserResponse,
    VerifyOtpRequest,
    VerifyRequest,
)
from app.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    generate_otp,
    generate_token,
    hash_otp,
    hash_password,
    hash_token,
    is_password_expired,
    verify_otp,
    verify_password,
)
from app.security_log import log_security_event

logger = logging.getLogger(__name__)

router = APIRouter()

EMAIL_TAKEN_MESSAGE = "Imejl je već registrovan."
INVALID_TOKEN_MESSAGE = "Link za potvrdu nije ispravan ili je već iskorišćen."
EXPIRED_TOKEN_MESSAGE = "Link za potvrdu je istekao."
INVALID_USER_ID_MESSAGE = "Neispravan identifikator korisnika."
USER_NOT_FOUND_MESSAGE = "Korisnik nije pronađen."
INVALID_CREDENTIALS_MESSAGE = "Pogrešan imejl ili lozinka."
ACCOUNT_NOT_VERIFIED_MESSAGE = "Nalog nije potvrđen. Proverite svoj imejl."
OTP_SEND_FAILED_MESSAGE = "Slanje koda nije uspelo. Pokušajte ponovo."
INVALID_OTP_MESSAGE = "Kod nije ispravan ili je istekao. Prijavite se ponovo."
WRONG_OTP_MESSAGE = "Kod nije ispravan. Preostalo pokušaja: {remaining}."
TOO_MANY_ATTEMPTS_MESSAGE = "Previše pogrešnih pokušaja. Prijavite se ponovo."
LOGOUT_SUCCESS_MESSAGE = "Uspešno ste se odjavili."
WRONG_CURRENT_PASSWORD_MESSAGE = "Trenutna lozinka nije ispravna."
PASSWORD_TOO_NEW_MESSAGE = "Lozinka mora biti stara najmanje jedan dan da bi se mogla promeniti."
PASSWORD_CHANGED_MESSAGE = "Lozinka je uspešno promenjena. Prijavite se ponovo."
PASSWORD_RESET_REQUESTED_MESSAGE = "Ako nalog sa ovim imejlom postoji, poslali smo link za resetovanje lozinke."
INVALID_RESET_TOKEN_MESSAGE = "Link za resetovanje lozinke nije ispravan ili je već iskorišćen."
EXPIRED_RESET_TOKEN_MESSAGE = "Link za resetovanje lozinke je istekao. Zatražite novi."
SAME_PASSWORD_MESSAGE = "Nova lozinka mora biti različita od trenutne."
PASSWORD_RESET_SUCCESS_MESSAGE = "Lozinka je uspešno resetovana. Prijavite se sa novom lozinkom."
PASSWORD_EXPIRED_MESSAGE = (
    "Vaša lozinka je istekla i prijava je privremeno onemogućena. "
    "Postavite novu lozinku putem opcije „Zaboravili ste lozinku?“."
)
PASSWORD_EXPIRED_CODE = "PASSWORD_EXPIRED"
MAGIC_LINK_REQUESTED_MESSAGE = "Ako potvrđen nalog sa ovim imejlom postoji, poslali smo link za prijavu."
INVALID_MAGIC_LINK_MESSAGE = "Link za prijavu nije ispravan, istekao je ili je već iskorišćen. Zatražite novi."

INSUFFICIENT_STORAGE_MESSAGE = "Nemate dovoljno slobodnog prostora za ovu datoteku."
QUOTA_NOT_LARGER_MESSAGE = "Željena kvota mora biti veća od trenutne."
QUOTA_ABOVE_MAX_MESSAGE = "Najveća kvota koja se može zatražiti je {max_gb} GB."
QUOTA_REQUEST_PENDING_MESSAGE = "Već imate zahtev za povećanje kvote koji čeka na odobrenje."
QUOTA_REQUEST_STATUS_PENDING = "PENDING"
QUOTA_REQUEST_STATUS_APPROVED = "APPROVED"
QUOTA_REQUEST_STATUS_REJECTED = "REJECTED"
INVALID_QUOTA_REQUEST_ID_MESSAGE = "Neispravan identifikator zahteva."
QUOTA_REQUEST_NOT_FOUND_MESSAGE = "Zahtev nije pronađen."
QUOTA_REQUEST_ALREADY_RESOLVED_MESSAGE = "Zahtev je već rešen."
QUOTA_REQUEST_LIST_LIMIT = 20
ADMIN_PAGE_SIZE = 20
ADMIN_MAX_PAGE_SIZE = 100
ADMIN_MAX_OFFSET = 100000

PASSWORD_RESET_COOLDOWN = timedelta(minutes=1)
MAGIC_LINK_COOLDOWN = timedelta(minutes=1)

OTP_FIELDS = {"otp_hash": "", "otp_expires_at": "", "otp_attempts": ""}
PASSWORD_RESET_FIELDS = {"password_reset_token_hash": "", "password_reset_expires_at": ""}
MAGIC_LINK_FIELDS = {"magic_link_token_hash": "", "magic_link_expires_at": ""}
QUOTA_PROJECTION = {"storage_quota_bytes": 1, "storage_used_bytes": 1}


def _log_security_event(user_id, event: str, details: dict | None = None) -> None:
    audit_log_collection.insert_one(
        {"user_id": str(user_id), "event": event, **(details or {}), "created_at": datetime.now(timezone.utc)}
    )
    log_security_event(event, user_id, **(details or {}))


def _log_login_failure(reason: str, user: dict | None = None) -> None:
    log_security_event("LOGIN_FAILED", user["_id"] if user else None, reason=reason)


def _lock_expired_account(user) -> bool:
    result = users_collection.update_one(
        {"_id": user["_id"], "password_expired_locked_at": {"$exists": False}},
        {"$set": {"password_expired_locked_at": datetime.now(timezone.utc)}},
    )
    logger.warning("Odbijena prijava zbog istekle lozinke za korisnika %s", user["_id"])
    if result.modified_count:
        _log_security_event(user["_id"], "ACCOUNT_LOCKED_PASSWORD_EXPIRED")
        return True
    return False


def _send_password_expired_email_safely(user_id, email: str, first_name: str) -> None:
    try:
        send_password_expired_email(email, first_name)
    except (smtplib.SMTPException, OSError):
        logger.warning("Slanje obaveštenja o isteku lozinke nije uspelo za korisnika %s", user_id)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest):
    if users_collection.find_one({"email": data.email}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=EMAIL_TAKEN_MESSAGE)

    now = datetime.now(timezone.utc)
    verification_token = generate_token()

    user = {
        "first_name": data.first_name,
        "last_name": data.last_name,
        "email": data.email,
        "password_hash": hash_password(data.password),
        "role": "user",
        "is_verified": False,
        "created_at": now,
        "password_changed_at": now,
        "verification_token_hash": hash_token(verification_token),
        "verification_token_expires_at": now + timedelta(minutes=VERIFICATION_TOKEN_EXPIRE_MINUTES),
        "storage_quota_bytes": DEFAULT_STORAGE_QUOTA_BYTES,
        "storage_used_bytes": 0,
    }

    try:
        result = users_collection.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=EMAIL_TAKEN_MESSAGE)

    try:
        send_verification_email(data.email, data.first_name, verification_token)
    except (smtplib.SMTPException, OSError):
        logger.warning("Slanje imejla za potvrdu nije uspelo za korisnika %s", result.inserted_id)

    return UserResponse(
        id=str(result.inserted_id),
        first_name=data.first_name,
        last_name=data.last_name,
        email=data.email,
    )


@router.post("/verify", response_model=MessageResponse)
def verify_account(data: VerifyRequest):
    user = users_collection.find_one({"verification_token_hash": hash_token(data.token)})
    if not user:
        log_security_event("INVALID_TOKEN", reason="UNKNOWN_VERIFICATION_LINK")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_TOKEN_MESSAGE)

    if user["verification_token_expires_at"] < datetime.now(timezone.utc):
        log_security_event("INVALID_TOKEN", user["_id"], reason="EXPIRED_VERIFICATION_LINK")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=EXPIRED_TOKEN_MESSAGE)

    users_collection.update_one(
        {"_id": user["_id"]},
        {
            "$set": {"is_verified": True},
            "$unset": {"verification_token_hash": "", "verification_token_expires_at": ""},
        },
    )

    return MessageResponse(message="Nalog je uspešno potvrđen.")


@router.post("/login", response_model=MessageResponse)
def login(data: LoginRequest, background_tasks: BackgroundTasks):
    user = users_collection.find_one({"email": data.email})
    password_hash = user["password_hash"] if user else DUMMY_PASSWORD_HASH
    password_valid = verify_password(data.password, password_hash)

    if not user or not password_valid:
        _log_login_failure("WRONG_PASSWORD" if user else "UNKNOWN_USER", user)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS_MESSAGE)

    if not user.get("is_verified"):
        _log_login_failure("ACCOUNT_NOT_VERIFIED", user)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ACCOUNT_NOT_VERIFIED_MESSAGE)

    if is_password_expired(user.get("password_changed_at")):
        _log_login_failure("PASSWORD_EXPIRED", user)
        if _lock_expired_account(user):
            background_tasks.add_task(
                _send_password_expired_email_safely, user["_id"], user["email"], user["first_name"]
            )
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"detail": PASSWORD_EXPIRED_MESSAGE, "code": PASSWORD_EXPIRED_CODE},
        )

    otp = generate_otp()
    users_collection.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "otp_hash": hash_otp(otp),
                "otp_expires_at": datetime.now(timezone.utc) + timedelta(minutes=OTP_EXPIRE_MINUTES),
                "otp_attempts": 0,
            }
        },
    )

    try:
        send_otp_email(user["email"], user["first_name"], otp)
    except (smtplib.SMTPException, OSError):
        logger.warning("Slanje OTP koda nije uspelo za korisnika %s", user["_id"])
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=OTP_SEND_FAILED_MESSAGE)

    log_security_event("LOGIN_OTP_SENT", user["_id"])
    return MessageResponse(message="Kod za prijavu je poslat na imejl.")


def _clear_otp(user_id) -> None:
    users_collection.update_one({"_id": user_id}, {"$unset": OTP_FIELDS})


@router.post("/login/verify", response_model=TokenResponse)
def verify_login_otp(data: VerifyOtpRequest):
    user = users_collection.find_one_and_update(
        {"email": data.email, "otp_hash": {"$exists": True}},
        {"$inc": {"otp_attempts": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if not user:
        _log_login_failure("OTP_NOT_REQUESTED")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_OTP_MESSAGE)

    if user["otp_attempts"] > OTP_MAX_ATTEMPTS:
        _log_login_failure("TOO_MANY_OTP_ATTEMPTS", user)
        _clear_otp(user["_id"])
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY_ATTEMPTS_MESSAGE)

    if user["otp_expires_at"] < datetime.now(timezone.utc):
        _log_login_failure("OTP_EXPIRED", user)
        _clear_otp(user["_id"])
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_OTP_MESSAGE)

    if not verify_otp(data.otp, user["otp_hash"]):
        _log_login_failure("WRONG_OTP", user)
        remaining = OTP_MAX_ATTEMPTS - user["otp_attempts"]
        if remaining <= 0:
            _clear_otp(user["_id"])
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY_ATTEMPTS_MESSAGE)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=WRONG_OTP_MESSAGE.format(remaining=remaining),
        )

    result = users_collection.update_one(
        {"_id": user["_id"], "otp_hash": user["otp_hash"]},
        {"$unset": OTP_FIELDS},
    )
    if result.modified_count == 0:
        _log_login_failure("OTP_ALREADY_USED", user)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_OTP_MESSAGE)

    log_security_event("LOGIN_OTP", user["_id"])
    access_token = create_access_token(str(user["_id"]), user.get("role", "user"))
    return TokenResponse(access_token=access_token, expires_in=JWT_EXPIRE_MINUTES * 60)


def _send_magic_link_email_safely(user_id, email: str, first_name: str, token: str) -> None:
    try:
        send_magic_link_email(email, first_name, token)
    except (smtplib.SMTPException, OSError):
        logger.warning("Slanje magičnog linka nije uspelo za korisnika %s", user_id)


@router.post("/login/magic-link/request", response_model=MessageResponse)
def request_magic_link(data: MagicLinkRequest, background_tasks: BackgroundTasks):
    now = datetime.now(timezone.utc)
    token = generate_token()

    user = users_collection.find_one_and_update(
        {
            "email": data.email,
            "is_verified": True,
            "$or": [
                {"magic_link_requested_at": {"$exists": False}},
                {"magic_link_requested_at": {"$lt": now - MAGIC_LINK_COOLDOWN}},
            ],
        },
        {
            "$set": {
                "magic_link_token_hash": hash_token(token),
                "magic_link_expires_at": now + timedelta(minutes=MAGIC_LINK_EXPIRE_MINUTES),
                "magic_link_requested_at": now,
            }
        },
        projection={"email": 1, "first_name": 1},
    )

    if user:
        _log_security_event(user["_id"], "MAGIC_LINK_REQUESTED")
        background_tasks.add_task(
            _send_magic_link_email_safely, user["_id"], user["email"], user["first_name"], token
        )

    return MessageResponse(message=MAGIC_LINK_REQUESTED_MESSAGE)


@router.post("/login/magic-link/verify", response_model=TokenResponse)
def verify_magic_link(data: VerifyRequest, background_tasks: BackgroundTasks):
    user = users_collection.find_one_and_update(
        {"magic_link_token_hash": hash_token(data.token)},
        {"$unset": MAGIC_LINK_FIELDS},
    )
    if not user or user["magic_link_expires_at"] < datetime.now(timezone.utc):
        _log_login_failure("EXPIRED_MAGIC_LINK" if user else "INVALID_MAGIC_LINK", user)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_MAGIC_LINK_MESSAGE)

    if is_password_expired(user.get("password_changed_at")):
        _log_login_failure("PASSWORD_EXPIRED", user)
        if _lock_expired_account(user):
            background_tasks.add_task(
                _send_password_expired_email_safely, user["_id"], user["email"], user["first_name"]
            )
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"detail": PASSWORD_EXPIRED_MESSAGE, "code": PASSWORD_EXPIRED_CODE},
        )

    _log_security_event(user["_id"], "LOGIN_MAGIC_LINK")
    access_token = create_access_token(str(user["_id"]), user.get("role", "user"))
    return TokenResponse(access_token=access_token, expires_in=JWT_EXPIRE_MINUTES * 60)


@router.post("/logout", response_model=MessageResponse)
def logout(token: dict = Depends(get_current_token)):
    try:
        revoked_tokens_collection.insert_one(
            {
                "jti": token["jti"],
                "user_id": token["sub"],
                "expires_at": datetime.fromtimestamp(token["exp"], tz=timezone.utc),
                "revoked_at": datetime.now(timezone.utc),
            }
        )
    except DuplicateKeyError:
        pass

    return MessageResponse(message=LOGOUT_SUCCESS_MESSAGE)


@router.post("/users/me/password", response_model=MessageResponse)
def change_password(data: ChangePasswordRequest, token: dict = Depends(get_current_token)):
    user = users_collection.find_one({"_id": ObjectId(token["sub"])})
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=NOT_AUTHENTICATED_MESSAGE)

    if not verify_password(data.current_password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=WRONG_CURRENT_PASSWORD_MESSAGE)

    now = datetime.now(timezone.utc)
    password_changed_at = user.get("password_changed_at")
    if password_changed_at and now - password_changed_at < timedelta(minutes=PASSWORD_MIN_AGE_MINUTES):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=PASSWORD_TOO_NEW_MESSAGE)

    users_collection.update_one(
        {"_id": user["_id"]},
        {
            "$set": {"password_hash": hash_password(data.new_password), "password_changed_at": now},
            "$unset": {"password_expired_locked_at": ""},
        },
    )

    return MessageResponse(message=PASSWORD_CHANGED_MESSAGE)


def _send_password_reset_email_safely(user_id, email: str, first_name: str, token: str) -> None:
    try:
        send_password_reset_email(email, first_name, token)
    except (smtplib.SMTPException, OSError):
        logger.warning("Slanje linka za resetovanje lozinke nije uspelo za korisnika %s", user_id)


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(data: PasswordResetRequest, background_tasks: BackgroundTasks):
    now = datetime.now(timezone.utc)
    token = generate_token()

    user = users_collection.find_one_and_update(
        {
            "email": data.email,
            "is_verified": True,
            "$or": [
                {"password_reset_requested_at": {"$exists": False}},
                {"password_reset_requested_at": {"$lt": now - PASSWORD_RESET_COOLDOWN}},
            ],
        },
        {
            "$set": {
                "password_reset_token_hash": hash_token(token),
                "password_reset_expires_at": now + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES),
                "password_reset_requested_at": now,
            }
        },
        projection={"email": 1, "first_name": 1},
    )

    if user:
        background_tasks.add_task(
            _send_password_reset_email_safely, user["_id"], user["email"], user["first_name"], token
        )

    return MessageResponse(message=PASSWORD_RESET_REQUESTED_MESSAGE)


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(data: PasswordResetConfirmRequest):
    token_hash = hash_token(data.token)
    user = users_collection.find_one({"password_reset_token_hash": token_hash})
    if not user:
        log_security_event("INVALID_TOKEN", reason="UNKNOWN_RESET_LINK")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_RESET_TOKEN_MESSAGE)

    now = datetime.now(timezone.utc)
    if user["password_reset_expires_at"] < now:
        log_security_event("INVALID_TOKEN", user["_id"], reason="EXPIRED_RESET_LINK")
        users_collection.update_one({"_id": user["_id"]}, {"$unset": PASSWORD_RESET_FIELDS})
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=EXPIRED_RESET_TOKEN_MESSAGE)

    password_changed_at = user.get("password_changed_at")
    if password_changed_at and now - password_changed_at < timedelta(minutes=PASSWORD_MIN_AGE_MINUTES):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=PASSWORD_TOO_NEW_MESSAGE)

    if verify_password(data.new_password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=SAME_PASSWORD_MESSAGE)

    result = users_collection.update_one(
        {"_id": user["_id"], "password_reset_token_hash": token_hash},
        {
            "$set": {"password_hash": hash_password(data.new_password), "password_changed_at": now},
            "$unset": {**PASSWORD_RESET_FIELDS, "password_expired_locked_at": ""},
        },
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_RESET_TOKEN_MESSAGE)

    if user.get("password_expired_locked_at"):
        _log_security_event(user["_id"], "ACCOUNT_UNLOCKED_PASSWORD_RESET")

    return MessageResponse(message=PASSWORD_RESET_SUCCESS_MESSAGE)


@router.get("/users/me", response_model=CurrentUserResponse)
def get_current_user(token: dict = Depends(get_current_token)):
    user = users_collection.find_one(
        {"_id": ObjectId(token["sub"])},
        {"first_name": 1, "last_name": 1, "email": 1, "role": 1, "password_changed_at": 1},
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=NOT_AUTHENTICATED_MESSAGE)

    password_changed_at = user.get("password_changed_at")
    password_expires_at = None
    password_expiry_warning = False
    if password_changed_at:
        password_expires_at = password_changed_at + timedelta(minutes=PASSWORD_MAX_AGE_MINUTES)
        time_left = password_expires_at - datetime.now(timezone.utc)
        password_expiry_warning = time_left <= timedelta(minutes=PASSWORD_EXPIRY_WARNING_MINUTES)

    return CurrentUserResponse(
        id=str(user["_id"]),
        first_name=user["first_name"],
        last_name=user["last_name"],
        email=user["email"],
        role=user.get("role", "user"),
        password_expires_at=password_expires_at,
        password_expiry_warning=password_expiry_warning,
    )


def _quota_response(user: dict) -> QuotaResponse:
    quota = user.get("storage_quota_bytes", 0)
    used = user.get("storage_used_bytes", 0)
    return QuotaResponse(quota_bytes=quota, used_bytes=used, available_bytes=max(quota - used, 0))


def _parse_user_id(user_id: str) -> ObjectId:
    try:
        return ObjectId(user_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_USER_ID_MESSAGE)


@router.get("/users/me/quota", response_model=QuotaResponse)
def get_my_quota(token: dict = Depends(get_current_token)):
    user = users_collection.find_one({"_id": ObjectId(token["sub"])}, QUOTA_PROJECTION)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=NOT_AUTHENTICATED_MESSAGE)
    return _quota_response(user)


def _format_gb(size_bytes: int) -> str:
    return f"{size_bytes / 1024**3:g}"


def _quota_request_response(request: dict) -> QuotaIncreaseRequestResponse:
    return QuotaIncreaseRequestResponse(
        id=str(request["_id"]),
        current_quota_bytes=request["current_quota_bytes"],
        requested_quota_bytes=request["requested_quota_bytes"],
        status=request["status"],
        created_at=request["created_at"],
        resolved_at=request.get("resolved_at"),
    )


@router.post(
    "/users/me/quota-requests",
    response_model=QuotaIncreaseRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_quota_request(data: QuotaIncreaseRequestCreate, token: dict = Depends(get_current_token)):
    user = users_collection.find_one({"_id": ObjectId(token["sub"])}, QUOTA_PROJECTION)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=NOT_AUTHENTICATED_MESSAGE)

    current_quota = user.get("storage_quota_bytes", 0)
    if data.requested_quota_bytes <= current_quota:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=QUOTA_NOT_LARGER_MESSAGE)
    if data.requested_quota_bytes > MAX_STORAGE_QUOTA_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=QUOTA_ABOVE_MAX_MESSAGE.format(max_gb=_format_gb(MAX_STORAGE_QUOTA_BYTES)),
        )

    user_id = str(user["_id"])
    if quota_requests_collection.find_one({"user_id": user_id, "status": QUOTA_REQUEST_STATUS_PENDING}, {"_id": 1}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=QUOTA_REQUEST_PENDING_MESSAGE)

    request = {
        "user_id": user_id,
        "current_quota_bytes": current_quota,
        "requested_quota_bytes": data.requested_quota_bytes,
        "status": QUOTA_REQUEST_STATUS_PENDING,
        "created_at": datetime.now(timezone.utc),
        "resolved_at": None,
    }
    try:
        request["_id"] = quota_requests_collection.insert_one(request).inserted_id
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=QUOTA_REQUEST_PENDING_MESSAGE)

    _log_security_event(user["_id"], "QUOTA_INCREASE_REQUESTED")
    return _quota_request_response(request)


@router.get("/users/me/quota-requests", response_model=QuotaIncreaseRequestListResponse)
def list_my_quota_requests(token: dict = Depends(get_current_token)):
    requests = (
        quota_requests_collection.find({"user_id": token["sub"]})
        .sort("created_at", -1)
        .limit(QUOTA_REQUEST_LIST_LIMIT)
    )
    return QuotaIncreaseRequestListResponse(
        max_quota_bytes=MAX_STORAGE_QUOTA_BYTES,
        requests=[_quota_request_response(request) for request in requests],
    )


def _admin_quota_request_responses(requests: list[dict]) -> list[AdminQuotaRequestResponse]:
    user_ids = []
    for request in requests:
        for user_id in (request.get("user_id"), request.get("resolved_by")):
            try:
                user_ids.append(ObjectId(user_id))
            except (InvalidId, TypeError):
                pass
    users = {
        str(user["_id"]): user
        for user in users_collection.find(
            {"_id": {"$in": user_ids}}, {"email": 1, "first_name": 1, "last_name": 1}
        )
    }

    result = []
    for request in requests:
        user = users.get(request["user_id"], {})
        resolved_by = users.get(request.get("resolved_by"), {})
        result.append(
            AdminQuotaRequestResponse(
                **_quota_request_response(request).model_dump(),
                user_id=request["user_id"],
                user_email=user.get("email"),
                user_first_name=user.get("first_name"),
                user_last_name=user.get("last_name"),
                resolved_by_email=resolved_by.get("email"),
            )
        )
    return result


ADMIN_USER_PROJECTION = {
    "first_name": 1,
    "last_name": 1,
    "email": 1,
    "role": 1,
    "is_verified": 1,
    "created_at": 1,
    "storage_quota_bytes": 1,
    "storage_used_bytes": 1,
}


@router.get("/admin/users", response_model=list[AdminUserResponse])
def admin_list_users(
    response: Response,
    limit: int = Query(ADMIN_PAGE_SIZE, ge=1, le=ADMIN_MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0, le=ADMIN_MAX_OFFSET),
    token: dict = Depends(require_admin),
):
    users = (
        users_collection.find({}, ADMIN_USER_PROJECTION)
        .sort([("created_at", -1), ("_id", -1)])
        .skip(offset)
        .limit(limit)
    )
    result = []
    for user in users:
        quota = _quota_response(user)
        result.append(
            AdminUserResponse(
                id=str(user["_id"]),
                first_name=user.get("first_name", ""),
                last_name=user.get("last_name", ""),
                email=user.get("email", ""),
                role=user.get("role", "user"),
                is_verified=bool(user.get("is_verified")),
                created_at=user.get("created_at"),
                quota_bytes=quota.quota_bytes,
                used_bytes=quota.used_bytes,
                available_bytes=quota.available_bytes,
            )
        )

    response.headers["X-Total-Count"] = str(users_collection.count_documents({}))
    _log_security_event(token["sub"], "ADMIN_VIEWED_USERS")
    return result


@router.get("/admin/quota-requests", response_model=list[AdminQuotaRequestResponse])
def admin_list_quota_requests(
    response: Response,
    request_status: Literal["PENDING", "APPROVED", "REJECTED"] | None = Query(None, alias="status"),
    limit: int = Query(ADMIN_PAGE_SIZE, ge=1, le=ADMIN_MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0, le=ADMIN_MAX_OFFSET),
    token: dict = Depends(require_admin),
):
    query = {"status": request_status} if request_status else {}
    requests = list(
        quota_requests_collection.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .skip(offset)
        .limit(limit)
    )

    response.headers["X-Total-Count"] = str(quota_requests_collection.count_documents(query))
    _log_security_event(token["sub"], "ADMIN_VIEWED_QUOTA_REQUESTS")
    return _admin_quota_request_responses(requests)


def _send_quota_request_decision_email_safely(
    user_id, email: str, first_name: str, approved: bool, requested_quota_bytes: int
) -> None:
    try:
        send_quota_request_decision_email(email, first_name, approved, requested_quota_bytes)
    except (smtplib.SMTPException, OSError):
        logger.warning("Slanje obaveštenja o zahtevu za kvotu nije uspelo za korisnika %s", user_id)


def _resolve_quota_request(
    request_id: str, approve: bool, admin_id: str, background_tasks: BackgroundTasks
) -> AdminQuotaRequestResponse:
    try:
        object_id = ObjectId(request_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_QUOTA_REQUEST_ID_MESSAGE)

    request = quota_requests_collection.find_one({"_id": object_id})
    if not request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=QUOTA_REQUEST_NOT_FOUND_MESSAGE)
    if request["status"] != QUOTA_REQUEST_STATUS_PENDING:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=QUOTA_REQUEST_ALREADY_RESOLVED_MESSAGE)

    try:
        user_object_id = ObjectId(request["user_id"])
    except (InvalidId, TypeError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=USER_NOT_FOUND_MESSAGE)
    user = users_collection.find_one({"_id": user_object_id}, {"email": 1, "first_name": 1})
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=USER_NOT_FOUND_MESSAGE)

    if approve and request["requested_quota_bytes"] > MAX_STORAGE_QUOTA_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=QUOTA_ABOVE_MAX_MESSAGE.format(max_gb=_format_gb(MAX_STORAGE_QUOTA_BYTES)),
        )

    new_status = QUOTA_REQUEST_STATUS_APPROVED if approve else QUOTA_REQUEST_STATUS_REJECTED
    resolved = quota_requests_collection.find_one_and_update(
        {"_id": object_id, "status": QUOTA_REQUEST_STATUS_PENDING},
        {"$set": {"status": new_status, "resolved_at": datetime.now(timezone.utc), "resolved_by": admin_id}},
        return_document=ReturnDocument.AFTER,
    )
    if not resolved:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=QUOTA_REQUEST_ALREADY_RESOLVED_MESSAGE)

    if approve:
        users_collection.update_one(
            {"_id": user["_id"]}, {"$set": {"storage_quota_bytes": resolved["requested_quota_bytes"]}}
        )

    _log_security_event(
        user["_id"],
        "QUOTA_REQUEST_APPROVED" if approve else "QUOTA_REQUEST_REJECTED",
        {"admin_id": admin_id, "request_id": str(object_id)},
    )
    background_tasks.add_task(
        _send_quota_request_decision_email_safely,
        user["_id"],
        user["email"],
        user["first_name"],
        approve,
        resolved["requested_quota_bytes"],
    )
    return _admin_quota_request_responses([resolved])[0]


@router.post("/admin/quota-requests/{request_id}/approve", response_model=AdminQuotaRequestResponse)
def approve_quota_request(
    background_tasks: BackgroundTasks,
    request_id: str = Path(max_length=24),
    token: dict = Depends(require_admin),
):
    return _resolve_quota_request(request_id, True, token["sub"], background_tasks)


@router.post("/admin/quota-requests/{request_id}/reject", response_model=AdminQuotaRequestResponse)
def reject_quota_request(
    background_tasks: BackgroundTasks,
    request_id: str = Path(max_length=24),
    token: dict = Depends(require_admin),
):
    return _resolve_quota_request(request_id, False, token["sub"], background_tasks)


@router.post(
    "/internal/users/{user_id}/storage/reserve",
    response_model=QuotaResponse,
    dependencies=[Depends(require_internal_service)],
)
def reserve_storage(data: StorageChangeRequest, user_id: str = Path(max_length=24)):
    object_id = _parse_user_id(user_id)
    user = users_collection.find_one_and_update(
        {
            "_id": object_id,
            "$expr": {
                "$lte": [
                    {"$add": [{"$ifNull": ["$storage_used_bytes", 0]}, data.size_bytes]},
                    {"$ifNull": ["$storage_quota_bytes", 0]},
                ]
            },
        },
        {"$inc": {"storage_used_bytes": data.size_bytes}},
        projection=QUOTA_PROJECTION,
        return_document=ReturnDocument.AFTER,
    )
    if user:
        return _quota_response(user)

    current = users_collection.find_one({"_id": object_id}, QUOTA_PROJECTION)
    if not current:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=USER_NOT_FOUND_MESSAGE)

    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": INSUFFICIENT_STORAGE_MESSAGE, **_quota_response(current).model_dump()},
    )


@router.post(
    "/internal/users/{user_id}/storage/release",
    response_model=QuotaResponse,
    dependencies=[Depends(require_internal_service)],
)
def release_storage(data: StorageChangeRequest, user_id: str = Path(max_length=24)):
    object_id = _parse_user_id(user_id)
    user = users_collection.find_one_and_update(
        {"_id": object_id},
        [
            {
                "$set": {
                    "storage_used_bytes": {
                        "$max": [0, {"$subtract": [{"$ifNull": ["$storage_used_bytes", 0]}, data.size_bytes]}]
                    }
                }
            }
        ],
        projection=QUOTA_PROJECTION,
        return_document=ReturnDocument.BEFORE,
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=USER_NOT_FOUND_MESSAGE)

    used_bytes = user.get("storage_used_bytes", 0)
    if data.size_bytes > used_bytes:
        log_security_event("UNEXPECTED_STATE_CHANGE", user_id, reason="STORAGE_USAGE_BELOW_ZERO")
    user["storage_used_bytes"] = max(used_bytes - data.size_bytes, 0)
    return _quota_response(user)


@router.put(
    "/internal/users/{user_id}/storage/usage",
    response_model=QuotaResponse,
    dependencies=[Depends(require_internal_service)],
)
def set_storage_usage(data: StorageUsageRequest, user_id: str = Path(max_length=24)):
    object_id = _parse_user_id(user_id)
    user = users_collection.find_one_and_update(
        {"_id": object_id},
        {"$set": {"storage_used_bytes": data.used_bytes}},
        projection=QUOTA_PROJECTION,
        return_document=ReturnDocument.AFTER,
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=USER_NOT_FOUND_MESSAGE)
    return _quota_response(user)