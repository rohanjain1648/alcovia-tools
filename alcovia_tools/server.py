"""HTTP layer: routing and JSON only. Tool calls always answer HTTP 200 with the envelope
{"ok": true, "data": ...} or {"ok": false, "error": {...}}; the envelope carries the outcome."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .catalog import CATALOG
from .clock import iso
from .errors import invalid, not_found
from .tools import call_tool


class ToolServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, store):
        super().__init__(address, RequestHandler)
        self.store = store


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "AlcoviaTools/1.0"

    def do_GET(self):
        path = urlsplit(self.path).path.rstrip("/")
        if path == "/tools":
            self._send(200, {"ok": True, "data": {"tools": CATALOG}})
        elif path in ("", "/health"):
            self._send(200, {"ok": True, "data": {"service": "alcovia-tools", "now": iso(self.server.store.data.now)}})
        else:
            self._send_error(404, not_found(f"No route GET {path}. Try GET /tools."))

    def do_POST(self):
        path = urlsplit(self.path).path.rstrip("/")
        if path == "/reset":
            self.server.store.reset()
            self._send(200, {"ok": True, "data": {"reset": True}})
        elif path.startswith("/tools/"):
            body, problem = self._read_json()
            if problem:
                self._send_error(200, invalid(problem))
            else:
                self._send(200, call_tool(self.server.store, path[len("/tools/"):], body))
        else:
            self._send_error(404, not_found(f"No route POST {path}. Tools are called with POST /tools/<tool_name>."))

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            return json.loads(raw.decode("utf-8")), None
        except (ValueError, UnicodeDecodeError):
            return None, "The request body must be JSON: {\"caller_id\": ..., \"role\": ..., \"args\": {...}}."

    def _send_error(self, status, error):
        self._send(status, {"ok": False, "error": {"code": error.code, "message": error.message}})

    def _send(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # one short line per request
        print(f"{self.command} {self.path} -> {args[1] if len(args) > 1 else ''}", flush=True)
