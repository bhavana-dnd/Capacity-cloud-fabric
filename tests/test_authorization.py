from fastapi.testclient import TestClient
import server

client = TestClient(server.app)
PAYLOAD = {"robot_id": "SWEEPER-12", "priority": 1, "image_base64": "aGVsbG8="}

def test_low_tier_robot_cannot_spoof_critical_priority():
    response = client.post("/predict", json=PAYLOAD, headers={"X-Robot-Token": "sweeper-token"})
    assert response.status_code == 403


def test_rogue_token_returns_authentication_rejection_contract():
    response = client.post(
        "/api/v1/inference",
        json={
            "robot_id": "ROGUE-BOT",
            "image_base64": "aGVsbG8=",
            "criticality": "CRITICAL",
            "deadline_ms": 50,
        },
        headers={
            "X-Fleet-Tenant": "FLEET-UNKNOWN",
            "X-Robot-Token": "rogue-unauthorized-xyz",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or unauthorized robot token"
