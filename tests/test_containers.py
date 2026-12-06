"""pi's container reaches the proxy's socket and nothing else."""

import http.server
import json
import os
import shutil
import socket
import socketserver
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from configs import config

from model_audit import containers as c
from model_audit.pi import write_agent_files

IMAGE = os.environ.get("MODEL_AUDIT_PI_IMAGE", "")
FORWARDER = os.environ.get("MODEL_AUDIT_FORWARDER_IMAGE", "")
pytestmark = pytest.mark.skipif(
    not (IMAGE and FORWARDER),
    reason="Set MODEL_AUDIT_PI_IMAGE and MODEL_AUDIT_FORWARDER_IMAGE to image IDs",
)

CHUNKS = [
    {"choices": [{"index": 0, "delta": {"role": "assistant", "content": "ok"}}]},
    {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
    {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 1, "total_tokens": 11}},
]
STREAM = (
    b"".join(
        b"data: "
        + json.dumps(
            {
                "id": "s",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": "glm-5-2",
                **chunk,
            }
        ).encode()
        + b"\n\n"
        for chunk in CHUNKS
    )
    + b"data: [DONE]\n\n"
)

PROBE = """
const net = require("net"), dns = require("dns"), http = require("http"), fs = require("fs");
const spec = JSON.parse(process.argv[1]);
const connect = ([host, port]) => new Promise((done) => {
  const s = net.connect({ host, port, timeout: 3000 });
  s.on("connect", () => { s.destroy(); done("connected"); });
  s.on("timeout", () => { s.destroy(); done("timeout"); });
  s.on("error", (e) => done(e.code));
});
const get = () => new Promise((done) => {
  http.get(spec.proxy, (r) => {
    let b = ""; r.on("data", (c) => (b += c)); r.on("end", () => done(b));
  }).on("error", (e) => done("error " + e.code));
});
const write = (p) => {
  try { fs.writeFileSync(p, "x"); return "written"; } catch (e) { return e.code; }
};
(async () => {
  let proxy = await get();
  for (let i = 0; i < 20 && proxy !== "stand-in"; i++) {
    await new Promise((r) => setTimeout(r, 250));
    proxy = await get();
  }
  const lookup = await new Promise((done) =>
    dns.lookup(spec.name, (e) => done(e ? e.code : "resolved")));
  const outside = {};
  for (const t of spec.targets) outside[t.join(" ")] = await connect(t);
  console.log(JSON.stringify({
    proxy, lookup, outside,
    writes: Object.fromEntries(spec.writes.map((p) => [p, write(p)])),
    shells: spec.shells.filter((p) => fs.existsSync(p)),
    env: Object.keys(process.env).sort(),
  }));
})();
"""


class StandIn(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self._reply(b"stand-in", "text/plain")

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append(  # type: ignore[attr-defined]
            {
                "path": self.path,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": json.loads(body),
            }
        )
        self._reply(STREAM, "text/event-stream")

    def _reply(self, body: bytes, kind: str):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def address_string(self):
        return "socket"

    def log_message(self, format, *args):
        pass


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    requests: list


@dataclass
class Sandbox:
    agent: Path
    bundle: Path
    out: Path
    forwarder: str
    forwarder_id: str
    server: Server
    host_port: int
    hits: list = field(default_factory=list)


def lan_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("1.1.1.1", 80))
        return probe.getsockname()[0]


@pytest.fixture(scope="module")
def sandbox(tmp_path_factory):
    root = tmp_path_factory.mktemp("sandbox")
    agent, bundle, out = root / "agent", root / "bundle", root / "out"
    write_agent_files(agent, config())
    bundle.mkdir()
    out.mkdir()
    (bundle / "model.py").write_text("x = 1\n")
    sockets = Path(tempfile.mkdtemp(prefix="model-audit-", dir=os.environ.get("XDG_RUNTIME_DIR")))
    server = Server(str(sockets / c.SOCKET_NAME), StandIn)
    server.requests = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    listener = socket.create_server(("0.0.0.0", 0))
    hits = []

    def accept():
        while True:
            try:
                connection, address = listener.accept()
            except OSError:
                return
            hits.append(address)
            connection.close()

    threading.Thread(target=accept, daemon=True).start()
    forwarder = ""
    try:
        forwarder, forwarder_id, _ = c.start_forwarder(FORWARDER, sockets)
        port = listener.getsockname()[1]
        yield Sandbox(agent, bundle, out, forwarder, forwarder_id, server, port, hits)
    finally:
        c.remove(forwarder)
        server.shutdown()
        server.server_close()
        listener.close()
        shutil.rmtree(sockets)


def run_pi(sandbox: Sandbox, command: list[str], entrypoint: list[str] | None = None) -> str:
    name, _ = c.create_pi(
        IMAGE,
        sandbox.forwarder,
        sandbox.forwarder_id,
        sandbox.agent,
        sandbox.bundle,
        sandbox.out,
        command,
        entrypoint=entrypoint,
    )
    try:
        return c.docker("start", "--attach", name, timeout=120).decode()
    finally:
        c.remove(name)


@pytest.fixture(scope="module")
def probe(sandbox):
    gateway = json.loads(c.docker("network", "inspect", "bridge"))[0]["IPAM"]["Config"][0]
    spec = {
        "proxy": f"http://127.0.0.1:{c.FORWARD_PORT}/probe",
        "name": "openai.rc.asu.edu",
        "targets": [
            ["1.1.1.1", 443],
            ["2606:4700:4700::1111", 443],
            [socket.gethostbyname("openai.rc.asu.edu"), 443],
            [gateway["Gateway"], sandbox.host_port],
            [lan_address(), sandbox.host_port],
        ],
        "writes": [
            "/bundle/x",
            "/out/x",
            "/opt/x",
            "/opt/pi-agent/models.json",
            "/usr/local/bin/rg",
        ],
        "shells": ["/bin/sh", "/bin/bash", "/bin/dash", "/bin/ash", "/bin/busybox", "/usr/bin/sh"],
    }
    output = run_pi(sandbox, ["-e", PROBE, json.dumps(spec)], entrypoint=["/nodejs/bin/node"])
    return json.loads(output)


def test_the_proxy_socket_is_the_only_way_out(probe, sandbox):
    assert probe["proxy"] == "stand-in"
    assert probe["lookup"] != "resolved"
    assert len(probe["outside"]) == 5
    assert all(result != "connected" for result in probe["outside"].values()), probe["outside"]
    assert sandbox.hits == []


def test_files_and_environment_are_locked(probe):
    assert probe["writes"] == {
        "/bundle/x": "EROFS",
        "/out/x": "written",
        "/opt/x": "EROFS",
        "/opt/pi-agent/models.json": "EROFS",
        "/usr/local/bin/rg": "EROFS",
    }
    assert probe["shells"] == []
    assert set(probe["env"]) <= set(c.PI_ENV) | {"HOSTNAME"}


def test_the_pi_version_is_read_from_the_image():
    package = json.loads((Path(__file__).parents[1] / "image" / "package.json").read_text())
    assert c.pi_version(IMAGE) == package["dependencies"]["@earendil-works/pi-coding-agent"]
