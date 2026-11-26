"""Serves site/ and the games API on 127.0.0.1. Usage: python3 scripts/serve.py [port]

`tailscale serve --bg <port>` exposes it on the tailnet, which is the only
access control: anyone on the tailnet can change the list.

  GET    /api/games          every game, my list and the inspiration set
  PUT    /api/list/<slug>    body {"state": "next"}: put on my list, or change state
  DELETE /api/list/<slug>    take off my list

PUT and DELETE answer with the same body as GET /api/games.
"""

import functools
import http.server
import json
import sys

import db


class Server(http.server.ThreadingHTTPServer):
    # The stock backlog of 5 drops connections when a browser loads the
    # page's ~180 images through the tailscale proxy at once.
    request_queue_size = 256
    daemon_threads = True


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def end_headers(self):
        cache = "public, max-age=86400" if self.path.endswith(".jpg") else "no-cache"
        self.send_header("Cache-Control", cache)
        super().end_headers()

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/api/games":
            return self.api(lambda conn: None)
        if self.path.startswith("/api/"):
            return self.send_json(404, {"error": "not found"})
        super().do_GET()

    def do_PUT(self):
        slug = self.list_slug()
        if slug:
            body = self.read_json()
            self.api(lambda conn: db.set_state(conn, slug, body.get("state")))

    def do_DELETE(self):
        slug = self.list_slug()
        if slug:
            self.api(lambda conn: db.remove_from_list(conn, slug))

    def list_slug(self):
        prefix = "/api/list/"
        if self.path.startswith(prefix) and "/" not in self.path[len(prefix):]:
            return self.path[len(prefix):]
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


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8417
handler = functools.partial(Handler, directory=str(db.ROOT / "site"))
with Server(("127.0.0.1", port), handler) as server:
    print(f"serving {db.ROOT / 'site'} on http://127.0.0.1:{port}", flush=True)
    server.serve_forever()
