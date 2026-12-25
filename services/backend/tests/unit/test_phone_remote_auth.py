from __future__ import annotations

from pathlib import Path

from starlette.testclient import TestClient

from app.main import LanDiscoveryResponder, create_app


def test_phone_remote_pairing_and_token_enforcement(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MONDAY_DB_PATH", str(tmp_path / "phone_remote.db"))
    monkeypatch.setenv("MONDAY_SANDBOX_ROOT", str(tmp_path / "ws"))
    app = create_app()

    # 1. Localhost client can call initPairing and settings without token
    local_client = TestClient(app)
    r_local = local_client.get("/api/v1/settings")
    assert r_local.status_code == 200

    pair_init = local_client.post("/api/v1/devices/pair/init")
    assert pair_init.status_code == 200
    init_data = pair_init.json()
    assert len(str(init_data["code"])) == 6
    assert "pair_urls" in init_data

    # 2. Remote client (192.168.1.50) is blocked with 401 before pairing
    remote_client = TestClient(app, client=("192.168.1.50", 54321))
    assert remote_client.get("/api/v1/health").status_code == 200
    assert remote_client.get("/api/v1/settings").status_code == 401

    # 3. Remote client pairs with 6-digit code and receives device_token
    comp = remote_client.post(
        "/api/v1/devices/pair/complete",
        json={
            "code": init_data["code"],
            "device_name": "Android Phone",
            "platform": "mobile",
            "capabilities": ["web", "remote"],
        },
    )
    assert comp.status_code == 200
    comp_data = comp.json()
    token = comp_data["device_token"]
    dev_id = comp_data["device_id"]
    assert token

    # 4. Authenticated remote client can access /api/v1/settings
    ok_res = remote_client.get("/api/v1/settings", headers={"X-Monday-Device-Token": token})
    assert ok_res.status_code == 200

    # 5. Revoking device immediately invalidates token
    rev = local_client.post(f"/api/v1/devices/{dev_id}/revoke")
    assert rev.status_code == 200
    denied = remote_client.get("/api/v1/settings", headers={"X-Monday-Device-Token": token})
    assert denied.status_code == 401

    # 6. Brute-force pairing rate limit locks out after 5 invalid attempts
    for _ in range(5):
        bad = remote_client.post(
            "/api/v1/devices/pair/complete",
            json={"code": "000000", "device_name": "Bad", "platform": "mobile", "capabilities": []},
        )
        assert bad.status_code == 400
    locked = remote_client.post(
        "/api/v1/devices/pair/complete",
        json={"code": "000000", "device_name": "Bad", "platform": "mobile", "capabilities": []},
    )
    assert locked.status_code == 400
    assert "wait 60 seconds" in locked.text.lower()


def test_lan_udp_discovery_responder():
    import json
    import socket

    disc = LanDiscoveryResponder(http_port=8765, udp_port=0)
    disc.start()
    try:
        assert disc.bound_port > 0
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2.0)
        s.sendto(b"MONDAY_DISCOVER", ("127.0.0.1", disc.bound_port))
        data, _ = s.recvfrom(512)
        s.close()
        parsed = json.loads(data.decode("utf-8"))
        assert parsed["app"] == "MONDAY"
        assert parsed["port"] == 8765
    finally:
        disc.stop()
