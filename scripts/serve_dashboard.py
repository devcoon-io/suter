"""
Serve the dashboard locally.
Regenerates artifacts-index.json then starts a local HTTP server.

Usage:
    python3 scripts/serve_dashboard.py
    python3 scripts/serve_dashboard.py --port 8787
"""

import argparse
import http.server
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

sys.dont_write_bytecode = True

PROJECT_ROOT = Path(__file__).parent.parent


def regenerate_index():
    """Regenerate artifacts-index.json from docs/artifacts/."""
    js_script = PROJECT_ROOT / "docs" / "generate-artifacts-index.js"
    if not js_script.exists():
        print("Warning: generate-artifacts-index.js not found, skipping index regeneration")
        return
    try:
        result = subprocess.run(
            ["node", str(js_script)],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            print(result.stdout.strip())
        else:
            print(f"Warning: {result.stderr.strip()}")
    except FileNotFoundError:
        print("Warning: node not found, skipping index regeneration")


def serve(port):
    os.chdir(str(PROJECT_ROOT))

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass  # suppress request logs

    server = http.server.HTTPServer(("", port), QuietHandler)
    url = f"http://localhost:{port}/docs/"
    print(f"\nDashboard running at: {url}")
    print("Press Ctrl+C to stop.\n")
    webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
        print("\nServer stopped.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Serve the InsightRX test dashboard locally")
    parser.add_argument("--port", type=int, default=8787, help="Port to serve on (default: 8787)")
    parser.add_argument("--no-serve", action="store_true", help="Only sync artifacts and regenerate index, don't start server")
    args = parser.parse_args()

    regenerate_index()

    if not args.no_serve:
        serve(args.port)
