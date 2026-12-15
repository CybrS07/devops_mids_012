"""Local test-report receiver.

Receives the CI test report over HTTP and saves it as testreport.json
(latest run) in the project root, plus a copy in reports/ for history.

Start (from the project root):
    uv run python backend/reciever.py
"""
import json
import os
from pathlib import Path

from flask import Flask, jsonify, request

ROOT = Path(__file__).resolve().parent.parent
REPORT_FILE = ROOT / "testreport.json"
HISTORY_DIR = ROOT / "reports"

# shortcut: fixed shared secret (repo is public, receiver only on LAN/Tailscale); env var overrides it
RECEIVER_SECRET = os.environ.get("RECEIVER_SECRET", "fa23-bai-012")
REQUIRED = ("repository", "branch", "commit_sha", "run_id", "timestamp", "summary", "tests")

app = Flask(__name__)


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/report")
def receive_report():
    if request.headers.get("Authorization") != f"Bearer {RECEIVER_SECRET}":
        return jsonify({"status": "error", "message": "Unauthorized"}), 401

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "No JSON payload received"}), 400
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        return jsonify({"status": "error", "message": f"Missing fields: {missing}"}), 400

    text = json.dumps(data, indent=4)
    REPORT_FILE.write_text(text, encoding="utf-8")
    HISTORY_DIR.mkdir(exist_ok=True)
    sha = str(data["commit_sha"])[:7]
    (HISTORY_DIR / f"run-{data['run_id']}-{sha}-{data['summary']['status']}.json").write_text(
        text, encoding="utf-8"
    )

    print(f"[{data['timestamp']}] {data['summary']['status'].upper()} "
          f"{data['summary']['passed']}/{data['summary']['total']} -> {REPORT_FILE}")
    return jsonify({"status": "success"}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)