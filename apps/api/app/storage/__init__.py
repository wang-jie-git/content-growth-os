"""Storage facade. Business code imports this module, never a concrete backend."""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings

from . import local, s3

__all__ = [
    "asset_type_for",
    "complete_metadata",
    "exists",
    "new_storage_key",
    "signed_download_url",
    "signed_upload_url",
    "validate_upload",
    "verify_local_url",
    "write_local",
]


def _backend() -> Any:
    return s3 if get_settings().storage_backend == "s3" else local


def asset_type_for(mime_type: str) -> str:
    return _backend().asset_type_for(mime_type)


def validate_upload(filename: str, mime_type: str, size_bytes: int) -> None:
    _backend().validate_upload(filename, mime_type, size_bytes)


def new_storage_key(workspace_id: Any, filename: str) -> str:
    return _backend().new_storage_key(workspace_id, filename)


def signed_upload_url(storage_key: str, *, mime_type: str | None = None) -> dict[str, object]:
    if get_settings().storage_backend == "s3":
        return s3.signed_upload_url(storage_key, mime_type=mime_type)
    return local.signed_upload_url(storage_key)


def signed_download_url(storage_key: str) -> dict[str, object]:
    return _backend().signed_download_url(storage_key)


def exists(storage_key: str) -> bool:
    return bool(_backend().exists(storage_key))


def complete_metadata(storage_key: str) -> int:
    """Size in bytes of the uploaded object, raising Conflict when it is absent."""
    from app.core.errors import Conflict

    if get_settings().storage_backend == "s3":
        meta = s3.head(storage_key)
        if meta is None:
            raise Conflict("文件尚未上传完成，无法确认")
        return int(meta["size"])
    path = local.resolve(storage_key)
    if not path.is_file():
        raise Conflict("文件尚未上传完成，无法确认")
    return path.stat().st_size


def verify_local_url(key: str, expires: int, sig: str) -> None:
    """Only local presigned URLs use in-API HMAC routes."""
    local.verify(key, expires, sig)


def write_local(key: str, data: bytes) -> int:
    return local.write(key, data)
