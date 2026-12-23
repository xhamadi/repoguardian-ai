"""A local stand-in for an Ollama server, used ONLY by tests.

It implements the endpoints RepoGuardian uses (GET /api/tags, GET /api/ps, POST /api/chat)
in the shape Ollama documents. It is NOT a real Ollama: tests prove RepoGuardian
behaves correctly against this shape, not that a real server matches it.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class StubOllama:
    def __init__(
        self,
        models=("qwen2.5-coder:1.5b",),
        reply="{}",
        delay=0.0,
        chat_status=200,
        chat_raw=None,
        tags_raw=None,
        redirect=False,
        loaded=(),
    ):
        self.models = list(models)
        self.reply = reply  # str, or callable(request_body) -> str
        self.delay = delay
        self.chat_status = chat_status
        self.chat_raw = chat_raw
        self.tags_raw = tags_raw
        self.redirect = redirect
        self.loaded = list(loaded)
        self.requests: list[tuple[str, str, dict | None]] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, payload: bytes):
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the client gave up (timeout test)

            def do_GET(self):
                stub.requests.append(("GET", self.path, None))
                if self.path == "/api/ps":
                    return self._send(200, json.dumps({"models": [{"name": m} for m in stub.loaded]}).encode())
                if self.path != "/api/tags":
                    return self._send(404, b"{}")
                if stub.tags_raw is not None:
                    return self._send(200, stub.tags_raw)
                self._send(200, json.dumps({"models": [{"name": m} for m in stub.models]}).encode())

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                stub.requests.append(("POST", self.path, body))
                if stub.delay:
                    time.sleep(stub.delay)
                if self.path != "/api/chat":
                    return self._send(404, b"{}")
                if stub.redirect:
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:1/")
                    self.end_headers()
                    return None
                if stub.chat_status != 200:
                    return self._send(stub.chat_status, b'{"error": "model not found"}')
                if stub.chat_raw is not None:
                    return self._send(200, stub.chat_raw)
                content = stub.reply(body) if callable(stub.reply) else stub.reply
                return self._send(200, json.dumps({"message": {"role": "assistant", "content": content}, "done": True}).encode())

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        # A short poll interval makes shutdown() return promptly (the default is 0.5 s per test).
        self._thread = threading.Thread(target=lambda: self._server.serve_forever(poll_interval=0.01), daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    @property
    def chat_requests(self) -> list[dict]:
        return [body for method, path, body in self.requests if method == "POST" and path == "/api/chat"]

    def __enter__(self) -> StubOllama:
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._server.shutdown()
        self._server.server_close()
