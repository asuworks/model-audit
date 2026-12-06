"""The only way to ASU: the host proxy, which adds the key and records every exchange exactly, and
a client for its socket."""

import hashlib
import http.client
import http.server
import json
import os
import shlex
import socket
import socketserver
import ssl
import threading
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from model_audit.common import now
from model_audit.config import Limits
from model_audit.containers import TOOLS

ASU_HOST = "openai.rc.asu.edu"
BASE_URL = f"https://{ASU_HOST}/v1"
PATH = "/v1/chat/completions"
RESPONSE_HEADERS = (
    "x-request-id",
    "x-obleth-reasoning-effort",
    "x-obleth-reasoning-effort-requested",
    "x-obleth-model-variant",
    "x-obleth-boons",
)
KEPT_HEADERS = (*RESPONSE_HEADERS, "content-type", "content-encoding")


def asu(timeout: float) -> http.client.HTTPConnection:
    return http.client.HTTPSConnection(
        ASU_HOST, 443, timeout=timeout, context=ssl.create_default_context()
    )


def credential(env_file: Path | None = None) -> str:
    """The ASU key, from the environment or a file of KEY=value lines; never written anywhere."""
    values = {}
    if env_file is not None and env_file.is_file():
        for line in env_file.read_text().splitlines():
            parts = shlex.split(line, comments=True)
            if parts and parts[0] == "export":
                parts = parts[1:]
            if not parts:
                continue
            if len(parts) != 1 or "=" not in parts[0]:
                raise ValueError("Credential file must contain KEY=value assignments")
            key, value = parts[0].split("=", 1)
            if key in {"ASU_RC_API_KEY", "ASU_RC_API_BASE_URL"}:
                values[key] = value
    base = os.environ.get("ASU_RC_API_BASE_URL", values.get("ASU_RC_API_BASE_URL", BASE_URL))
    if not isinstance(base, str) or base.rstrip("/") != BASE_URL:
        raise ValueError("Only the documented ASU endpoint is permitted")
    key = os.environ.get("ASU_RC_API_KEY", values.get("ASU_RC_API_KEY"))
    if not key or any(char.isspace() for char in key):
        raise ValueError(
            "No ASU_RC_API_KEY: copy .env.example to .env and set it, or set it in the environment"
        )
    return key


def usage_of(stream: bytes) -> dict | None:
    usage = None
    for line in stream.splitlines():
        if line.startswith(b"data: ") and line != b"data: [DONE]":
            try:
                chunk = json.loads(line[6:])
            except ValueError:
                continue
            if isinstance(chunk, dict) and chunk.get("usage"):
                usage = chunk["usage"]
    return usage


class Refused(Exception):
    pass


class Cut(Exception):
    """A call ended by a stop or a close."""


class Budget:
    """Calls and time shared by every proxy of one audit."""

    def __init__(self, limits: Limits) -> None:
        self.limits = limits
        self.lock = threading.Lock()
        self.calls = 0
        self.started = time.monotonic()
        self.stopped: str | None = None
        self.proxies: set[Proxy] = set()

    @property
    def deadline(self) -> float:
        return self.started + self.limits.seconds

    def stop(self, reason: str) -> None:
        """Refuse every further call of the audit; safe to call from a signal handler."""
        self.stopped = self.stopped or reason

    def cut(self) -> None:
        """End the calls under way at every proxy of the audit."""
        with self.lock:
            proxies = list(self.proxies)
        for proxy in proxies:
            proxy.cut(self.stopped or "stopped")

    def take(self) -> None:
        with self.lock:
            if self.stopped is not None:
                raise Refused(self.stopped)
            if self.calls >= self.limits.calls:
                raise Refused("audit_call_ceiling")
            if time.monotonic() >= self.deadline:
                raise Refused("audit_time_ceiling")
            self.calls += 1


class Proxy:
    def __init__(
        self,
        key: str,
        records: Path,
        *,
        model: str,
        efforts: tuple[str, ...],
        ceiling: Limits,
        budget: Budget,
        call_seconds: float,
        connect: Callable[[float], http.client.HTTPConnection] = asu,
    ) -> None:
        if not key or any(char.isspace() for char in key):
            raise ValueError("Unusable key")
        self._key = key.encode()
        self.model = model
        self.efforts = efforts
        self.records = records
        self.connect = connect
        self.ceiling = ceiling
        self.budget = budget
        self.call_seconds = call_seconds
        self.lock = threading.Lock()
        self.calls = 0
        self.refusals = 0
        self.stopped: str | None = None
        self.started = time.monotonic()
        self.server: Server | None = None
        self.upstream: set[socket.socket] = set()
        self.cut_reason: str | None = None
        records.mkdir(parents=True, exist_ok=False)
        with budget.lock:
            budget.proxies.add(self)

    def serve(self, socket_path: Path) -> None:
        self.started = time.monotonic()
        self.server = Server(str(socket_path), Handler)
        self.server.proxy = self
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        """Stop serving, cut the calls under way, and return once each is recorded."""
        server, self.server = self.server, None
        if server is not None:
            server.shutdown()
            self.cut("closed")
            server.server_close()
            Path(server.server_address).unlink(missing_ok=True)  # type: ignore[arg-type]
        with self.budget.lock:
            self.budget.proxies.discard(self)

    def cut(self, reason: str) -> None:
        """End every call under way; each is recorded with `reason`."""
        with self.lock:
            self.cut_reason = self.cut_reason or reason
            sockets = list(self.upstream)
        for each in sockets:
            try:
                each.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def stop(self, reason: str) -> None:
        with self.lock:
            if self.stopped is None:
                self.stopped = reason
                self._append("stop.json", {"time": now(), "reason": reason, "calls": self.calls})

    def _append(self, name: str, value: dict) -> None:
        line = json.dumps(value, ensure_ascii=False).encode() + b"\n"
        self._check(line)
        with (self.records / name).open("ab") as file:
            file.write(line)

    def _write(self, path: Path, data: bytes) -> None:
        self._check(data)
        path.write_bytes(data)

    def _check(self, data: bytes) -> None:
        if self._key in data:
            raise RuntimeError("The key would be written to disk")

    def admit(self, body: bytes) -> tuple[int, str]:
        with self.lock:
            if self.stopped is not None:
                raise Refused("stopped:" + self.stopped)
            if self.calls >= self.ceiling.calls:
                raise Refused("call_ceiling")
            if time.monotonic() - self.started >= self.ceiling.seconds:
                raise Refused("time_ceiling")
            try:
                request = json.loads(body)
            except ValueError as error:
                raise Refused("request_not_json") from error
            if not isinstance(request, dict) or request.get("model") != self.model:
                raise Refused("model")
            if request.get("reasoning_effort") not in self.efforts:
                raise Refused("reasoning_effort")
            names = {tool.get("function", {}).get("name") for tool in request.get("tools", [])}
            if not names <= set(TOOLS):
                raise Refused("tools")
            self.budget.take()
            self.calls += 1
            return self.calls, request["reasoning_effort"]

    def refuse(self, handler: "Handler", reason: str, body: bytes = b"") -> None:
        with self.lock:
            self.refusals += 1
            number = self.refusals
        folder = self.records / "refused"
        folder.mkdir(exist_ok=True)
        if body:
            self._write(folder / f"{number:03d}.body", body)
        self._append(
            "refused.jsonl",
            {
                "refusal": number,
                "time": now(),
                "method": handler.command,
                "path": handler.path,
                "reason": reason,
                "body_sha256": hashlib.sha256(body).hexdigest() if body else None,
            },
        )
        if not reason.startswith("stopped:"):
            self.stop("refused:" + reason)
        reply = json.dumps({"error": {"message": f"model-audit proxy refused: {reason}"}}).encode()
        handler.send_response(403)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(reply)))
        handler.send_header("Connection", "close")
        handler.end_headers()
        handler.wfile.write(reply)

    def exchange(self, handler: "Handler") -> None:
        length = handler.headers.get("Content-Length")
        if handler.path != PATH or length is None or handler.headers.get("Transfer-Encoding"):
            return self.refuse(handler, "path_or_body")
        body = handler.rfile.read(int(length))
        try:
            number, effort = self.admit(body)
        except Refused as refusal:
            return self.refuse(handler, str(refusal), body)
        folder = self.records / f"{number:03d}"
        folder.mkdir()
        self._write(folder / "request.json", body)
        meta = {
            "call": number,
            "received": now(),
            "pi_headers": {
                name.lower(): value
                for name, value in handler.headers.items()
                if name.lower() != "authorization"
            },
        }
        self._write(folder / "request-meta.json", json.dumps(meta, indent=1).encode())
        result, headers_sent = self._forward(handler, body, folder)
        self._append("calls.jsonl", {"call": number, **result})
        if result["status"] == 200:
            if not str(result["headers"].get("content-type", "")).startswith("text/event-stream"):
                self.stop("reply_not_a_stream")
            elif result["complete"] and result["usage"] is None:
                self.stop("no_usage_in_stream")
            elif result["headers"].get("x-obleth-reasoning-effort") != effort:
                self.stop("served_reasoning_effort")
        if result["reason"] in {"credential_in_reply", "reply_encoding"}:
            self.stop(result["reason"])
        if not headers_sent and result["reason"] not in {None, "pi_disconnected"}:
            self._bad_gateway(handler, result["reason"])

    def _bad_gateway(self, handler: "Handler", reason: str) -> None:
        reply = json.dumps({"error": {"message": f"model-audit proxy: {reason}"}}).encode()
        try:
            handler.send_response(502)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(reply)))
            handler.send_header("Connection", "close")
            handler.end_headers()
            handler.wfile.write(reply)
        except OSError:
            pass

    def _forward(self, handler: "Handler", body: bytes, folder: Path) -> tuple[dict, bool]:
        """How the call went, and whether its reply has begun; the caller answers a call that
        failed before any reply only after recording it."""
        began = time.monotonic()
        deadline = began + self.call_seconds
        result = {
            "sent": now(),
            "status": None,
            "headers": {},
            "seconds_to_first_byte": None,
            "seconds": None,
            "response_bytes": 0,
            "complete": False,
            "reason": None,
            "usage": None,
        }
        connection = self.connect(self.call_seconds)
        upstream: socket.socket | None = None
        headers_sent = False
        received = bytearray()
        decoded = bytearray()
        try:
            connection.request(
                "POST",
                PATH,
                body=body,
                headers={
                    "Authorization": "Bearer " + self._key.decode(),
                    "Content-Type": "application/json",
                    "Accept": handler.headers.get("Accept", "text/event-stream"),
                    "Accept-Encoding": "identity",
                    "x-obleth-boons": "off",
                    "User-Agent": "model-audit-proxy",
                },
            )
            # Our own reference: the connection drops its socket once a reply that closes
            # the connection begins, but a cut must still be able to shut it.
            upstream = connection.sock
            with self.lock:
                if upstream is not None:
                    self.upstream.add(upstream)
            if self.cut_reason is not None:
                raise Cut
            response = connection.getresponse()
            headers = {name.lower(): value for name, value in response.getheaders()}
            result["status"] = response.status
            result["headers"] = {
                name: value
                for name, value in headers.items()
                if name in KEPT_HEADERS and self._key.decode() not in value
            }
            encoding = headers.get("content-encoding", "identity")
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS) if encoding == "gzip" else None
            if encoding not in {"identity", "gzip"}:
                raise Refused("reply_encoding")
            handler.send_response(response.status)
            handler.send_header("Content-Type", headers.get("content-type", "text/plain"))
            handler.send_header("Connection", "close")
            handler.end_headers()
            headers_sent = True
            while True:
                if self.cut_reason is not None:
                    raise Cut
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                if upstream is not None:
                    upstream.settimeout(remaining)
                chunk = response.read1(65536)
                if not chunk:
                    break
                if result["seconds_to_first_byte"] is None:
                    result["seconds_to_first_byte"] = round(time.monotonic() - began, 3)
                received.extend(chunk)
                if self._key in received[-(len(chunk) + len(self._key)) :]:
                    received.clear()
                    decoded.clear()
                    result["reason"] = "credential_in_reply"
                    return result, headers_sent
                data = decoder.decompress(chunk) if decoder else chunk
                decoded.extend(data)
                handler.wfile.write(data)
                handler.wfile.flush()
            if decoder:
                data = decoder.flush()
                decoded.extend(data)
                handler.wfile.write(data)
            result["complete"] = self.cut_reason is None
            result["reason"] = self.cut_reason
        except Cut:
            result["reason"] = self.cut_reason
        except TimeoutError:
            result["reason"] = "call_timeout"
        except Refused as refusal:
            result["reason"] = str(refusal)
        except (BrokenPipeError, ConnectionResetError):
            result["reason"] = self.cut_reason or "pi_disconnected"
        except (OSError, http.client.HTTPException) as error:
            result["reason"] = self.cut_reason or "upstream:" + type(error).__name__
        finally:
            with self.lock:
                self.upstream.discard(upstream)  # type: ignore[arg-type]
            connection.close()
            result["seconds"] = round(time.monotonic() - began, 3)
            result["response_bytes"] = len(received)
            if received:
                self._write(folder / "response.raw", bytes(received))
                if bytes(decoded) != bytes(received):
                    self._write(folder / "response.decoded", bytes(decoded))
            result["usage"] = usage_of(bytes(decoded))
            self._write(folder / "response-meta.json", json.dumps(result, indent=1).encode())
        return result, headers_sent


class Handler(http.server.BaseHTTPRequestHandler):
    @property
    def proxy(self) -> Proxy:
        return cast(Server, self.server).proxy

    def do_POST(self):
        self.proxy.exchange(self)

    def _refuse(self):
        self.proxy.refuse(self, "method")

    do_GET = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _refuse

    def address_string(self):
        return "pi"

    def log_message(self, format, *args):
        pass


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = False  # so that closing waits until every call is recorded
    proxy: Proxy


# A client for the proxy's socket


@dataclass(frozen=True)
class Exchange:
    """One call as the caller saw it and as the proxy recorded it."""

    status: int | None
    content: str
    finish: str | None
    reason: str | None  # the proxy's: call_timeout, refused:..., upstream:...


class SocketClient(http.client.HTTPConnection):
    def __init__(self, path: Path, timeout: float) -> None:
        super().__init__("proxy", timeout=timeout)
        self.socket_path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.socket_path))


def ask(path: Path, proxy: Proxy, body: dict) -> Exchange:
    """One call through `proxy`, waiting a minute longer than the proxy lets the call run."""
    client = SocketClient(path, proxy.call_seconds + 60)
    try:
        client.request(
            "POST",
            "/v1/chat/completions",
            body=json.dumps(body, ensure_ascii=False).encode(),
            headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        )
        response = client.getresponse()
        status, raw = response.status, response.read()
    except (OSError, http.client.HTTPException):
        status, raw = None, b""
    finally:
        client.close()
    content, finish = "", None
    for line in raw.splitlines():
        if not line.startswith(b"data: ") or line == b"data: [DONE]":
            continue
        try:
            chunk = json.loads(line[6:])
        except ValueError:
            continue
        for choice in chunk.get("choices") or []:
            content += (choice.get("delta") or {}).get("content") or ""
            finish = choice.get("finish_reason") or finish
    calls = proxy.records / "calls.jsonl"
    recorded = json.loads(calls.read_text().splitlines()[-1]) if calls.is_file() else {}
    refused = proxy.stopped if status == 403 else None
    return Exchange(status, content, finish, refused or recorded.get("reason"))
