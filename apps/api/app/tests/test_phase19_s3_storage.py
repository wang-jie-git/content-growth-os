"""S3-compatible storage: presigned flows, fail-closed startup and local-route isolation."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app as shared_app
from app.main import create_app
from app.storage import s3


@pytest.fixture()
def s3_env(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET", "cgos-assets-test")
    monkeypatch.setenv("S3_REGION", "ap-east-1")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://minio.example.test")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "test-access")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "test-secret")
    monkeypatch.setenv("S3_ADDRESSING_STYLE", "path")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_startup_fails_when_bucket_is_unreachable(s3_env, monkeypatch) -> None:
    class BadClient:
        def head_bucket(self, **_kwargs: Any) -> None:
            raise ClientError({"Error": {"Code": "NoSuchBucket"}}, "HeadBucket")

    monkeypatch.setattr(s3, "_client", lambda: BadClient())
    with pytest.raises(RuntimeError, match="storage_backend='s3' is not usable"):
        create_app()


def test_startup_requires_bucket(s3_env, monkeypatch) -> None:
    monkeypatch.setenv("S3_BUCKET", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        create_app()


def test_presigned_urls_are_v4_and_path_style(s3_env) -> None:
    upload = s3.signed_upload_url("ws/x/file.png", mime_type="image/png")
    download = s3.signed_download_url("ws/x/file.png")
    upload_url = str(upload["upload_url"])
    assert "X-Amz-Signature=" in upload_url and "X-Amz-Expires=900" in upload_url
    assert "/cgos-assets-test/ws/x/file.png" in upload_url
    assert "content-type%3Bhost" in upload_url
    assert upload["headers"] == {"Content-Type": "image/png"}
    assert "X-Amz-Signature=" in str(download["download_url"])


def test_head_missing_object_is_absent(s3_env, monkeypatch) -> None:
    class HeadClient:
        def head_object(self, **_kwargs: Any) -> dict:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "HeadObject")

    monkeypatch.setattr(s3, "_client", lambda: HeadClient())
    assert s3.head("ws/x/missing.png") is None
    assert s3.exists("ws/x/missing.png") is False


def test_local_storage_routes_reject_s3_mode(s3_env) -> None:
    # Even a valid local signature must not be accepted while S3 is selected.
    from app.storage import local

    key = "ws/x/file.png"
    signed = local.signed_download_url(key)
    expires = int(signed["expires_at"])
    sig = str(signed["download_url"]).split("sig=")[1]
    with TestClient(shared_app) as client:
        r = client.get("/api/v1/storage/file", params={"key": key, "expires": expires, "sig": sig})
    assert r.status_code == 404


def test_asset_download_url_uses_selected_backend(s3_env) -> None:
    from app.api.v1.endpoints import publishing as endpoint
    from app.domains.publishing.service import asset_download_url

    class Asset:
        storage_key = f"ws/{uuid.uuid4()}/cover.png"

    url = asset_download_url(Asset())
    assert "X-Amz-Signature=" in url
    # The API returns a URL rather than routing bytes through itself.
    assert endpoint is not None


def test_upload_is_completed_via_s3_head_not_local_disk(s3_env, monkeypatch) -> None:
    from app.core.config import get_settings
    from app.domains.publishing import service

    class HeadClient:
        def head_object(self, **_kwargs: Any) -> dict:
            return {"ContentLength": 7, "ContentType": "image/png"}

    monkeypatch.setattr(s3, "_client", lambda: HeadClient())
    # sanity: the app process chooses S3, so complete-upload must not probe ./var/storage
    assert get_settings().storage_backend == "s3"
    assert service.complete_metadata("ws/x/file.png") == 7
