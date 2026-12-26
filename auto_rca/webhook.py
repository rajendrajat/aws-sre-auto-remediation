"""Step 2: Automated RCA collector and self-healing webhook triggered by Alertmanager."""

from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import time

import docker
from docker.errors import DockerException, NotFound
from flask import Flask, Response, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
import requests

app = Flask(__name__)

TARGET_CONTAINER = os.getenv("TARGET_CONTAINER", "order-api")
TARGET_HEALTH_URL = os.getenv("TARGET_HEALTH_URL", "http://order-api:5000/health")
COOLDOWN_SECONDS = int(os.getenv("REMEDIATION_COOLDOWN_SECONDS", "60"))
REPORTS_DIR = Path(os.getenv("RCA_REPORTS_DIR", "/app/rca_reports"))
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

REMEDIATIONS_TOTAL = Counter(
    "auto_rca_remediations_total",
    "Total auto-remediation runs by outcome",
    ["outcome"],
)

last_restart_epoch = 0.0


def get_docker_client():
    """Return a Docker client connected to the host socket."""
    return docker.from_env()


def check_target_health(url: str = TARGET_HEALTH_URL, timeout: float = 3.0) -> tuple[bool, int, str]:
    """Probe the target service's /health endpoint and return (healthy, status_code, detail)."""
    try:
        resp = requests.get(url, timeout=timeout)
        return resp.status_code == 200, resp.status_code, resp.text.strip()
    except requests.RequestException as err:
        return False, 0, str(err)


def collect_rca_bundle(alert_name: str, summary: str) -> tuple[Path, str]:
    """Capture container state, recent logs, disk usage, and health check into an RCA file."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    report_path = REPORTS_DIR / f"incident_{ts}.txt"

    disk = shutil.disk_usage("/")
    disk_used_pct = round((disk.used / disk.total) * 100, 1)
    healthy, status_code, health_detail = check_target_health()

    container_info = "Unavailable"
    recent_logs = "Unavailable"
    try:
        client = get_docker_client()
        container = client.containers.get(TARGET_CONTAINER)
        state = container.attrs.get("State", {})
        container_info = (
            f"Status={container.status}, ExitCode={state.get('ExitCode')}, "
            f"OOMKilled={state.get('OOMKilled')}, RestartCount={container.attrs.get('RestartCount')}"
        )
        recent_logs = container.logs(tail=40).decode("utf-8", errors="replace").strip() or "(empty)"
    except (DockerException, NotFound) as err:
        container_info = f"Docker inspect failed: {err}"

    report_text = (
        f"=== AUTO-RCA INCIDENT REPORT ===\n"
        f"Timestamp (UTC): {ts}\n"
        f"Alert: {alert_name}\n"
        f"Summary: {summary}\n"
        f"Target Container: {TARGET_CONTAINER}\n"
        f"Container State: {container_info}\n"
        f"Pre-Remediation Health: healthy={healthy}, HTTP={status_code}, detail={health_detail}\n"
        f"Host Disk Usage (/): {disk_used_pct}%\n\n"
        f"--- Last 40 Container Log Lines ---\n"
        f"{recent_logs}\n"
    )
    report_path.write_text(report_text, encoding="utf-8")
    return report_path, report_text


def restart_target_container() -> tuple[str, str]:
    """Restart the target container if outside the cooldown window and verify recovery."""
    global last_restart_epoch
    now = time.time()
    elapsed = now - last_restart_epoch

    if elapsed < COOLDOWN_SECONDS:
        remaining = round(COOLDOWN_SECONDS - elapsed, 1)
        REMEDIATIONS_TOTAL.labels(outcome="skipped_cooldown").inc()
        return "skipped_cooldown", f"Cooldown active ({remaining}s remaining); skipping restart."

    try:
        client = get_docker_client()
        container = client.containers.get(TARGET_CONTAINER)
        container.restart(timeout=10)
        last_restart_epoch = time.time()
    except (DockerException, NotFound) as err:
        REMEDIATIONS_TOTAL.labels(outcome="failed").inc()
        return "failed", f"Container restart failed: {err}"

    time.sleep(3)
    healthy, status_code, _ = check_target_health()
    if healthy:
        REMEDIATIONS_TOTAL.labels(outcome="success").inc()
        return "success", f"Restarted {TARGET_CONTAINER}; /health recovered (HTTP {status_code})."

    REMEDIATIONS_TOTAL.labels(outcome="failed").inc()
    return "failed", f"Restarted {TARGET_CONTAINER}, but /health still returned HTTP {status_code}."


def send_notification(message: str) -> None:
    """Optionally send incident alert to Telegram if credentials are configured."""
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": message},
            timeout=5,
        )
    except requests.RequestException as err:
        print(f"[notify] Telegram send failed: {err}")


@app.route("/health")
def health():
    """Liveness check for the Auto-RCA service itself."""
    return jsonify({"status": "healthy"}), 200


@app.route("/reports")
def list_reports():
    """List saved RCA incident report filenames."""
    if not REPORTS_DIR.exists():
        return jsonify({"reports": []}), 200
    files = sorted((p.name for p in REPORTS_DIR.glob("incident_*.txt")), reverse=True)
    return jsonify({"reports": files[:20]}), 200


@app.route("/metrics")
def metrics():
    """Expose Prometheus metrics for Auto-RCA outcomes."""
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


@app.route("/alert", methods=["POST"])
def handle_alert():
    """Receive Alertmanager webhook payloads, collect RCA diagnostics, and auto-remediate."""
    payload = request.get_json(silent=True) or {}
    alerts = payload.get("alerts", [])
    if not alerts:
        return jsonify({"message": "No alerts in payload"}), 400

    results = []
    for alert in alerts:
        status = alert.get("status", "firing")
        alert_name = alert.get("labels", {}).get("alertname", "UnknownAlert")
        summary = alert.get("annotations", {}).get("summary", "No summary provided")

        if status != "firing":
            print(f"[resolved] {alert_name}: {summary}")
            results.append({"alert": alert_name, "action": "none", "status": status})
            continue

        report_path, _ = collect_rca_bundle(alert_name, summary)
        outcome, detail = restart_target_container()
        msg = f"[{outcome.upper()}] {alert_name}: {detail} (RCA: {report_path.name})"
        print(f"[auto-rca] {msg}")
        send_notification(msg)
        results.append({
            "alert": alert_name,
            "outcome": outcome,
            "detail": detail,
            "rca_file": report_path.name,
        })

    return jsonify({"processed": results}), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    print(f"Auto-RCA webhook listening on port {port} (target={TARGET_CONTAINER}, cooldown={COOLDOWN_SECONDS}s)")
    app.run(host="0.0.0.0", port=port)
