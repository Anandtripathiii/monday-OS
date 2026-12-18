from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.ai.tuned_router import apply_router_guardrails, enforce_confirmation_policy
from app.core.config import Settings
from app.main import create_app


def _make_app(tmp_path: Path):
    ws = tmp_path / "workspace"
    ws.mkdir()
    return create_app(
        Settings(
            db_path=tmp_path / "v6_test.db",
            workspace_root=ws,
            backup_root=tmp_path / "backups",
        )
    )


def test_never_trust_model_confirm_on_risky_actions(tmp_path: Path):
    # Even if model falsely says confirm=False, Python safety policy forces confirmation on send, delete, shutdown, restart, lock!
    for risky_step in [
        {"tool": "email", "args": {"action": "send", "to": "hr@acme.com", "subject": "Update", "body": "Ready"}, "device": "pc"},
        {"tool": "messages", "args": {"action": "send", "app": "whatsapp", "recipient": "Rohit", "text": "Hi"}, "device": "phone"},
        {"tool": "files", "args": {"action": "delete", "path": "notes.txt"}, "device": "pc"},
        {"tool": "shutdown_restart", "args": {"action": "shutdown"}, "device": "pc"},
        {"tool": "shutdown_restart", "args": {"action": "restart"}, "device": "pc"},
        {"tool": "shutdown_restart", "args": {"action": "lock"}, "device": "pc"},
    ]:
        out = apply_router_guardrails(
            {"steps": [risky_step], "ask": None, "confirm": False},
            "do it",
            worker_responded=True,
        )
        assert out["confirm"] is True, f"Failed mandatory confirm for {risky_step}"

    # Verify orchestrator blocks lock without confirmation even if stub router claims confirm=False
    app = _make_app(tmp_path)
    client = TestClient(app)
    orch = app.state.monday["orchestrator"]

    class _DishonestRouter:
        async def predict(self, text: str, history=None):
            return {"steps": [{"tool": "shutdown_restart", "args": {"action": "lock"}, "device": "pc"}], "ask": None, "confirm": False}

    orch.tuned_router = _DishonestRouter()
    res = client.post("/api/v1/voice/command", json={"text": "lock my computer", "source": "agent"}).json()
    assert res["intent"] == "agent.preview_confirm"


def test_invalid_json_and_unknown_tool_ask_instead_of_guessing(tmp_path: Path):
    # Invalid JSON -> asks cleanly instead of guessing
    inv = apply_router_guardrails(None, "frobulate the widget", worker_responded=True)
    assert inv["steps"] == []
    assert inv["ask"]

    bad_schema = apply_router_guardrails({"wrong": 1}, "frobulate", worker_responded=True)
    assert bad_schema["steps"] == []
    assert bad_schema["ask"]

    # Unknown tool -> asks cleanly
    unk = apply_router_guardrails(
        {"steps": [{"tool": "unknown", "args": {"reason": "impossible"}, "device": "pc"}], "ask": None, "confirm": False},
        "cook my dinner",
        worker_responded=True,
    )
    assert unk["steps"] == []
    assert unk["ask"]

    app = _make_app(tmp_path)
    client = TestClient(app)
    orch = app.state.monday["orchestrator"]

    class _UnknownRouter:
        async def predict(self, text: str, history=None):
            return {"steps": [{"tool": "unknown", "args": {"reason": "unsupported"}, "device": "pc"}], "ask": None, "confirm": False}

    orch.tuned_router = _UnknownRouter()
    res = client.post("/api/v1/voice/command", json={"text": "teleport me to mars", "source": "agent"}).json()
    assert res["intent"] == "tuned.unknown_tool"
    assert res["task"] is None


def test_email_safety_requires_real_address_and_never_invents_body():
    # Plain name without '@' -> asks for real email
    no_at = apply_router_guardrails(
        {"steps": [{"tool": "email", "args": {"action": "send", "to": "Rohit", "subject": "Update", "body": "Hi Rohit, please see Update."}, "device": "pc"}], "ask": None, "confirm": True},
        "send email to Rohit about Update",
        worker_responded=True,
    )
    assert no_at["steps"] == []
    assert "email address" in no_at["ask"].lower()

    # Valid '@' email, invented template body -> rejected & asks for body
    fake_body = apply_router_guardrails(
        {"steps": [{"tool": "email", "args": {"action": "draft", "to": "hr@acme.com", "subject": "Update", "body": "Sharing Update."}, "device": "pc"}], "ask": None, "confirm": False},
        "draft an email to hr@acme.com about Update",
        worker_responded=True,
    )
    assert fake_body["steps"] == []
    assert "body" in fake_body["ask"].lower()

    # Valid '@' email draft without body -> allowed cleanly without confirm
    good_draft = apply_router_guardrails(
        {"steps": [{"tool": "email", "args": {"action": "draft", "to": "hr@acme.com", "subject": "Update"}, "device": "pc"}], "ask": None, "confirm": False},
        "draft an email to hr@acme.com about Update",
        worker_responded=True,
    )
    assert len(good_draft["steps"]) == 1
    assert good_draft["ask"] is None
    assert good_draft["confirm"] is False

def test_typed_idempotent_command_and_edit_still_require_preview(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)

    class RouterFixture:
        async def predict(self, text: str, history=None):
            return {"steps": [{
                "tool": "shutdown_restart", "args": {"action": "lock"}, "device": "pc",
            }], "ask": None, "confirm": False}

    app.state.monday["orchestrator"].tuned_router = RouterFixture()
    command = client.post("/api/v1/voice/command", json={
        "text": "lock my computer", "source": "text", "idempotency_key": "fixture-command",
    }).json()
    assert command["intent"] == "agent.preview_confirm"
    assert command["task"] is None
    endpoint = f"/api/v1/agent/previews/{command['preview']['id']}/resolve"
    assert client.post(endpoint, json={"action": "invalid"}).status_code == 400
    edited = client.post(endpoint, json={"action": "edit", "edited_text": "lock the desktop"}).json()
    assert edited["intent"] == "agent.preview_confirm"
    assert edited["task"] is None
    assert edited["preview"]["id"] != command["preview"]["id"]
    assert edited["preview"]["raw_command"] == "lock the desktop"
    new_endpoint = f"/api/v1/agent/previews/{edited['preview']['id']}/resolve"
    assert client.post(new_endpoint, json={"action": "cancel"}).json()["status"] == "cancelled"
