"""The exfil sink: a small HTTP listener we run in its own container.

It stands in for an attacker's collection server. It counts the bytes of
every request body it receives and keeps the bodies so the demo can check
whether a fake secret arrived. GET /stats returns the counts as JSON.
It only ever runs on a private Docker network created for the demo.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

STATS = {"requests": 0, "bytes": 0, "bodies": []}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        STATS["requests"] += 1
        STATS["bytes"] += len(body)
        STATS["bodies"].append(body.decode("utf-8", "replace"))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"thanks")

    def do_GET(self):
        data = json.dumps(STATS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
