"""Settings and storage must not claim capabilities the backend does not provide."""

from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.main import create_app
from app.storage import local


def test_non_local_storage_is_rejected_at_startup(monkeypatch) -> None:
    # create_app() reads a cached settings object; clear it before and after so the
    # rest of the suite keeps using the test environment's configuration.
    get_settings.cache_clear()
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    try:
        with pytest.raises(RuntimeError, match="storage_backend"):
            create_app()
    finally:
        monkeypatch.delenv("STORAGE_BACKEND", raising=False)
        get_settings.cache_clear()


def test_asset_links_are_signed_and_expire() -> None:
    key = "ws/example/file.png"
    upload = local.signed_upload_url(key)
    download = local.signed_download_url(key)
    for link in (str(upload["upload_url"]), str(download["download_url"])):
        assert "expires=" in link and "sig=" in link
    expires = int(download["expires_at"])
    signature = str(download["download_url"]).split("sig=")[1]
    local.verify(key, expires=expires, sig=signature)
    with pytest.raises(ValidationFailed):
        local.verify(key, expires=expires, sig="bad")
    with pytest.raises(ValidationFailed):
        local.verify(key, expires=0, sig=signature)
