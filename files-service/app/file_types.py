import codecs
import zipfile
from collections.abc import Callable
from typing import BinaryIO

HEADER_SIZE = 4096
TEXT_SAMPLE_SIZE = 64 * 1024

NOT_ALLOWED_MESSAGE = "Tip datoteke nije dozvoljen. Dozvoljeni tipovi: {allowed}."
CONTENT_MISMATCH_MESSAGE = "Sadržaj datoteke ne odgovara tipu .{extension}."


class FileTypeError(Exception):
    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.message = message
        self.reason = reason


def _header(data: BinaryIO, size: int = HEADER_SIZE) -> bytes:
    data.seek(0)
    head = data.read(size)
    data.seek(0)
    return head


def _starts_with(*prefixes: bytes) -> Callable[[BinaryIO], bool]:
    return lambda data: _header(data).startswith(prefixes)


def _riff(kind: bytes) -> Callable[[BinaryIO], bool]:
    def check(data: BinaryIO) -> bool:
        head = _header(data)
        return head[:4] == b"RIFF" and head[8:12] == kind

    return check


def _is_mp3(data: BinaryIO) -> bool:
    head = _header(data)
    return head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)


def _is_mp4(data: BinaryIO) -> bool:
    return _header(data)[4:8] == b"ftyp"


def _zip_names(data: BinaryIO) -> list[str] | None:
    if not _header(data).startswith(b"PK\x03\x04"):
        return None
    try:
        with zipfile.ZipFile(data) as archive:
            return archive.namelist()
    except (zipfile.BadZipFile, ValueError):
        return None
    finally:
        data.seek(0)


def _is_zip(data: BinaryIO) -> bool:
    return _header(data).startswith(b"PK\x05\x06") or _zip_names(data) is not None


def _office_open_xml(folder: str) -> Callable[[BinaryIO], bool]:
    def check(data: BinaryIO) -> bool:
        names = _zip_names(data)
        return bool(names) and "[Content_Types].xml" in names and any(name.startswith(folder) for name in names)

    return check


def _open_document(mime_type: str) -> Callable[[BinaryIO], bool]:
    def check(data: BinaryIO) -> bool:
        if not _header(data).startswith(b"PK\x03\x04"):
            return False
        try:
            with zipfile.ZipFile(data) as archive:
                return archive.read("mimetype").strip() == mime_type.encode("ascii")
        except (zipfile.BadZipFile, KeyError, ValueError):
            return False
        finally:
            data.seek(0)

    return check


def _is_text(data: BinaryIO) -> bool:
    sample = _header(data, TEXT_SAMPLE_SIZE)
    if b"\x00" in sample:
        return False
    try:
        codecs.getincrementaldecoder("utf-8")().decode(sample, final=False)
    except UnicodeDecodeError:
        return False
    return True


OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

FILE_TYPES: dict[str, tuple[str, Callable[[BinaryIO], bool]]] = {
    "pdf": ("application/pdf", _starts_with(b"%PDF-")),
    "txt": ("text/plain", _is_text),
    "csv": ("text/csv", _is_text),
    "md": ("text/markdown", _is_text),
    "rtf": ("application/rtf", _starts_with(b"{\\rtf")),
    "doc": ("application/msword", _starts_with(OLE_SIGNATURE)),
    "xls": ("application/vnd.ms-excel", _starts_with(OLE_SIGNATURE)),
    "ppt": ("application/vnd.ms-powerpoint", _starts_with(OLE_SIGNATURE)),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        _office_open_xml("word/"),
    ),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", _office_open_xml("xl/")),
    "pptx": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        _office_open_xml("ppt/"),
    ),
    "odt": ("application/vnd.oasis.opendocument.text", _open_document("application/vnd.oasis.opendocument.text")),
    "ods": (
        "application/vnd.oasis.opendocument.spreadsheet",
        _open_document("application/vnd.oasis.opendocument.spreadsheet"),
    ),
    "odp": (
        "application/vnd.oasis.opendocument.presentation",
        _open_document("application/vnd.oasis.opendocument.presentation"),
    ),
    "jpg": ("image/jpeg", _starts_with(b"\xff\xd8\xff")),
    "jpeg": ("image/jpeg", _starts_with(b"\xff\xd8\xff")),
    "png": ("image/png", _starts_with(b"\x89PNG\r\n\x1a\n")),
    "gif": ("image/gif", _starts_with(b"GIF87a", b"GIF89a")),
    "webp": ("image/webp", _riff(b"WEBP")),
    "bmp": ("image/bmp", _starts_with(b"BM")),
    "mp3": ("audio/mpeg", _is_mp3),
    "wav": ("audio/wav", _riff(b"WAVE")),
    "mp4": ("video/mp4", _is_mp4),
    "zip": ("application/zip", _is_zip),
    "7z": ("application/x-7z-compressed", _starts_with(b"7z\xbc\xaf\x27\x1c")),
}


def file_extension(name: str) -> str:
    stem, dot, extension = name.rpartition(".")
    return extension.lower() if dot and stem else ""


def check_file_type(name: str, data: BinaryIO, allowed_extensions: list[str]) -> str:
    extension = file_extension(name)
    if extension not in allowed_extensions:
        raise FileTypeError(
            NOT_ALLOWED_MESSAGE.format(allowed=", ".join(allowed_extensions)),
            "nedozvoljen tip",
        )

    content_type, matches = FILE_TYPES[extension]
    if not matches(data):
        raise FileTypeError(CONTENT_MISMATCH_MESSAGE.format(extension=extension), "sadržaj ne odgovara tipu")
    return content_type
