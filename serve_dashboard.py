"""Serve the dashboard and relay public SHFE ranking files on loopback."""
from datetime import datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import re
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
PAGE = ROOT / "RB2705席位回放.html"
UPSTREAM = "https://www.shfe.com.cn/data/tradedata/future/dailydata/"
LIMIT = 8 * 1024 * 1024


@lru_cache(maxsize=60)
def ranking(day):
    request = urllib.request.Request(
        f"{UPSTREAM}pm{day}.dat",
        headers={
            "Accept": "application/json, */*",
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://www.shfe.com.cn/",
        },
    )
    with urllib.request.urlopen(request, timeout=7) as response:
        payload = response.read(LIMIT + 1)
    if len(payload) > LIMIT:
        raise ValueError("Ranking exceeds size limit")
    data = json.loads(payload)
    if not isinstance(data, dict) or not isinstance(
        data.get("o_cursor", data.get("o_curinstrument")), list
    ):
        raise ValueError("Unexpected ranking format")
    return payload


class DashboardHandler(BaseHTTPRequestHandler):
    def send_body(self, status, body, content_type="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_body(403, b"Local dashboard only")
            return
        if self.path == "/":
            self.send_body(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            return
        route = re.fullmatch(r"/api/rank/(\d{8})", self.path)
        if not route:
            self.send_body(404, b"Not found")
            return
        day = route[1]
        try:
            datetime.strptime(day, "%Y%m%d")
        except ValueError:
            self.send_body(400, b"Invalid date")
            return
        try:
            payload = ranking(day)
        except urllib.error.HTTPError as error:
            status = 404 if error.code == 404 else 502
            self.send_body(status, b"SHFE did not return a ranking")
        except (OSError, ValueError):
            self.send_body(502, b"SHFE ranking unavailable")
        else:
            self.send_body(200, payload, "application/json")


def main():
    with ThreadingHTTPServer(("127.0.0.1", 8765), DashboardHandler) as server:
        address = f"http://127.0.0.1:{server.server_port}/"
        print(f"Dashboard: {address}", flush=True)
        webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
