"""Step 1: Sample microservice with Prometheus metrics and fault simulation endpoints."""

import os
from flask import Flask, Response, jsonify
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest

app = Flask(__name__)

# In-memory health flag (restarting the container resets it back to True)
is_healthy = True

APP_UP = Gauge("app_up", "1 if service is healthy, 0 if unhealthy")
APP_REQUESTS = Counter("app_requests_total", "Total HTTP requests", ["endpoint", "status"])

APP_UP.set(1)


@app.route("/")
def index():
    """Main endpoint returning 200 when healthy or 500 when fault mode is active."""
    if not is_healthy:
        APP_REQUESTS.labels(endpoint="/", status="500").inc()
        return jsonify({"service": "order-api", "status": "error", "detail": "simulated failure"}), 500

    APP_REQUESTS.labels(endpoint="/", status="200").inc()
    return jsonify({"service": "order-api", "status": "ok"}), 200


@app.route("/health")
def health():
    """Health check endpoint monitored by Prometheus and our Auto-RCA bot."""
    if not is_healthy:
        APP_UP.set(0)
        APP_REQUESTS.labels(endpoint="/health", status="503").inc()
        return jsonify({"status": "unhealthy"}), 503

    APP_UP.set(1)
    APP_REQUESTS.labels(endpoint="/health", status="200").inc()
    return jsonify({"status": "healthy"}), 200


@app.route("/simulate-error", methods=["GET", "POST"])
def simulate_error():
    """Flip the app into unhealthy state (returns 500/503 until restarted)."""
    global is_healthy
    is_healthy = False
    APP_UP.set(0)
    print("[FAULT] Simulated service failure triggered! /health will now return 503.")
    return jsonify({"message": "Fault mode enabled: /health now returns 503"}), 200


@app.route("/simulate-crash", methods=["GET", "POST"])
def simulate_crash():
    """Force-exit the process with code 1 to simulate a real container crash."""
    print("[FAULT] Simulated hard crash triggered! Exiting with code 1.")
    os._exit(1)


@app.route("/metrics")
def metrics():
    """Expose Prometheus metrics."""
    APP_UP.set(1 if is_healthy else 0)
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    print(f"Starting order-api on port {port}...")
    app.run(host="0.0.0.0", port=port)
