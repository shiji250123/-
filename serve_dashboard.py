"""Serve the dashboard and relay public futures rankings on loopback."""
from datetime import datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import importlib.util
import json
import subprocess
import sys
import re
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
PAGE = ROOT / "RB2705席位回放.html"
UPSTREAM = "https://www.shfe.com.cn/data/tradedata/future/dailydata/"
LIMIT = 8 * 1024 * 1024
LOCAL_DEPENDENCIES = ROOT / ".market-deps"
if LOCAL_DEPENDENCIES.is_dir():
    sys.path.insert(0, str(LOCAL_DEPENDENCIES))


@lru_cache(maxsize=320)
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



EXCHANGES = {"shfe", "ine", "dce", "czce", "cffex", "gfex"}
FIELDS = {
    "rank": "RANK",
    "vol_party_name": "PARTICIPANTABBR1", "vol": "CJ1", "vol_chg": "CJ1_CHG",
    "long_party_name": "PARTICIPANTABBR2", "long_open_interest": "CJ2", "long_open_interest_chg": "CJ2_CHG",
    "short_party_name": "PARTICIPANTABBR3", "short_open_interest": "CJ3", "short_open_interest_chg": "CJ3_CHG",
}


def worker(exchange, contract, day):
    # Keep library output away from the JSON response.
    from contextlib import redirect_stdout
    product = re.fullmatch(r"([A-Z]{1,3})[0-9]{4}", contract)[1]
    with redirect_stdout(sys.stderr):
        import akshare as ak
        if exchange == "czce":
            data = ak.futures_rank_table_czce(date=day)
        elif exchange == "dce":
            data = ak.futures_rank_table_dce(date=day, symbols=product)
            if data.empty:
                data = ak.futures_position_rank_dce(date=day, symbols=product)
        elif exchange == "cffex":
            data = ak.futures_rank_table_cffex(date=day, symbols=product)
        elif exchange == "gfex":
            data = ak.futures_position_rank_gfex(date=day, symbols=product)
        else:
            raise ValueError("Unknown exchange")
    if data.empty:
        raise OSError("Provider did not return rankings")
    accepted = {contract}
    if exchange == "czce":
        accepted.add(product + contract[-3:])
    mask = data["symbol"].astype(str).str.strip().str.upper().isin(accepted)
    table = data.loc[mask].reindex(columns=list(FIELDS)).rename(columns=FIELDS)
    rows = json.loads(table.to_json(orient="records", force_ascii=False))
    for row in rows:
        row["INSTRUMENTID"] = contract
    sys.stdout.buffer.write(json.dumps({"exchange": exchange, "o_cursor": rows}).encode())


@lru_cache(maxsize=320)
def other_ranking(exchange, contract, day):
    if importlib.util.find_spec("akshare") is None:
        raise ModuleNotFoundError("AKShare not installed")
    result = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--fetch", exchange, contract, day],
        capture_output=True, timeout=18, check=True,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    json.loads(result.stdout)
    return result.stdout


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
        route = re.fullmatch(r"/api/rank/([a-z]+)/([A-Z]{1,3}\d{2}(?:0[1-9]|1[0-2]))/(\d{8})", self.path)
        if not route or route[1] not in EXCHANGES:
            self.send_body(404, b"Not found")
            return
        exchange, contract, day = route.groups()
        try:
            datetime.strptime(day, "%Y%m%d")
        except ValueError:
            self.send_body(400, b"Invalid date")
            return
        try:
            payload = ranking(day) if exchange in {"shfe", "ine"} else other_ranking(exchange, contract, day)
        except urllib.error.HTTPError as error:
            status = 404 if error.code == 404 else 502
            self.send_body(status, b"SHFE did not return a ranking")
        except ModuleNotFoundError:
            self.send_body(503, b"AKShare is not installed")
        except (OSError, ValueError, subprocess.SubprocessError):
            self.send_body(502, b"Exchange ranking unavailable")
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
    if len(sys.argv) == 5 and sys.argv[1] == "--fetch":
        worker(*sys.argv[2:])
    else:
        main()
