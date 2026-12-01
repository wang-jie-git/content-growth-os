"""S3-compatible asset storage (AWS S3, MinIO, Cloudflare R2 via custom endpoint).

The public ``app.storage`` facade keeps the same function shape as the local backend:
presigned upload/download URLs, existence checks and object metadata. Business code must
never branch on the backend.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings
from app.core.errors import AppError, NotFound, ValidationFailed

ALLOWED_MIME = {
    "image/jpeg": "image",
    "image/png": "image",
    "image/webp": "image",
    "image/gif": "image",
    "video/mp4": "video",
    "video/quicktime": "video",
    "audio/mpeg": "audio",
    "audio/wav": "audio",
    "application/pdf": "document",
}
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
URL_TTL_SECONDS = 900


def _settings() -> Settings:
    from app.core.config import get_settings

    return get_settings()


class StorageUnavailable(AppError):
    status_code = 503
    code = "STORAGE_UNAVAILABLE"


def _client() -> Any:
    s = _settings()
    return boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint_url or None,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key_id or None,
        aws_secret_access_key=s.s3_secret_access_key or None,
        config=Config(signature_version="s3v4", s3={"addressing_style": s.s3_addressing_style}),
    )


def _bucket() -> str:
    return _settings().s3_bucket


def asset_type_for(mime_type: str) -> str:
    return ALLOWED_MIME.get(mime_type, "other")


def validate_upload(filename: str, mime_type: str, size_bytes: int) -> None:
    if not filename.strip():
        raise ValidationFailed("文件名不能为空")
    if size_bytes <= 0:
        raise ValidationFailed("文件大小必须大于 0")
    if size_bytes > MAX_UPLOAD_BYTES:
        raise ValidationFailed(f"文件超过上限 {MAX_UPLOAD_BYTES // 1024 // 1024}MB")
    if mime_type not in ALLOWED_MIME:
        raise ValidationFailed(f"不支持的文件类型：{mime_type}")


def new_storage_key(workspace_id: uuid.UUID, filename: str) -> str:
    safe_ext = "".join(ch for ch in Path(filename).suffix.lower() if ch.isalnum() or ch == ".")[:12]
    return f"ws/{workspace_id}/{uuid.uuid4().hex}{safe_ext}"


def signed_upload_url(storage_key: str, *, mime_type: str | None = None) -> dict[str, object]:
    expires = URL_TTL_SECONDS
    params: dict[str, Any] = {"Bucket": _bucket(), "Key": storage_key}
    if mime_type:
        params["ContentType"] = mime_type
    try:
        url = _client().generate_presigned_url("put_object", Params=params, ExpiresIn=expires)
    except (BotoCoreError, ClientError) as exc:
        raise StorageUnavailable("存储服务暂不可用，无法生成上传地址") from exc
    return {
        "upload_url": url,
        "method": "PUT",
        "expires_at": 0,
        "headers": {"Content-Type": mime_type} if mime_type else {},
    }


def signed_download_url(storage_key: str) -> dict[str, object]:
    try:
        url = _client().generate_presigned_url(
            "get_object", Params={"Bucket": _bucket(), "Key": storage_key}, ExpiresIn=URL_TTL_SECONDS
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageUnavailable("存储服务暂不可用，无法生成下载地址") from exc
    return {"download_url": url, "expires_at": 0}


def head(storage_key: str) -> dict[str, Any] | None:
    """Return size/content-type metadata, or None when the object has not been uploaded."""
    try:
        resp = _client().head_object(Bucket=_bucket(), Key=storage_key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            return None
        if code == "403":
            raise NotFound("素材文件不存在") from exc
        raise StorageUnavailable("存储服务暂不可用") from exc
    except BotoCoreError as exc:
        raise StorageUnavailable("存储服务暂不可用") from exc
    return {"size": int(resp.get("ContentLength", 0)), "mime_type": resp.get("ContentType")}


def presign_download(storage_key: str, *, filename: str | None = None, mime_type: str | None = None) -> str:
    params: dict[str, Any] = {"Bucket": _bucket(), "Key": storage_key}
    if filename:
        params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
    if mime_type:
        params["ResponseContentType"] = mime_type
    try:
        return str(
            _client().generate_presigned_url("get_object", Params=params, ExpiresIn=URL_TTL_SECONDS)
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageUnavailable("存储服务暂不可用，无法生成下载地址") from exc


def exists(storage_key: str) -> bool:
    return head(storage_key) is not None


def ready() -> None:
    """Called at startup when S3 is selected; a bad bucket/credential must fail loudly."""
    try:
        _client().head_bucket(Bucket=_bucket())
    except ValueError as exc:
        raise RuntimeError("storage_backend='s3' requires S3_BUCKET") from exc
    except (BotoCoreError, ClientError) as exc:
        raise RuntimeError(f"storage_backend='s3' is not usable: bucket {_bucket()!r} is unreachable") from exc
