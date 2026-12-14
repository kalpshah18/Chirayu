"""`make demo` (PLAN §5 D1): build the dashboard if needed, start the API on :8000, open the browser.

Runs offline: the dashboard bundles its font, the API serves web/dist and artifacts/, and the
live replay reads demo/replay_window.json + demo/replay_minutes.parquet (committed).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

from tools.artifacts import ROOT


def build_web(force: bool = False) -> None:
    web = ROOT / "web"
    if (web / "dist" / "index.html").exists() and not force:
        return
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        raise SystemExit("npm not found: install Node.js 20+ to build the dashboard (web/)")
    if not (web / "node_modules").exists():
        subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=web, check=True)
    subprocess.run([npm, "run", "build"], cwd=web, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args()
    build_web(a.rebuild)
    url = f"http://127.0.0.1:{a.port}/"
    if not a.no_browser:
        threading.Thread(target=lambda: (time.sleep(2.0), webbrowser.open(url)), daemon=True).start()
    print(f"Chirayu demo on {url}  (keys: 1-4 screens, i inject, r reset, f full screen; Ctrl+C to stop)")
    return subprocess.call([sys.executable, "-m", "uvicorn", "api.main:app", "--port", str(a.port)], cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
