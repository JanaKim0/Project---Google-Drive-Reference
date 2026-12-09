import mimetypes
import uuid
from datetime import datetime, timezone
from typing import Annotated, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, UploadFile, status
from fastapi.responses import JSONResponse
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.collation import Collation
from pymongo.errors import DuplicateKeyError

from app.auth import USERS_UNAVAILABLE_MESSAGE, get_current_user
from app.config import MAX_UPLOAD_SIZE_BYTES
from app.db import items_collection
from app.quota import (
    InsufficientStorageError,
    UsersServiceUnavailableError,
    release_storage,
    reserve_storage,
    sync_storage_if_pending,
)
from app.schemas import (
    CreateFolderRequest,
    FileResponse,
    FolderResponse,
    ItemResponse,
    PathItem,
    RenameRequest,
    validate_file_name,
)
from app.storage import StorageUnavailableError, delete_object, upload_object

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

FolderId = Annotated[str, Path(max_length=24)]
FileId = Annotated[str, Path(max_length=24)]
ItemId = Annotated[str, Path(max_length=24)]


def _find_own_folder(folder_id: str, owner_id: str) -> dict:
    try:
        object_id = ObjectId(folder_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=FOLDER_NOT_FOUND_MESSAGE)

    folder = items_collection.find_one(
        {"_id": object_id, "owner_id": owner_id, "type": "folder"},
        {"_id": 1, "name": 1, "ancestors": 1},
    )
    if not folder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=FOLDER_NOT_FOUND_MESSAGE)
    return folder


def _item_response(item: dict) -> ItemResponse:
    return ItemResponse(
        id=str(item["_id"]),
        name=item["name"],
        type=item["type"],
        size=item.get("size"),
        content_type=item.get("content_type"),
        created_at=item["created_at"],
        updated_at=item.get("updated_at", item["created_at"]),
    )


@router.post("/folders", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(data: CreateFolderRequest, user: dict = Depends(get_current_user)):
    owner_id = user["id"]
    parent_id = None
    ancestors = []
    if data.parent_id is not None:
        parent = _find_own_folder(data.parent_id, owner_id)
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
            {"name": 1, "type": 1, "size": 1, "content_type": 1, "created_at": 1, "updated_at": 1},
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


def _find_own_file(file_id: str, owner_id: str) -> dict:
    try:
        object_id = ObjectId(file_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=FILE_NOT_FOUND_MESSAGE)

    item = items_collection.find_one({"_id": object_id, "owner_id": owner_id, "type": "file"})
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=FILE_NOT_FOUND_MESSAGE)
    return item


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
def upload_file(folder_id: FolderId, file: UploadFile, user: dict = Depends(get_current_user)):
    owner_id = user["id"]
    parent_id = None
    ancestors = []
    if folder_id != ROOT_FOLDER:
        parent = _find_own_folder(folder_id, owner_id)
        parent_id = parent["_id"]
        ancestors = parent.get("ancestors", []) + [parent_id]

    sync_storage_if_pending(owner_id)

    try:
        name = validate_file_name(file.filename or "")
    except ValueError as e:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": "Podaci nisu ispravni.", "errors": {"file": str(e)}},
        )

    size = _file_size(file)
    if size > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=FILE_TOO_LARGE_MESSAGE.format(limit=MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)),
        )

    if items_collection.find_one({"owner_id": owner_id, "parent_id": parent_id, "name": name, "type": "file"}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=FILE_EXISTS_MESSAGE)

    _reserve_or_raise(owner_id, size)

    content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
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
def upload_file_version(file_id: FileId, file: UploadFile, user: dict = Depends(get_current_user)):
    owner_id = user["id"]
    existing = _find_own_file(file_id, owner_id)
    sync_storage_if_pending(owner_id)

    size = _file_size(file)
    if size > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=FILE_TOO_LARGE_MESSAGE.format(limit=MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)),
        )

    size_difference = size - existing.get("size", 0)
    if size_difference > 0:
        _reserve_or_raise(owner_id, size_difference)

    content_type = mimetypes.guess_type(existing["name"])[0] or "application/octet-stream"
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
    owner_id = user["id"]
    try:
        object_id = ObjectId(item_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ITEM_NOT_FOUND_MESSAGE)

    item = items_collection.find_one({"_id": object_id, "owner_id": owner_id})
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ITEM_NOT_FOUND_MESSAGE)

    if item["name"] == data.name:
        return _item_response(item)

    changes = {"name": data.name, "updated_at": datetime.now(timezone.utc)}
    if item["type"] == "file":
        changes["content_type"] = mimetypes.guess_type(data.name)[0] or "application/octet-stream"

    try:
        updated = items_collection.find_one_and_update(
            {"_id": object_id, "owner_id": owner_id},
            {"$set": changes},
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ITEM_EXISTS_MESSAGE)

    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ITEM_NOT_FOUND_MESSAGE)

    return _item_response(updated)