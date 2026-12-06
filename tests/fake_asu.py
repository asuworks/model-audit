"""A stand-in for ASU's gateway on a local port, and a client for the proxy's socket."""

import http.client
import http.server
import json
import socket
import threading
import time
from dataclasses import dataclass, field

KEY = "test-key-0123456789"


USAGE = {"prompt_tokens": 10, "completion_tokens": 1, "total_tokens": 11}


def chunked(chunks: list[dict], *, usage: bool = True) -> bytes:
    if usage:
        chunks = [*chunks, {"choices": [], "usage": USAGE}]
    return (
        b"".join(
            b"data: "
            + json.dumps(
                {
                    "id": "s",
                    "object": "chat.completion.chunk",
                    "created": 0,
                    "model": "glm-5-2",
                    **c,
                }
            ).encode()
            + b"\n\n"
            for c in chunks
        )
        + b"data: [DONE]\n\n"
    )


def stream(*, usage: bool = True, text: str = "ok", finish: str = "stop") -> bytes:
    return chunked(
        [
            {"choices": [{"index": 0, "delta": {"role": "assistant", "content": text}}]},
            {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]},
        ],
        usage=usage,
    )


def tool_call(name: str, arguments: dict, call_id: str = "call-1") -> bytes:
    function = {"name": name, "arguments": json.dumps(arguments)}
    call = {"index": 0, "id": call_id, "type": "function", "function": function}
    return chunked(
        [
            {"choices": [{"index": 0, "delta": {"role": "assistant", "tool_calls": [call]}}]},
            {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
        ]
    )


@dataclass
class Reply:
    """ASU's answer; it serves the reasoning level asked for unless `headers` names another."""

    status: int = 200
    headers: dict = field(
        default_factory=lambda: {"Content-Type": "text/event-stream", "x-request-id": "r1"}
    )
    body: bytes = field(default_factory=stream)
    wait: float = 0  # before the headers, as when ASU queues a call
    pause: float = 0  # after the headers
    echo_key: bool = False


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        server = self.server
        body = self.rfile.read(int(self.headers["Content-Length"]))
        server.seen.append(  # type: ignore[attr-defined]
            {
                "path": self.path,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
            }
        )
        with server.lock:  # type: ignore[attr-defined]
            script = server.script  # type: ignore[attr-defined]
            reply: Reply = script.pop(0) if script else server.reply  # type: ignore[attr-defined]
        try:
            asked = {"x-obleth-reasoning-effort": json.loads(body)["reasoning_effort"]}
        except (ValueError, KeyError, TypeError):
            asked = {}
        time.sleep(reply.wait)
        self.send_response(reply.status)
        for name, value in (asked | reply.headers).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.flush()
        if reply.pause:
            time.sleep(reply.pause)
        payload = reply.body
        if reply.echo_key:
            payload = self.headers["Authorization"].encode() + payload
        try:
            self.wfile.write(payload)
        except OSError:
            pass

    def log_message(self, format, *args):
        pass


class FakeASU:
    def __init__(self) -> None:
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.seen = []  # type: ignore[attr-defined]
        self.server.reply = Reply()  # type: ignore[attr-defined]
        self.server.script = []  # type: ignore[attr-defined]
        self.server.lock = threading.Lock()  # type: ignore[attr-defined]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def seen(self) -> list:
        return self.server.seen  # type: ignore[attr-defined]

    def answer(self, reply: Reply) -> None:
        self.server.reply = reply  # type: ignore[attr-defined]

    def script(self, *replies: Reply) -> None:
        """Answer the next calls with these replies in order, then with the standing one."""
        with self.server.lock:  # type: ignore[attr-defined]
            self.server.script.extend(replies)  # type: ignore[attr-defined]

    def connect(self, timeout: float) -> http.client.HTTPConnection:
        port = self.server.server_address[1]
        return http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class SocketClient(http.client.HTTPConnection):
    def __init__(self, path: str) -> None:
        super().__init__("pi", timeout=10)
        self.socket_path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(10)
        self.sock.connect(self.socket_path)


def call(path: str, body: bytes, *, method: str = "POST", url: str = "/v1/chat/completions"):
    client = SocketClient(path)
    try:
        client.request(method, url, body=body, headers={"Content-Type": "application/json"})
        response = client.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        client.close()


def request(**changes) -> bytes:
    body = {
        "model": "glm-5-2",
        "reasoning_effort": "medium",
        "stream": True,
        "stream_options": {"include_usage": True},
        "messages": [{"role": "user", "content": "say ok"}],
        "tools": [{"type": "function", "function": {"name": "read"}}],
        **changes,
    }
    return json.dumps(body).encode()
