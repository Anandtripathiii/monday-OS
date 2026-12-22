from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.finance.expense_parser import parse_expense_message
from app.main import create_app


def _make_app(tmp_path: Path):
    ws = tmp_path / "workspace"
    ws.mkdir()
    return create_app(
        Settings(
            db_path=tmp_path / "v4_test.db",
            workspace_root=ws,
            backup_root=tmp_path / "backups",
        )
    )


def test_google_calendar_tasks_dashboard_expenses_and_ai_tuning(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)

    d1 = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    d2 = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
    d3 = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d")

    # 1. Google Calendar push when connected + local pending push when disconnected
    ev_local = client.post(
        "/api/v1/calendar/events",
        json={"title": "Design Critique", "start_at": f"{d1}T14:00:00+05:30", "location": "Studio"},
    ).json()
    assert ev_local["sync_status"] == "local_only"

    client.post(
        "/api/v1/calendar/google/credentials",
        json={"access_token": "mock-token", "email": "fixture-user@example.test"},
    )
    assert client.get("/api/v1/calendar/google/status").json()["connected"] is True

    cal_svc = app.state.monday["calendar_service"]
    with patch.object(cal_svc, "_push_event_to_google", new=AsyncMock(return_value=("gcal_ev_999", None))):
        ev_pushed = client.post(
            "/api/v1/calendar/events",
            json={"title": "Investor Sync", "start_at": f"{d2}T11:00:00+05:30"},
        ).json()
        assert ev_pushed["sync_status"] == "synced"
        assert ev_pushed["google_event_id"] == "gcal_ev_999"

        # 2. Personal Task Manager + Calendar deadline sync
        t_res = client.post(
            "/api/v1/user-tasks",
            json={"title": "Submit project report", "priority": "high", "due_at": f"{d3}T17:00:00+05:30", "sync_calendar": True},
        ).json()
    assert t_res["status"] == "todo"
    assert t_res["calendar_event_id"] != ""
    client.patch(f"/api/v1/user-tasks/{t_res['id']}", json={"status": "done"})
    assert client.get("/api/v1/user-tasks").json()[0]["status"] == "done"

    # 3. Message & Notification Automatic Expense Extraction (ignoring OTPs!)
    assert parse_expense_message("Your HDFC login OTP is 491022. Do not share.") is None
    parsed_upi = parse_expense_message("Rs. 465.50 debited from a/c XX4321 to VPA swiggy@axisbank")
    assert parsed_upi is not None
    assert parsed_upi["amount"] == 465.5
    assert parsed_upi["merchant"] == "Swiggy"
    assert parsed_upi["category"] == "Food & Dining"

    # Incoming SMS notification automatically populates Expenses ledger without duplicates
    client.post(
        "/api/v1/notifications/ingest",
        json={
            "source_app": "Messages",
            "source_kind": "companion",
            "notif_type": "message",
            "sender": "HDFC Bank",
            "title": "Transaction Alert",
            "body_preview": "INR 1,299.00 spent on HDFC Card ending 8812 at Amazon",
            "suppress_speech": True,
        },
    )
    # Send duplicate again -> deduplicated cleanly
    client.post(
        "/api/v1/expenses/parse-messages",
        json={"messages": ["INR 1,299.00 spent on HDFC Card ending 8812 at Amazon", "Paid ₹240 to Uber"]},
    )
    exp_state = client.get("/api/v1/expenses").json()
    assert exp_state["summary"]["total_transactions"] == 2
    assert exp_state["summary"]["month_spend"] == 1539.0

    # 4. Unified User Dashboard aggregates Calendar, Tasks, Expenses & AI Tuning
    dash = client.get("/api/v1/dashboard/summary").json()
    assert dash["expenses_summary"]["month_spend"] == 1539.0
    assert dash["completed_tasks_count"] == 1
    assert len(dash["calendar_upcoming"]) >= 1
    assert dash["tuning_count"] >= 40

    # 5. Human AI Q&A Tuning, Synthesis, Custom Training & Natural Chat
    gen = client.post("/api/v1/ai/tuning/generate", json={"topic": "coffee & sleep", "count": 4}).json()
    assert gen["added_count"] == 4
    client.post(
        "/api/v1/ai/tuning/examples",
        json={"question": "what's the vibe tonight?", "ideal_answer": "Chill mode—finish that one small task and call it a day."},
    )
    eval_res = client.post("/api/v1/ai/tuning/evaluate").json()
    assert eval_res["human_cue_accuracy_pct"] >= 80.0
    assert eval_res["robotic_phrase_rate_pct"] == 0.0

    chat = client.post(
        "/api/v1/voice/command",
        json={"text": "what's the vibe tonight?", "source": "text"},
    ).json()
    assert "chill mode" in chat["reply"].lower()

    # 6. Regression: ignore empty/'...' unclear voice inputs and never get stuck on 'understanding'
    ignored_dots = client.post("/api/v1/voice/command", json={"text": "...", "source": "voice"}).json()
    assert ignored_dots["intent"] == "voice.ignored_empty"
    assert ignored_dots["reply"] == ""

    ignored_noise = client.post("/api/v1/voice/command", json={"text": "hmm...", "source": "voice"}).json()
    assert ignored_noise["intent"] == "voice.ignored_empty"
    assert ignored_noise["reply"] == ""

    voice_reply = client.post("/api/v1/voice/command", json={"text": "what's the vibe tonight?", "source": "voice"}).json()
    assert "chill mode" in voice_reply["reply"].lower()
    diag_after = client.get("/api/v1/voice/diagnostics").json()
    assert diag_after["voice_state"]["voice_state"] in ("standby", "listening", "disabled")
    assert diag_after["voice_state"]["voice_state"] != "understanding"
