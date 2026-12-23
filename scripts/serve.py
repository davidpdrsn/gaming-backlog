"""Serves site/, the images in db.IMG_DIR at /img/ and the games API on
127.0.0.1. Usage: python3 scripts/serve.py [port]. The port defaults to $PORT,
then 8417.

The tailnet site "games" exposes it on the tailnet, which is the only access
control: anyone on the tailnet can change the list.

  GET    /api/games          every game, my list and the inspiration set
  PUT    /api/list/<slug>    body {"state": "next"}: put on my list, or change state
                             body {"endedOn": "2026-12-23"}: when I finished or dropped it
                             body {"restore": {...}}: its `list` from an earlier answer, to undo
  DELETE /api/list/<slug>    take off my list
  PUT    /api/next-order     body {"slugs": [...]}: order the games in Up next
  PUT    /api/not-interested/<slug>   hide an inspiration game
  DELETE /api/not-interested/<slug>   show it again

PUT and DELETE answer with the same body as GET /api/games.
"""

import hashlib
import http.server
import json
import os
import sys

import db


class Server(http.server.ThreadingHTTPServer):
    # The stock backlog of 5 drops connections when a browser loads the
    # page's ~180 images through the tailscale proxy at once.
    request_queue_size = 256
    daemon_threads = True


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    etag = None

    def end_headers(self):
        cache = "public, max-age=86400" if self.path.endswith(".jpg") else "no-cache"
        self.send_header("Cache-Control", cache)
        if self.etag:
            self.send_header("ETag", self.etag)
        super().end_headers()

    def send_head(self):
        # The files of site/ come from the Nix store, where every file is
        # dated 1970, so the stock If-Modified-Since check answers 304 to
        # every browser that has an older version. Revalidate them by content.
        if self.path.startswith("/img/"):
            return super().send_head()
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if os.path.isfile(path):
            with open(path, "rb") as f:
                self.etag = '"' + hashlib.sha1(f.read()).hexdigest()[:16] + '"'
            if self.etag in self.headers.get("If-None-Match", ""):
                self.send_response(304)
                self.end_headers()
                return None
        del self.headers["If-Modified-Since"]
        return super().send_head()

    def parse_request(self):
        # A keep-alive connection reuses the handler, so start every request afresh.
        self.etag = None
        return super().parse_request()

    def log_message(self, format, *args):
        pass

    def translate_path(self, path):
        # A keep-alive connection reuses the handler, so set it every time.
        self.directory = str(db.DATA_DIR if path.startswith("/img/") else SITE_DIR)
        return super().translate_path(path)

    def do_GET(self):
        if self.path == "/api/games":
            return self.api(lambda conn: None)
        if self.path.startswith("/api/"):
            return self.send_json(404, {"error": "not found"})
        super().do_GET()

    def do_PUT(self):
        # Read the body first, so that a 404 leaves none of it on the connection.
        body = self.read_json()
        if self.path == "/api/next-order":
            return self.api(lambda conn: db.order_next(conn, body.get("slugs", [])))
        match self.route():
            case ("list", slug) if "restore" in body:
                self.api(lambda conn: db.restore_entry(conn, slug, body["restore"]))
            case ("list", slug) if "endedOn" in body:
                self.api(lambda conn: db.set_ended_on(conn, slug, body["endedOn"]))
            case ("list", slug):
                self.api(lambda conn: db.set_state(conn, slug, body.get("state")))
            case ("not-interested", slug):
                self.api(lambda conn: db.set_not_interested(conn, slug, True))

    def do_DELETE(self):
        match self.route():
            case ("list", slug):
                self.api(lambda conn: db.remove_from_list(conn, slug))
            case ("not-interested", slug):
                self.api(lambda conn: db.set_not_interested(conn, slug, False))

    def route(self):
        """("list" or "not-interested", slug) for /api/<kind>/<slug>, or None after a 404."""
        parts = self.path.split("/")
        if len(parts) == 4 and parts[:2] == ["", "api"] and parts[2] in ("list", "not-interested") and parts[3]:
            return parts[2], parts[3]
        self.send_json(404, {"error": "not found"})
        return None

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return {}

    def api(self, change):
        conn = db.connect()
        try:
            change(conn)
            self.send_json(200, db.snapshot(conn))
        except db.NotFound as e:
            self.send_json(404, {"error": f"no game {e}"})
        except ValueError as e:
            self.send_json(400, {"error": str(e)})
        finally:
            conn.close()

    def send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


SITE_DIR = db.ROOT / "site"
port = int(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PORT") or 8417)
with Server(("127.0.0.1", port), Handler) as server:
    print(f"serving {SITE_DIR} and {db.DATA_DIR} on http://127.0.0.1:{port}", flush=True)
    server.serve_forever()
