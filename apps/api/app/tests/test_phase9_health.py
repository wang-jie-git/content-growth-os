"""Phase 9 P9-5 — liveness/readiness must not lie.

Found in audit: /healthz returned HTTP 200 with {"db": "down"} when the database was
unreachable. Every orchestrator probe reads the status code, so a dead database looked
completely healthy.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app as shared_app


def test_healthz_reports_ok_when_database_works() -> None:
    r = TestClient(shared_app).get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["db"] == "ok"
    assert body["version"] == shared_app.version


def test_healthz_returns_503_when_database_is_down(monkeypatch) -> None:
    """Simulate the DB being unreachable at the session level."""
    import app.main as main_mod

    class DeadSession:
        def __enter__(self) -> DeadSession:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def execute(self, *args: object, **kwargs: object) -> None:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(main_mod, "SessionLocal", DeadSession)
    r = TestClient(shared_app).get("/healthz")
    assert r.status_code == 503, "a dead database must not look healthy to a status-code probe"
    body = r.json()
    assert body["status"] == "degraded"
    assert body["db"] == "down"
    assert body["db_error"] == "OperationalError"


def test_healthz_never_leaks_credentials(monkeypatch) -> None:
    import app.main as main_mod

    class LeakySession:
        def __enter__(self) -> LeakySession:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def execute(self, *args: object, **kwargs: object) -> None:
            raise OperationalError("SELECT 1", {}, Exception("password=cgos_dev_pw host=127.0.0.1 database=cgos"))

    monkeypatch.setattr(main_mod, "SessionLocal", LeakySession)
    text = TestClient(shared_app).get("/healthz").text
    assert "cgos_dev_pw" not in text, "the error detail leaked a password"
    assert "127.0.0.1" not in text
