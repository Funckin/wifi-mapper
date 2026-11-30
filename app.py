"""Flask web server that runs on the Pi: takes readings and serves the floor plan page."""

import os
import subprocess
import sys
import time
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory

import db

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
RSSI_READER = BASE_DIR / "rssi_reader"  # compiled from rssi_reader.c
WLAN_INTERFACE = os.environ.get("WLAN_INTERFACE", "wlan0")
ANALYSIS_SCRIPT = BASE_DIR / "analysis.py"
ANALYSIS_OUTPUT = BASE_DIR / "analysis_output"

db.init_db()

MAX_ROOM_LENGTH = 50


def read_rssi():
    """Run the compiled C helper and return (rssi_dbm, error_message)."""
    if not RSSI_READER.exists():
        return None, (
            f"{RSSI_READER.name} not found — run 'make' in the project folder first"
        )

    try:
        result = subprocess.run(
            [str(RSSI_READER), WLAN_INTERFACE],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.TimeoutExpired:
        return None, "iw command timed out"

    if result.returncode != 0:
        return None, result.stderr.strip() or "unknown error running rssi_reader"

    try:
        return int(result.stdout.strip()), None
    except ValueError:
        return None, "could not parse rssi_reader output"


def is_fraction(value):
    # bool is a subclass of int, so rule it out explicitly
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and 0 <= value <= 1
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/measure", methods=["POST"])
def measure():
    payload = request.get_json(force=True, silent=True) or {}
    x, y = payload.get("x"), payload.get("y")

    if not (is_fraction(x) and is_fraction(y)):
        return jsonify({"error": "x and y must be numbers between 0 and 1"}), 400

    room = payload.get("room")
    if room is not None and not isinstance(room, str):
        return jsonify({"error": "room must be text"}), 400
    room = (room or "").strip() or None
    if room and len(room) > MAX_ROOM_LENGTH:
        return jsonify({"error": f"room name is longer than {MAX_ROOM_LENGTH} characters"}), 400

    rssi, error = read_rssi()
    if error:
        return jsonify({"error": error}), 500

    return jsonify(db.add_measurement(x, y, rssi, room))


@app.route("/api/data")
def data():
    return jsonify(db.all_measurements())


@app.route("/api/reset", methods=["POST"])
def reset():
    db.clear_measurements()
    return jsonify({"status": "cleared"})


@app.route("/api/analyze", methods=["POST"])
def analyze():
    # Separate process so the web app doesn't need numpy/scipy/matplotlib
    # just to take measurements.
    try:
        result = subprocess.run(
            [sys.executable, str(ANALYSIS_SCRIPT)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            timeout=120,  # importing scipy can be slow on a Pi
            cwd=BASE_DIR,
        )
    except subprocess.TimeoutExpired:
        return jsonify({"error": "analysis timed out"}), 500

    if result.returncode != 0:
        output = (result.stderr or result.stdout).strip()
        if "ModuleNotFoundError" in output:
            output = (
                "analysis dependencies missing — run "
                "'pip install -r requirements-analysis.txt' on the Pi"
            )
        return jsonify({"error": output or "analysis failed"}), 500

    # Cache-buster so the browser doesn't show the previous images
    stamp = int(time.time())
    return jsonify({
        "summary": result.stdout.strip(),
        "heatmap": f"/analysis/heatmap.png?t={stamp}",
        "histogram": f"/analysis/histogram.png?t={stamp}",
    })


@app.route("/analysis/<path:filename>")
def analysis_image(filename):
    return send_from_directory(ANALYSIS_OUTPUT, filename)


if __name__ == "__main__":
    # 0.0.0.0 so a phone on the same network can reach it. Debug stays off by
    # default: its interactive debugger lets anyone on the network run code.
    app.run(host="0.0.0.0", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
