"""Phase 9 — `make dev-up` must recover the stack and return control.

The machine's Docker is stopped deliberately (power saving), and the first symptom is a
page error: "连接失败：无法连接到 127.0.0.1:15532". Restarting the container is not
enough — a running API keeps a dead connection pool, so it must be restarted too.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def _script(name: str) -> str:
    return (ROOT / "scripts" / name).read_text()


def test_dev_up_waits_for_docker() -> None:
    src = _script("dev-up.sh")
    assert "docker info" in src, "must detect a stopped Docker daemon"
    assert "open -a Docker" in src, "must try to start Docker Desktop on macOS"


def test_dev_up_restarts_the_api_to_rebuild_the_pool() -> None:
    """A DB restart alone leaves a dead pool in the already-running API."""
    src = _script("dev-up.sh")
    assert 'pkill -f "uvicorn app.main:app' in src
    assert "healthz" in src


def test_dev_up_fails_loudly_with_a_reason() -> None:
    src = _script("dev-up.sh")
    assert "fail()" in src
    # each stage names the log file so the user knows where to look
    assert "/tmp/cgos-api.log" in src
    assert "/tmp/cgos-migrate.log" in src


def test_background_processes_are_detached() -> None:
    """Without disown, `make dev-up` inherits the pipe and never returns."""
    src = _script("dev-up.sh")
    assert "disown" in src
    assert "</dev/null" in src


def test_dev_down_stops_web_by_port() -> None:
    """`pkill -f vite.*--port` never matched; vite's port comes from config."""
    src = _script("dev-down.sh")
    assert "lsof -ti" in src
    assert 'pkill -f "vite' not in src


def test_scripts_are_executable() -> None:
    for name in ("dev-up.sh", "dev-down.sh"):
        assert os.access(ROOT / "scripts" / name, os.X_OK), f"{name} not executable"


def test_makefile_exposes_dev_up() -> None:
    makefile = (ROOT / "Makefile").read_text()
    assert "dev-up:" in makefile
    assert "dev-down:" in makefile
