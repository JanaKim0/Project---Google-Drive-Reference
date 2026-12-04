import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

NAME_MAX_LENGTH = 255
FORBIDDEN_NAME_CHARS = re.compile(r"[/\\\x00-\x1f]")


def validate_file_name(value: str) -> str:
    value = value.replace("\\", "/").split("/")[-1].strip()
    if not value:
        raise ValueError("Naziv datoteke je obavezan.")
    if len(value) > NAME_MAX_LENGTH:
        raise ValueError("Naziv datoteke može imati najviše 255 karaktera.")
    if FORBIDDEN_NAME_CHARS.search(value) or set(value) == {"."}:
        raise ValueError("Naziv datoteke nije dozvoljen.")
    return value


class CreateFolderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    parent_id: str | None = Field(default=None, max_length=24)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Naziv foldera je obavezan.")
        if len(value) > NAME_MAX_LENGTH:
            raise ValueError("Naziv foldera može imati najviše 255 karaktera.")
        if FORBIDDEN_NAME_CHARS.search(value):
            raise ValueError("Naziv foldera ne sme sadržati znakove / i \\.")
        if set(value) == {"."}:
            raise ValueError("Naziv foldera nije dozvoljen.")
        return value


class RenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Naziv je obavezan.")
        if len(value) > NAME_MAX_LENGTH:
            raise ValueError("Naziv može imati najviše 255 karaktera.")
        if FORBIDDEN_NAME_CHARS.search(value):
            raise ValueError("Naziv ne sme sadržati znakove / i \\.")
        if set(value) == {"."}:
            raise ValueError("Naziv nije dozvoljen.")
        return value


class FolderResponse(BaseModel):
    id: str
    name: str
    parent_id: str | None
    created_at: datetime


class ItemResponse(BaseModel):
    id: str
    name: str
    type: str
    size: int | None = None
    content_type: str | None = None
    created_at: datetime
    updated_at: datetime


class FileResponse(BaseModel):
    id: str
    name: str
    parent_id: str | None
    size: int
    content_type: str
    version: int
    created_at: datetime
    updated_at: datetime


class PathItem(BaseModel):
    id: str
    name: str