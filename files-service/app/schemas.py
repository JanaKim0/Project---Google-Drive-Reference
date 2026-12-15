import unicodedata
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

NAME_MAX_LENGTH = 255
NAME_INPUT_MAX_LENGTH = 1000
ALLOWED_NAME_PUNCTUATION = set(" .,-_()[]{}'!&+=#@%~;^$")
ALLOWED_NAME_EXTRA_CATEGORIES = {"So", "Sc", "Pd"}
ALLOWED_NAME_CHARS_TEXT = "slova, cifre, razmak i znakove . , - _ ( ) [ ] { } ' ! & + = # @ % ~ ; ^ $"


def _is_allowed_name_char(char: str) -> bool:
    category = unicodedata.category(char)
    return (
        char in ALLOWED_NAME_PUNCTUATION
        or category[0] in ("L", "N", "M")
        or category in ALLOWED_NAME_EXTRA_CATEGORIES
    )


def validate_item_name(value: str, label: str) -> str:
    if len(value) > NAME_INPUT_MAX_LENGTH:
        raise ValueError(f"{label} može imati najviše {NAME_MAX_LENGTH} karaktera.")
    value = unicodedata.normalize("NFC", value).strip()
    if not value:
        raise ValueError(f"{label} je obavezan.")
    if len(value) > NAME_MAX_LENGTH:
        raise ValueError(f"{label} može imati najviše {NAME_MAX_LENGTH} karaktera.")
    if not all(_is_allowed_name_char(char) for char in value):
        raise ValueError(f"{label} sme sadržati samo {ALLOWED_NAME_CHARS_TEXT}")
    if set(value) == {"."}:
        raise ValueError(f"{label} nije dozvoljen.")
    return value


def validate_file_name(value: str) -> str:
    return validate_item_name(value.replace("\\", "/").split("/")[-1], "Naziv datoteke")


class CreateFolderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=NAME_INPUT_MAX_LENGTH)
    parent_id: str | None = Field(default=None, max_length=24)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return validate_item_name(value, "Naziv foldera")


class RenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=NAME_INPUT_MAX_LENGTH)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return validate_item_name(value, "Naziv")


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
    sha256: str | None = None
    created_at: datetime
    updated_at: datetime


class FileResponse(BaseModel):
    id: str
    name: str
    parent_id: str | None
    size: int
    content_type: str
    version: int
    sha256: str | None = None
    created_at: datetime
    updated_at: datetime


class PathItem(BaseModel):
    id: str
    name: str


class AllowedFileTypesResponse(BaseModel):
    extensions: list[str]


class IntegrityResponse(BaseModel):
    status: Literal["INTACT", "MODIFIED", "UNKNOWN"]
    sha256: str | None
    checked_at: datetime
    