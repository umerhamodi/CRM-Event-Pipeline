"""Dependency-free interactive CRM event console. Synthetic demo only."""
import argparse
import csv
import io
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from urllib.parse import parse_qs, urlsplit

from pipeline import SCHEMA, STAGES, ingest, report

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/dashboard.js": ("dashboard.js", "text/javascript; charset=utf-8"),
}
BATCHES = {"seed": ("batch_1.csv",), "increment": ("batch_2.csv",), "replay": ("batch_1.csv", "batch_2.csv")}

class Console:
    def __init__(self, preload=True):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.lock = RLock()
        self.runs = []
        if preload:
            self.apply("replay", description="Load demo workspace")

    def apply(self, action, description=None):
        if action not in {*BATCHES, "reset"}:
            raise ValueError("Unknown batch operation.")
        with self.lock:
            if action == "reset":
                with self.db:
                    self.db.execute("DELETE FROM events")
                    self.db.execute("DELETE FROM quarantine")
                self.runs.clear()
            else:
                stats = dict(read=0, inserted=0, duplicate=0, late=0, rejected=0)
                for name in BATCHES[action]:
                    ingest(self.db, ROOT / "fixtures" / name, stats)
                self.runs.append({"name": description or {"seed":"Load batch A", "increment":"Load batch B", "replay":"Replay A and B"}[action], **stats})
                self.runs[:] = self.runs[-20:]
            return self.snapshot()

    def snapshot(self, stage="all"):
        if stage != "all" and stage not in STAGES:
            raise ValueError("Choose a valid deal stage.")
        with self.lock:
            where, args = ("", ()) if stage == "all" else (" WHERE stage = ?", (stage,))
            deals = self.db.execute(
                "SELECT deal_id,event_time,stage,amount_cents FROM current_deals" + where + " ORDER BY event_time DESC, deal_id", args
            ).fetchall()
            reasons = self.db.execute("SELECT reason,COUNT(*) FROM quarantine GROUP BY reason ORDER BY COUNT(*) DESC,reason").fetchall()
            return {
                "metrics": report(self.db),
                "deals": [dict(zip(("deal_id","event_time","stage","amount_cents"), deal)) for deal in deals],
                "reasons": [{"reason":reason,"count":count} for reason,count in reasons],
                "runs": list(reversed(self.runs)),
            }

    def export(self, stage="all"):
        stream = io.StringIO(newline="")
        keys = ("deal_id","event_time","stage","amount_cents")
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        for deal in self.snapshot(stage)["deals"]:
            row = dict(deal)
            # A CSV renderer should not evaluate values from external identifiers.
            if row["deal_id"].startswith(("-", "+", "=", "@")):
                row["deal_id"] = "'" + row["deal_id"]
            writer.writerow(row)
        return stream.getvalue().encode("utf-8")

def make_server(host="127.0.0.1", port=8000, preload=True):
    console = Console(preload)
    class Handler(BaseHTTPRequestHandler):
        def write(self, status, data, mime, disposition=None):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            if disposition:
                self.send_header("Content-Disposition", disposition)
            self.end_headers()
            self.wfile.write(data)

        def send_json(self, status, data):
            self.write(status, json.dumps(data).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            path = urlsplit(self.path)
            try:
                if path.path in ASSETS:
                    filename, mime = ASSETS[path.path]
                    self.write(200, (ROOT/"web"/filename).read_bytes(), mime)
                elif path.path == "/api/health":
                    self.send_json(200, {"status":"ok"})
                elif path.path in ("/api/dashboard","/api/export"):
                    stage = parse_qs(path.query).get("stage", ["all"])[0]
                    if path.path.endswith("dashboard"):
                        self.send_json(200, console.snapshot(stage))
                    else:
                        self.write(200, console.export(stage), "text/csv; charset=utf-8", 'attachment; filename="crm-current-deals.csv"')
                else:
                    self.send_json(404, {"error":"Not found."})
            except ValueError as exc:
                self.send_json(400, {"error":str(exc)})

        def do_POST(self):
            if urlsplit(self.path).path != "/api/batches":
                self.send_json(404, {"error":"Not found."})
                return
            try:
                length = int(self.headers.get("Content-Length",0))
                if not 0 < length < 1024:
                    raise ValueError("Invalid batch request size.")
                if self.headers.get_content_type() != "application/json":
                    self.send_json(415, {"error":"Send application/json."})
                    return
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload,dict) or not isinstance(payload.get("action"),str):
                    raise ValueError("Supply a batch action.")
                self.send_json(200, console.apply(payload["action"]))
            except (ValueError, UnicodeDecodeError) as exc:
                self.send_json(400, {"error":str(exc)})

        def log_message(self, *_):
            pass
    return ThreadingHTTPServer((host,port),Handler), console

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",default="0.0.0.0")
    parser.add_argument("--port",default=8000,type=int)
    args = parser.parse_args()
    server, console = make_server(args.host,args.port)
    print(f"CRM Event Console listening on http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        console.db.close()

if __name__ == "__main__":
    main()
