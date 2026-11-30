"""One-command launcher: installs packages, builds rssi_reader, starts the server."""

import importlib.util
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RSSI_SOURCE = BASE_DIR / "rssi_reader.c"
RSSI_READER = BASE_DIR / "rssi_reader"
WLAN_INTERFACE = os.environ.get("WLAN_INTERFACE", "wlan0")
PORT = 5000


def install_packages():
    missing = [m for m in ("flask", "numpy", "scipy", "matplotlib")
               if importlib.util.find_spec(m) is None]
    if not missing:
        return

    print(f"Installing missing Python packages: {', '.join(missing)}")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install",
         "-r", str(BASE_DIR / "requirements.txt"),
         "-r", str(BASE_DIR / "requirements-analysis.txt")],
    )
    if result.returncode != 0:
        # Raspberry Pi OS blocks pip outside a virtual environment
        sys.exit(
            "Could not install the packages. Create a virtual environment first:\n"
            "  python3 -m venv venv\n"
            "  source venv/bin/activate\n"
            "  python3 run.py"
        )


def build_rssi_reader():
    if RSSI_READER.exists() and RSSI_READER.stat().st_mtime >= RSSI_SOURCE.stat().st_mtime:
        return

    print("Building rssi_reader...")
    if shutil.which("make"):
        command = ["make"]
    elif shutil.which("gcc"):
        command = ["gcc", "-O2", "-Wall", "-Wextra", "-o", "rssi_reader", "rssi_reader.c"]
    else:
        sys.exit("No C compiler found. Install one with: sudo apt install build-essential")

    if subprocess.run(command, cwd=BASE_DIR).returncode != 0:
        sys.exit("Building rssi_reader failed, see the error above.")


# Take one test reading so problems show up now instead of on the phone
def check_reading():
    if shutil.which("iw") is None:
        print("Warning: 'iw' is not installed, readings will fail. Install it with: sudo apt install iw")
        return

    result = subprocess.run(
        [str(RSSI_READER), WLAN_INTERFACE], capture_output=True, text=True, timeout=5
    )
    if result.returncode == 0:
        print(f"Test reading on {WLAN_INTERFACE}: {result.stdout.strip()} dBm")
    else:
        print(f"Warning: test reading failed: {result.stderr.strip()}")
        print("If your adapter isn't wlan0, start with: WLAN_INTERFACE=wlan1 python3 run.py")


def local_ip():
    # Connecting a UDP socket sends nothing, it just picks the outgoing interface
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "<pi-ip>"


def main():
    install_packages()
    build_rssi_reader()
    check_reading()

    from app import app  # imported here so Flask is installed by now

    print(f"\nReady! Open http://{local_ip()}:{PORT} on your phone (same WiFi network).")
    print("Press Ctrl+C to stop.\n")
    # Debug off by default, see app.py
    app.run(host="0.0.0.0", port=PORT, debug=os.environ.get("FLASK_DEBUG") == "1")


if __name__ == "__main__":
    main()
