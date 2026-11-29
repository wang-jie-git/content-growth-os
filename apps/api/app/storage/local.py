"""Local-disk asset storage (V1 backend).

The interface is deliberately the same shape an S3 backend would have: a signed upload
URL, a complete-upload confirmation, and a signed download URL. Swapping backends must
not require touching business code.

Safety: every storage key is resolved under ``storage_root`` and rejected if it escapes —
an upload filename must never be able to write outside the asset directory.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import ValidationFailed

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
MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # 200MB
URL_TTL_SECONDS = 900


def _root() -> Path:
    root = Path(get_settings().storage_root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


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
    """Keys are server-generated; the client filename never becomes a path component."""
    safe_ext = "".join(ch for ch in Path(filename).suffix.lower() if ch.isalnum() or ch == ".")[:12]
    return f"ws/{workspace_id}/{uuid.uuid4().hex}{safe_ext}"


def resolve(storage_key: str) -> Path:
    root = _root()
    candidate = (root / storage_key).resolve()
    if root not in candidate.parents and candidate != root:
        raise ValidationFailed("非法的存储路径")
    return candidate


def _sign(storage_key: str, expires: int) -> str:
    # HMAC for short-lived asset URLs. Reuses the JWT secret so there is one root secret
    # to rotate; the payload prefix keeps the two uses from being interchangeable.
    secret = f"storage:{get_settings().jwt_secret}".encode()
    payload = f"{storage_key}:{expires}".encode()
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()[:32]


def signed_upload_url(storage_key: str) -> dict[str, object]:
    """The client PUTs the bytes to this path; local backend means an API route."""
    expires = int(time.time()) + URL_TTL_SECONDS
    return {
        "upload_url": f"/api/v1/storage/upload?key={storage_key}&expires={expires}&sig={_sign(storage_key, expires)}",
        "method": "PUT",
        "expires_at": expires,
        "headers": {},
    }


def signed_download_url(storage_key: str) -> dict[str, object]:
    expires = int(time.time()) + URL_TTL_SECONDS
    return {
        "download_url": f"/api/v1/storage/file?key={storage_key}&expires={expires}&sig={_sign(storage_key, expires)}",
        "expires_at": expires,
    }


def verify(storage_key: str, expires: int, sig: str) -> None:
    if expires < int(time.time()):
        raise ValidationFailed("链接已过期，请重新获取")
    if not hmac.compare_digest(_sign(storage_key, expires), sig):
        raise ValidationFailed("链接签名无效")


def write(storage_key: str, data: bytes) -> int:
    path = resolve(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return len(data)


def exists(storage_key: str) -> bool:
    try:
        return resolve(storage_key).is_file()
    except ValidationFailed:
        return False


def read(storage_key: str) -> bytes:
    return resolve(storage_key).read_bytes()


def remove(storage_key: str) -> None:
    path = resolve(storage_key)
    if path.is_file():
        os.remove(path)
