import logging
from typing import BinaryIO

import urllib3
from minio import Minio
from minio.error import S3Error

from app.config import (
    S3_ACCESS_KEY,
    S3_BUCKET,
    S3_CONNECT_TIMEOUT_SECONDS,
    S3_ENDPOINT,
    S3_READ_TIMEOUT_SECONDS,
    S3_SECRET_KEY,
    S3_SECURE,
)
from app.integrity import CHUNK_SIZE, sha256_of_chunks

logger = logging.getLogger(__name__)

STORAGE_ERRORS = (S3Error, urllib3.exceptions.HTTPError, OSError)

s3_client = Minio(
    S3_ENDPOINT,
    access_key=S3_ACCESS_KEY,
    secret_key=S3_SECRET_KEY,
    secure=S3_SECURE,
    http_client=urllib3.PoolManager(
        timeout=urllib3.Timeout(connect=S3_CONNECT_TIMEOUT_SECONDS, read=S3_READ_TIMEOUT_SECONDS),
        retries=urllib3.Retry(total=1, backoff_factor=0.2),
    ),
)


class StorageUnavailableError(Exception):
    pass


class ObjectNotFoundError(Exception):
    pass


def ensure_bucket() -> None:
    try:
        if not s3_client.bucket_exists(S3_BUCKET):
            s3_client.make_bucket(S3_BUCKET)
    except STORAGE_ERRORS as e:
        logger.warning("Nije moguće pripremiti bucket u object store-u: %s", e)


def upload_object(key: str, data: BinaryIO, size: int, content_type: str) -> None:
    try:
        s3_client.put_object(S3_BUCKET, key, data, length=size, content_type=content_type)
    except STORAGE_ERRORS as e:
        logger.warning("Otpremanje u object store nije uspelo: %s", e)
        raise StorageUnavailableError from e


def delete_object(key: str) -> None:
    try:
        s3_client.remove_object(S3_BUCKET, key)
    except STORAGE_ERRORS as e:
        logger.warning("Brisanje objekta %s iz object store-a nije uspelo: %s", key, e)


def object_sha256(key: str) -> str:
    response = None
    try:
        response = s3_client.get_object(S3_BUCKET, key)
        return sha256_of_chunks(response.stream(CHUNK_SIZE))
    except S3Error as e:
        if e.code == "NoSuchKey":
            raise ObjectNotFoundError from e
        logger.warning("Čitanje objekta %s iz object store-a nije uspelo: %s", key, e)
        raise StorageUnavailableError from e
    except STORAGE_ERRORS as e:
        logger.warning("Čitanje objekta %s iz object store-a nije uspelo: %s", key, e)
        raise StorageUnavailableError from e
    finally:
        if response is not None:
            response.close()
            response.release_conn()
            