"""Test fixtures. Uses a dedicated test database and the in-process mock provider."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://cgos:cgos_dev_pw@127.0.0.1:15532/cgos_test")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdef")
os.environ["LLM_PROVIDER"] = "mock"
# Tests must never reach the network: no web search, ever.
os.environ["SEARCH_PROVIDER"] = "none"
# Semantic ranking is opt-in by deployment; tests set it explicitly in the focused suite.
os.environ["EMBEDDING_BACKEND"] = "disabled"
# Request limits are exercised with an in-memory Redis double in test_phase19_rate_limit;
# using the developer Redis from tests would make runs order-dependent.
os.environ["RATE_LIMIT_AUTH_PER_MINUTE"] = "0"
os.environ["RATE_LIMIT_AI_PER_MINUTE"] = "0"

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import Base

get_settings.cache_clear()

TEST_DB_URL = os.environ["DATABASE_URL"]

assert get_settings().search_provider == "none", "tests must run with web search disabled"
assert get_settings().llm_provider == "mock", "tests must run with the mock provider"


@pytest.fixture(scope="session", autouse=True)
def _database() -> Iterator[None]:
    admin_url = TEST_DB_URL.rsplit("/", 1)[0] + "/postgres"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    db_name = TEST_DB_URL.rsplit("/", 1)[1]
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}"'))
        conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    engine = create_engine(TEST_DB_URL)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture()
def db() -> Iterator[Session]:
    from sqlalchemy.orm import close_all_sessions

    from app.db import session as session_module

    engine = create_engine(TEST_DB_URL)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session_module.SessionLocal.configure(bind=engine)
    close_all_sessions()
    s = TestingSession()
    try:
        yield s
    finally:
        s.rollback()
        s.close()
        session_module.SessionLocal.configure(bind=session_module.engine)


@pytest.fixture()
def unique_email() -> str:
    return f"u{uuid.uuid4().hex[:10]}@example.com"
