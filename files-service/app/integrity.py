import hashlib
from collections.abc import Iterable
from typing import BinaryIO

CHUNK_SIZE = 1024 * 1024
SHA256_PATTERN = r"^[0-9a-fA-F]{64}$"


def sha256_of_chunks(chunks: Iterable[bytes]) -> str:
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()


def sha256_of_file(data: BinaryIO) -> str:
    data.seek(0)
    try:
        return sha256_of_chunks(iter(lambda: data.read(CHUNK_SIZE), b""))
    finally:
        data.seek(0)
        