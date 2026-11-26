"""Static file server for site/. Usage: python3 scripts/serve.py [port]

Binds to 127.0.0.1. `tailscale serve --bg <port>` exposes it on the tailnet.
The stock `python3 -m http.server` has a listen backlog of 5, which drops
connections when a browser loads the page's ~180 images through the proxy.
"""

import functools
import http.server
import pathlib
import sys

SITE = pathlib.Path(__file__).resolve().parent.parent / "site"


class Server(http.server.ThreadingHTTPServer):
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


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8417
handler = functools.partial(Handler, directory=str(SITE))
with Server(("127.0.0.1", port), handler) as server:
    print(f"serving {SITE} on http://127.0.0.1:{port}", flush=True)
    server.serve_forever()
