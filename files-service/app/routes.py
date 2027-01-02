import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Annotated, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, Form, HTTPException, Path, Query, Response, UploadFile, status
from fastapi.responses import JSONResponse
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.collation import Collation
from pymongo.errors import DuplicateKeyError

from app.auth import USERS_UNAVAILABLE_MESSAGE, get_current_user
from app.config import ALLOWED_FILE_EXTENSIONS, MAX_UPLOAD_SIZE_BYTES
from app.db import items_collection
from app.file_types import FileTypeError, check_file_type, file_extension
from app.integrity import SHA256_PATTERN, sha256_of_file
from app.quota import (
    InsufficientStorageError,
    UsersServiceUnavailableError,
    release_storage,
    reserve_storage,
    sync_storage_if_pending,
)
from app.schemas import (
    AllowedFileTypesResponse,
    CreateFolderRequest,
    FileResponse,
    FolderResponse,
    IntegrityResponse,
    ItemResponse,
    PathItem,
    RenameRequest,
    validate_file_name,
)
from app.security_log import log_security_event
from app.storage import (
    ObjectNotFoundError,
    StorageUnavailableError,
    delete_object,
    object_sha256,
    upload_object,
)

logger = logging.getLogger(__name__)
router = APIRouter()

ROOT_FOLDER = "root"
MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50
MAX_OFFSET = 100_000
NAME_COLLATION = Collation(locale="sr_Latn", strength=2)

FOLDER_NOT_FOUND_MESSAGE = "Folder nije pronađen."
FOLDER_EXISTS_MESSAGE = "Folder sa ovim nazivom već postoji na ovoj lokaciji."
FILE_EXISTS_MESSAGE = "Datoteka sa ovim nazivom već postoji u ovom folderu."
FILE_TOO_LARGE_MESSAGE = "Datoteka je prevelika. Maksimalna veličina je {limit} MB."
STORAGE_UNAVAILABLE_MESSAGE = "Skladište datoteka trenutno nije dostupno. Pokušajte kasnije."
INSUFFICIENT_STORAGE_MESSAGE = "Nemate dovoljno slobodnog prostora za ovu datoteku."
FILE_NOT_FOUND_MESSAGE = "Datoteka nije pronađena."
FILE_CHANGED_MESSAGE = "Datoteka je u međuvremenu izmenjena. Pokušajte ponovo."
ITEM_NOT_FOUND_MESSAGE = "Stavka nije pronađena."
ITEM_EXISTS_MESSAGE = "Stavka sa ovim nazivom već postoji na ovoj lokaciji."
EXTENSION_CHANGE_MESSAGE = "Ekstenzija datoteke se ne može menjati."
INTEGRITY_MISMATCH_MESSAGE = "Sadržaj datoteke je izmenjen ili oštećen tokom prenosa. Pokušajte ponovo."

FolderId = Annotated[str, Path(max_length=24)]
FileId = Annotated[str, Path(max_length=24)]
ItemId = Annotated[str, Path(max_length=24)]
Sha256 = Annotated[str | None, Form(max_length=64, pattern=SHA256_PATTERN)]


def _find_own_folder(folder_id: str, owner_id: str) -> dict:
    return _find_readable_item(folder_id, {"id": owner_id}, "folder", FOLDER_NOT_FOUND_MESSAGE)


def _can_read(item: dict, user: dict) -> bool:
    return item.get("owner_id") == user["id"]


def _can_write(item: dict, user: dict) -> bool:
    return item.get("owner_id") == user["id"]


def _find_writable_item(item_id: str, user: dict, item_type: str | None, not_found_message: str) -> dict:
    return _find_accessible_item(item_id, user, item_type, not_found_message, _can_write)


def _find_readable_item(item_id: str, user: dict, item_type: str | None, not_found_message: str) -> dict:
    return _find_accessible_item(item_id, user, item_type, not_found_message, _can_read)


def _find_accessible_item(
    item_id: str,
    user: dict,
    item_type: str | None,
    not_found_message: str,
    can_access: Callable[[dict, dict], bool],
) -> dict:
    try:
        object_id = ObjectId(item_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found_message)

    query = {"_id": object_id}
    if item_type:
        query["type"] = item_type
    item = items_collection.find_one(query)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found_message)
    if not can_access(item, user):
        log_security_event("ACCESS_DENIED", user["id"], reason="NOT_OWNER", item_id=str(object_id))
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found_message)
    return item


def _check_file_type_or_raise(name: str, file: UploadFile, user: dict) -> str:
    try:
        return check_file_type(name, file.file, ALLOWED_FILE_EXTENSIONS)
    except FileTypeError as e:
        logger.warning("Odbijeno otpremanje za korisnika %s: %s", user["id"], e.reason)
        log_security_event("VALIDATION_FAILED", user["id"], fields=["file"], reason="FILE_TYPE_REJECTED")
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=e.message)


def _hash_or_raise(file: UploadFile, expected_sha256: str | None, user: dict) -> str:
    file_sha256 = sha256_of_file(file.file)
    if expected_sha256 is not None and expected_sha256.lower() != file_sha256:
        logger.warning("Odbijeno otpremanje za korisnika %s: kontrolna suma se ne poklapa", user["id"])
        log_security_event("UNEXPECTED_STATE_CHANGE", user["id"], reason="UPLOAD_CHECKSUM_MISMATCH")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INTEGRITY_MISMATCH_MESSAGE)
    return file_sha256


def _item_response(item: dict) -> ItemResponse:
    return ItemResponse(
        id=str(item["_id"]),
        name=item["name"],
        type=item["type"],
        size=item.get("size"),
        content_type=item.get("content_type"),
        sha256=item.get("sha256"),
        created_at=item["created_at"],
        updated_at=item.get("updated_at", item["created_at"]),
    )


@router.post("/folders", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(data: CreateFolderRequest, user: dict = Depends(get_current_user)):
    owner_id = user["id"]
    parent_id = None
    ancestors = []
    if data.parent_id is not None:
        parent = _find_writable_item(data.parent_id, user, "folder", FOLDER_NOT_FOUND_MESSAGE)
        parent_id = parent["_id"]
        ancestors = parent.get("ancestors", []) + [parent_id]

    now = datetime.now(timezone.utc)
    folder = {
        "name": data.name,
        "type": "folder",
        "owner_id": owner_id,
        "parent_id": parent_id,
        "ancestors": ancestors,
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = items_collection.insert_one(folder)
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=FOLDER_EXISTS_MESSAGE)

    return FolderResponse(
        id=str(result.inserted_id),
        name=data.name,
        parent_id=str(parent_id) if parent_id else None,
        created_at=now,
    )


@router.get("/folders/{folder_id}/content", response_model=list[ItemResponse])
def get_folder_content(
    folder_id: FolderId,
    response: Response,
    sort: Literal["name", "size", "updated_at"] = "name",
    order: Literal["asc", "desc"] = "asc",
    limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    user: dict = Depends(get_current_user),
):
    owner_id = user["id"]
    parent_id = None
    if folder_id != ROOT_FOLDER:
        parent_id = _find_own_folder(folder_id, owner_id)["_id"]

    query = {"owner_id": owner_id, "parent_id": parent_id}
    direction = ASCENDING if order == "asc" else DESCENDING
    sort_spec = [("type", DESCENDING), (sort, direction)]
    if sort != "name":
        sort_spec.append(("name", ASCENDING))
    sort_spec.append(("_id", ASCENDING))

    response.headers["X-Total-Count"] = str(items_collection.count_documents(query))

    items = (
        items_collection.find(
            query,
            {"name": 1, "type": 1, "size": 1, "content_type": 1, "sha256": 1, "created_at": 1, "updated_at": 1},
        )
        .collation(NAME_COLLATION)
        .sort(sort_spec)
        .skip(offset)
        .limit(limit)
    )

    return [_item_response(item) for item in items]


@router.get("/folders/{folder_id}/path", response_model=list[PathItem])
def get_folder_path(folder_id: FolderId, user: dict = Depends(get_current_user)):
    if folder_id == ROOT_FOLDER:
        return []

    owner_id = user["id"]
    folder = _find_own_folder(folder_id, owner_id)
    ancestor_ids = folder.get("ancestors", [])

    names = {
        ancestor["_id"]: ancestor["name"]
        for ancestor in items_collection.find(
            {"_id": {"$in": ancestor_ids}, "owner_id": owner_id},
            {"name": 1},
        )
    }

    path = [PathItem(id=str(a_id), name=names[a_id]) for a_id in ancestor_ids if a_id in names]
    path.append(PathItem(id=str(folder["_id"]), name=folder["name"]))
    return path


def _reserve_or_raise(owner_id: str, size: int) -> None:
    try:
        reserve_storage(owner_id, size)
    except InsufficientStorageError:
        raise HTTPException(status_code=status.HTTP_507_INSUFFICIENT_STORAGE, detail=INSUFFICIENT_STORAGE_MESSAGE)
    except UsersServiceUnavailableError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=USERS_UNAVAILABLE_MESSAGE)


def _file_response(item: dict) -> FileResponse:
    return FileResponse(
        id=str(item["_id"]),
        name=item["name"],
        parent_id=str(item["parent_id"]) if item.get("parent_id") else None,
        size=item["size"],
        content_type=item["content_type"],
        version=item.get("version", 1),
        sha256=item.get("sha256"),
        created_at=item["created_at"],
        updated_at=item.get("updated_at", item["created_at"]),
    )


def _file_size(file: UploadFile) -> int:
    if file.size is not None:
        return file.size
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    return size


@router.post("/folders/{folder_id}/files", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
def upload_file(
    folder_id: FolderId,
    file: UploadFile,
    sha256: Sha256 = None,
    user: dict = Depends(get_current_user),
):
    owner_id = user["id"]
    parent_id = None
    ancestors = []
    if folder_id != ROOT_FOLDER:
        parent = _find_writable_item(folder_id, user, "folder", FOLDER_NOT_FOUND_MESSAGE)
        parent_id = parent["_id"]
        ancestors = parent.get("ancestors", []) + [parent_id]

    sync_storage_if_pending(owner_id)

    try:
        name = validate_file_name(file.filename or "")
    except ValueError as e:
        log_security_event("VALIDATION_FAILED", owner_id, fields=["file"], reason="INVALID_FILE_NAME")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": "Podaci nisu ispravni.", "errors": {"file": str(e)}},
        )

    size = _file_size(file)
    if size > MAX_UPLOAD_SIZE_BYTES:
        log_security_event("VALIDATION_FAILED", owner_id, fields=["file"], reason="FILE_TOO_LARGE")
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=FILE_TOO_LARGE_MESSAGE.format(limit=MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)),
        )
    content_type = _check_file_type_or_raise(name, file, user)
    file_sha256 = _hash_or_raise(file, sha256, user)

    if items_collection.find_one({"owner_id": owner_id, "parent_id": parent_id, "name": name, "type": "file"}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=FILE_EXISTS_MESSAGE)

    _reserve_or_raise(owner_id, size)

    storage_key = f"{owner_id}/{uuid.uuid4().hex}"

    try:
        upload_object(storage_key, file.file, size, content_type)
    except StorageUnavailableError:
        release_storage(owner_id, size)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=STORAGE_UNAVAILABLE_MESSAGE)

    now = datetime.now(timezone.utc)
    document = {
        "name": name,
        "type": "file",
        "owner_id": owner_id,
        "parent_id": parent_id,
        "ancestors": ancestors,
        "size": size,
        "content_type": content_type,
        "storage_key": storage_key,
        "sha256": file_sha256,
        "version": 1,
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = items_collection.insert_one(document)
    except DuplicateKeyError:
        delete_object(storage_key)
        release_storage(owner_id, size)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=FILE_EXISTS_MESSAGE)

    document["_id"] = result.inserted_id
    return _file_response(document)


@router.post("/files/{file_id}/versions", response_model=FileResponse)
def upload_file_version(
    file_id: FileId,
    file: UploadFile,
    sha256: Sha256 = None,
    user: dict = Depends(get_current_user),
):
    owner_id = user["id"]
    existing = _find_writable_item(file_id, user, "file", FILE_NOT_FOUND_MESSAGE)
    sync_storage_if_pending(owner_id)

    size = _file_size(file)
    if size > MAX_UPLOAD_SIZE_BYTES:
        log_security_event("VALIDATION_FAILED", owner_id, fields=["file"], reason="FILE_TOO_LARGE")
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=FILE_TOO_LARGE_MESSAGE.format(limit=MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)),
        )

    content_type = _check_file_type_or_raise(existing["name"], file, user)
    file_sha256 = _hash_or_raise(file, sha256, user)

    size_difference = size - existing.get("size", 0)
    if size_difference > 0:
        _reserve_or_raise(owner_id, size_difference)

    storage_key = f"{owner_id}/{uuid.uuid4().hex}"

    try:
        upload_object(storage_key, file.file, size, content_type)
    except StorageUnavailableError:
        if size_difference > 0:
            release_storage(owner_id, size_difference)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=STORAGE_UNAVAILABLE_MESSAGE)

    updated = items_collection.find_one_and_update(
        {"_id": existing["_id"], "storage_key": existing["storage_key"]},
        [
            {
                "$set": {
                    "storage_key": storage_key,
                    "size": size,
                    "content_type": content_type,
                    "sha256": file_sha256,
                    "updated_at": datetime.now(timezone.utc),
                    "version": {"$add": [{"$ifNull": ["$version", 1]}, 1]},
                }
            }
        ],
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        delete_object(storage_key)
        if size_difference > 0:
            release_storage(owner_id, size_difference)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=FILE_CHANGED_MESSAGE)

    delete_object(existing["storage_key"])
    if size_difference < 0:
        release_storage(owner_id, -size_difference)

    return _file_response(updated)


@router.patch("/items/{item_id}", response_model=ItemResponse)
def rename_item(item_id: ItemId, data: RenameRequest, user: dict = Depends(get_current_user)):
    item = _find_writable_item(item_id, user, None, ITEM_NOT_FOUND_MESSAGE)

    if item["name"] == data.name:
        return _item_response(item)

    if item["type"] == "file" and file_extension(data.name) != file_extension(item["name"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=EXTENSION_CHANGE_MESSAGE)

    changes = {"name": data.name, "updated_at": datetime.now(timezone.utc)}

    try:
        updated = items_collection.find_one_and_update(
            {"_id": item["_id"], "owner_id": item["owner_id"]},
            {"$set": changes},
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ITEM_EXISTS_MESSAGE)

    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ITEM_NOT_FOUND_MESSAGE)

    return _item_response(updated)


@router.get("/allowed-types", response_model=AllowedFileTypesResponse)
def get_allowed_file_types(user: dict = Depends(get_current_user)):
    return AllowedFileTypesResponse(extensions=ALLOWED_FILE_EXTENSIONS)


@router.get("/files/{file_id}/integrity", response_model=IntegrityResponse)
def check_file_integrity(file_id: FileId, user: dict = Depends(get_current_user)):
    item = _find_readable_item(file_id, user, "file", FILE_NOT_FOUND_MESSAGE)
    expected_sha256 = item.get("sha256")
    if not expected_sha256:
        return IntegrityResponse(status="UNKNOWN", sha256=None, checked_at=datetime.now(timezone.utc))

    try:
        actual_sha256 = object_sha256(item["storage_key"])
    except ObjectNotFoundError:
        actual_sha256 = None
    except StorageUnavailableError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=STORAGE_UNAVAILABLE_MESSAGE)

    if actual_sha256 == expected_sha256:
        return IntegrityResponse(status="INTACT", sha256=expected_sha256, checked_at=datetime.now(timezone.utc))

    current = items_collection.find_one({"_id": item["_id"]}, {"storage_key": 1})
    if not current or current["storage_key"] != item["storage_key"]:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=FILE_CHANGED_MESSAGE)

    logger.error("Narušen integritet datoteke %s korisnika %s", item["_id"], item["owner_id"])
    log_security_event(
        "UNEXPECTED_STATE_CHANGE",
        user["id"],
        reason="FILE_CONTENT_MISSING" if actual_sha256 is None else "FILE_CONTENT_MODIFIED",
        item_id=str(item["_id"]),
    )
    return IntegrityResponse(status="MODIFIED", sha256=expected_sha256, checked_at=datetime.now(timezone.utc))
