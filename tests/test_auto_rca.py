"""Unit tests for order-api and Auto-RCA webhook logic (runs fast without Docker)."""

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent


def load_module(name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(name, file_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


order_app = load_module("order_app", ROOT / "app" / "app.py")
auto_rca = load_module("auto_rca_webhook", ROOT / "auto_rca" / "webhook.py")


def test_order_api_health_and_simulate_error():
    """Verify /health returns 200 initially and 503 after /simulate-error."""
    order_app.is_healthy = True
    client = order_app.app.test_client()

    assert client.get("/health").status_code == 200
    assert client.post("/simulate-error").status_code == 200
    assert client.get("/health").status_code == 503


def test_auto_rca_ignores_resolved_alerts():
    """Resolved alerts should not restart the target container."""
    client = auto_rca.app.test_client()
    with patch.object(auto_rca, "restart_target_container") as mock_restart:
        resp = client.post(
            "/alert",
            json={"alerts": [{"status": "resolved", "labels": {"alertname": "OrderApiUnhealthy"}}]},
        )

    assert resp.status_code == 200
    mock_restart.assert_not_called()
    assert resp.get_json()["processed"][0]["action"] == "none"


def test_auto_rca_firing_alert_writes_report_and_respects_cooldown(tmp_path):
    """Firing alert creates an RCA report, restarts once, and respects cooldown on immediate retry."""
    auto_rca.REPORTS_DIR = tmp_path
    auto_rca.last_restart_epoch = 0.0
    auto_rca.COOLDOWN_SECONDS = 60

    fake_container = MagicMock()
    fake_container.status = "running"
    fake_container.attrs = {"State": {"ExitCode": 0, "OOMKilled": False}, "RestartCount": 0}
    fake_container.logs.return_value = b"[FAULT] Simulated service failure triggered!"

    fake_docker = MagicMock()
    fake_docker.containers.get.return_value = fake_container

    client = auto_rca.app.test_client()
    with patch.object(auto_rca, "get_docker_client", return_value=fake_docker), \
         patch.object(
             auto_rca,
             "check_target_health",
             side_effect=[(False, 503, "unhealthy"), (True, 200, "healthy"), (True, 200, "healthy")],
         ), \
         patch("time.sleep", return_value=None):
        first = client.post(
            "/alert",
            json={"alerts": [{"status": "firing", "labels": {"alertname": "OrderApiUnhealthy"}, "annotations": {"summary": "503"}}]},
        )
        second = client.post(
            "/alert",
            json={"alerts": [{"status": "firing", "labels": {"alertname": "OrderApiUnhealthy"}, "annotations": {"summary": "503"}}]},
        )

    assert first.status_code == 200
    assert first.get_json()["processed"][0]["outcome"] == "success"
    assert second.status_code == 200
    assert second.get_json()["processed"][0]["outcome"] == "skipped_cooldown"
    fake_container.restart.assert_called_once()
    assert len(list(tmp_path.glob("incident_*.txt"))) == 2
