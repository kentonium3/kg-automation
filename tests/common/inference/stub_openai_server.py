"""Loopback OpenAI-compatible stub server for adapter tests (real HTTP)."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MARKER = "CONTENT-MARKER-c07e"


class StubState:
    """Mode plus recorded requests. Modes: ok, fenced, non_json, reject_rf,
    error500, slow, no_choices."""

    def __init__(self) -> None:
        self.mode = "ok"
        self.requests: list[dict[str, Any]] = []
        self.sleep_seconds = 2.0
        self.scalar_text = "true"


def _make_handler(state: StubState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:  # silence stderr
            pass

        def _send(self, status: int, payload: dict) -> None:
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            state.requests.append(
                {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body}
            )
            usage = {"prompt_tokens": 11, "completion_tokens": 7}

            def reply(content: str) -> None:
                self._send(200, {"choices": [{"message": {"content": content}}], "usage": usage})

            mode = state.mode
            if mode == "ok":
                reply('{"answer": "yes"}')
            elif mode == "fenced":
                reply('```json\n{"answer": "yes"}\n```')
            elif mode == "non_json":
                reply("not json at all " + MARKER)
            elif mode == "no_choices":
                self._send(200, {"choices": []})
            elif mode == "scalar":
                reply(state.scalar_text)
            elif mode in ("reject_rf", "slow_reject_rf"):
                if mode == "slow_reject_rf":
                    time.sleep(state.sleep_seconds)
                if "response_format" in body:
                    self._send(400, {"error": {"message": "unsupported response_format " + MARKER}})
                else:
                    reply('{"answer": "yes"}')
            elif mode == "error500":
                self._send(500, {"error": {"message": "boom " + MARKER}})
            elif mode == "slow":
                time.sleep(state.sleep_seconds)
                reply('{"answer": "yes"}')
            else:
                self._send(500, {})

    return Handler


class StubServer:
    def __init__(self) -> None:
        self.state = StubState()
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(self.state))
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def start(self) -> "StubServer":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)
