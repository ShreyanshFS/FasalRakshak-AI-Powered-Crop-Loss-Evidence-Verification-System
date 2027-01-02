"""
MinIO Storage Service — per ARCHITECTURE.md Decision 2-A.
Generates presigned upload/download URLs using the official minio-py SDK.
Media files are stored in MinIO; only the URL and metadata are persisted in PostgreSQL.
"""
from __future__ import annotations

from datetime import timedelta

from minio import Minio
from minio.error import S3Error

from app.config import settings


def _get_client() -> Minio:
    return Minio(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )


def object_url(object_name: str) -> str:
    """Internal reference stored in evidence.file_url. Browsers get a presigned URL instead."""
    return f"http://{settings.minio_endpoint}/{settings.minio_bucket_name}/{object_name}"


def object_name_from_url(file_url: str) -> str:
    return file_url.split(f"{settings.minio_bucket_name}/", 1)[-1]


def ensure_bucket_exists() -> None:
    """Creates the evidence bucket if it does not already exist."""
    client = _get_client()
    if not client.bucket_exists(settings.minio_bucket_name):
        client.make_bucket(settings.minio_bucket_name)


def generate_presigned_put_url(object_name: str) -> str:
    """
    Returns a presigned PUT URL valid for `minio_presigned_expiry_seconds`.
    The farmer's PWA uploads the raw image binary directly to this URL.
    """
    client = _get_client()
    url = client.presigned_put_object(
        bucket_name=settings.minio_bucket_name,
        object_name=object_name,
        expires=timedelta(seconds=settings.minio_presigned_expiry_seconds),
    )
    return url


def generate_presigned_get_url(object_name: str) -> str:
    """Returns a presigned GET URL for viewing stored evidence."""
    # Sign for the browser-facing HTTPS host. Rewriting a signed URL invalidates it.
    # A fixed region avoids discovery requests through the read-only public proxy.
    client = Minio(
        settings.minio_public_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=True,
        region=settings.minio_region,
    ) if settings.minio_public_endpoint else _get_client()
    return client.presigned_get_object(
        bucket_name=settings.minio_bucket_name,
        object_name=object_name,
        expires=timedelta(seconds=settings.minio_presigned_expiry_seconds),
    )


def upload_bytes(object_name: str, data: bytes, content_type: str = "image/jpeg") -> str:
    """
    Direct byte-stream upload (used by the AI worker when it re-fetches the image).
    Returns the internal MinIO object path.
    """
    import io
    client = _get_client()
    client.put_object(
        bucket_name=settings.minio_bucket_name,
        object_name=object_name,
        data=io.BytesIO(data),
        length=len(data),
        content_type=content_type,
    )
    return object_name
