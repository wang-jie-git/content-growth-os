"""Phase 9 — M-3 cancellation.

These tests use a **real local HTTP server with a deliberately delayed response**.
Mocking the provider would prove nothing: the question is whether the socket is torn
down, and only the server can answer that.

Measured facts this suite encodes (httpx 0.29.0):
- closing the client / the pool does NOT stop an in-flight blocking request;
- cancelling the asyncio task DOES (the server never completes the response).
"""

from __future__ import annotations

import http.server
import json
import socketserver
import threading
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from app.ai.providers.base import TaskCancelled
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.main import app as shared_app


class _Server:
    """Delayed chat-completions server that records what really happened."""

    def __init__(self, delay: float = 4.0) -> None:
        self.state = {"started": 0, "finished": 0, "broken": 0}
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self) -> None:
                outer.state["started"] += 1
                self.rfile.read(int(self.headers.get("content-length") or 0))
                try:
                    time.sleep(delay)
                    body = json.dumps(
                        {
                            "id": "req",
                            "model": "m",
                            "choices": [
                                {
                                    "message": {
                                        "content": '{"echo": "ok", "context_seen": ["workspace"], '
                                        '"summary": "s", "assumptions": [], "missing_information": [], '
                                        '"warnings": []}'
                                    },
                                    "finish_reason": "stop",
                                }
                            ],
                            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                        }
                    ).encode()
                    self.send_response(200)
                    self.send_header("content-length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    self.wfile.flush()
                    outer.state["finished"] += 1
                except (BrokenPipeError, ConnectionResetError, OSError):
                    outer.state["broken"] += 1

            def log_message(self, *args: object) -> None:
                return

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self._srv = Server(("127.0.0.1", 0), Handler)
        self.port = self._srv.server_address[1]
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)

    def __enter__(self) -> _Server:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._srv.shutdown()
        self._srv.server_close()


def _provider(port: int) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        name="local-test", base_url=f"http://127.0.0.1:{port}", api_key="k", default_model="m", timeout=30
    )


# ------------------------------------------------------------------ provider level
def test_cancel_actually_terminates_the_request() -> None:
    """The server must never finish the response once we cancel."""
    with _Server(delay=5.0) as srv:
        provider = _provider(srv.port)
        flag = {"cancel": False}

        def flip() -> None:
            time.sleep(0.8)
            flag["cancel"] = True

        threading.Thread(target=flip, daemon=True).start()
        started = time.perf_counter()
        with pytest.raises(TaskCancelled):
            provider.generate_text(system="s", user="u", should_cancel=lambda: flag["cancel"])
        elapsed = time.perf_counter() - started

        assert elapsed < 3.0, f"cancel took {elapsed:.1f}s; it should abort immediately"
        time.sleep(1.0)
        assert srv.state["started"] == 1
        assert srv.state["finished"] == 0, "server completed the response: request was NOT aborted"


def test_without_cancel_the_request_completes_normally() -> None:
    with _Server(delay=0.2) as srv:
        result = _provider(srv.port).generate_text(system="s", user="u")
        assert result.text
        assert srv.state["finished"] == 1


def test_provider_declares_its_capability_honestly() -> None:
    provider = _provider(1)
    assert provider.cancel_capable is True
    # the note must not claim the server stopped billing
    assert "无法" in provider.cancel_note


# ------------------------------------------------------------------ runner level
@pytest.fixture()
def ctx() -> dict:
    client = TestClient(shared_app)
    email = f"x{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "取消测试", "workspace_name": "取消测试"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


# ------------------------------------------------------------------ runner level
def _runner_with(provider: object) -> object:
    """A TaskRunner bound to a given provider instance (no global cache involvement)."""
    from app.ai.orchestration.runner import TaskRunner
    from app.db.session import SessionLocal

    runner = TaskRunner(SessionLocal())
    runner._provider = provider
    return runner


def test_runner_cancel_mid_flight_marks_cancelled_and_skips_persistence() -> None:
    """The decisive test: real delayed server, real runner, real DB row."""
    from app.db.session import SessionLocal
    from app.domains.ai_runtime.models import AgentTask

    client = TestClient(shared_app)
    email = f"r{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "runner", "workspace_name": "runner"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}

    # No /auth/me endpoint: the workspace member list carries the user id.
    members = client.get(f"/api/v1/workspaces/{ws}/members", headers=h).json()["items"]
    user_id = uuid.UUID(members[0]["user_id"])

    db = SessionLocal()
    try:
        task = AgentTask(
            workspace_id=uuid.UUID(ws),
            created_by=user_id,  # without this the runner fails with ACTOR_MISSING
            task_type="runtime_probe",
            agent_key="runtime_probe",
            status="queued",
            input_json={},
        )
        db.add(task)
        db.commit()
        task_id = task.id
    finally:
        db.close()

    with _Server(delay=6.0) as srv:
        runner = _runner_with(_provider(srv.port))

        cancel_state: dict[str, object] = {}

        def cancel_soon() -> None:
            try:
                time.sleep(0.8)
                s2 = SessionLocal()
                try:
                    row = s2.get(AgentTask, task_id)
                    row.cancel_requested = True
                    s2.commit()
                    cancel_state["ok"] = True
                finally:
                    s2.close()
            except Exception as exc:  # surface it instead of losing it in the thread
                cancel_state["error"] = f"{type(exc).__name__}: {exc}"

        threading.Thread(target=cancel_soon, daemon=True).start()
        started = time.perf_counter()
        runner.execute(task_id)  # type: ignore[attr-defined]
        elapsed = time.perf_counter() - started

        db = SessionLocal()
        try:
            final = db.get(AgentTask, task_id)
            assert final.status == "cancelled", (
                f"status={final.status} code={final.error_code} "
                f"msg={(final.error_message or '')[:200]} cancel={final.cancel_requested}"
            )
            assert final.output_json in (None, {}), "a cancelled task must persist no result"
        finally:
            db.close()

        assert not cancel_state.get("error"), f"cancel thread failed: {cancel_state['error']}"
        assert cancel_state.get("ok"), "cancel thread never set the flag"
        assert elapsed < 4.0, f"runner waited {elapsed:.1f}s; the request was not aborted"
        time.sleep(1.0)
        assert srv.state["finished"] == 0, "server completed: request was not aborted"


def test_final_guard_blocks_persistence_even_without_provider_abort() -> None:
    """Constraint B: correctness must not depend on the abort succeeding."""
    from app.ai.orchestration import runner as runner_mod

    source = inspect_module_source(runner_mod)
    assert "_raise_if_cancelled(task)" in source
    # the guard must appear before the assignment that persists output
    guard = source.index("_raise_if_cancelled(task)")
    persist = source.index("task.output_json = output")
    assert guard < persist


def inspect_module_source(module: object) -> str:
    import inspect

    return inspect.getsource(module)


def test_repeated_cancel_is_idempotent(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    created = c["client"].post(
        f"{base}/ai-tasks",
        json={"agent_key": "runtime_probe", "task_type": "runtime_probe", "input_json": {}},
        headers=c["h"],
    )
    body = created.json()
    task_id = body.get("task_id") or body.get("id")
    first = c["client"].post(f"{base}/ai-tasks/{task_id}/cancel", headers=c["h"])
    second = c["client"].post(f"{base}/ai-tasks/{task_id}/cancel", headers=c["h"])
    # Either both accepted or the second is a no-op conflict; never a 5xx.
    assert first.status_code < 500
    assert second.status_code < 500


def test_cancelled_task_never_advances_its_plan() -> None:
    import inspect

    from app.domains.orchestration import engine

    source = inspect.getsource(engine._absorb_task_result)
    assert "cancelled" in source, "the plan engine must handle cancelled nodes explicitly"
