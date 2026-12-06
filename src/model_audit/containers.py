"""The lockdown of pi's container and of the forwarder whose loopback-only network it shares."""

import json
import os
import re
import subprocess
import uuid
from pathlib import Path, PurePosixPath

PI_SETTINGS_FILES = ("models.json", "settings.json")
PI_IMAGE = "model-audit-pi"
FORWARDER_IMAGE = (
    "alpine/socat@sha256:5aa280c6fc5bee94dbd2bbdf2a58d30f50396eaa110be84b03636945b157ae68"
)
SOCKET_DIR = "/run/proxy"
SOCKET_NAME = "proxy.sock"
FORWARD_PORT = 8080
TOOLS = ("read", "grep", "find", "ls", "write")
PI_FLAGS = (
    "--offline",
    "--no-extensions",
    "--no-mcp",
    "--no-skills",
    "--no-prompt-templates",
    "--no-context-files",
    "--no-approve",
    "--no-session",
    "--tools",
    ",".join(TOOLS),
)
PI_ENTRYPOINT = [
    "/nodejs/bin/node",
    "/opt/pi/node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js",
]
PI_ENV = {
    "PATH": None,
    "SSL_CERT_FILE": None,
    "HOME": "/tmp",
    "PI_CODING_AGENT_DIR": "/opt/pi-agent",
    "PI_OFFLINE": "1",
    "PI_SKIP_VERSION_CHECK": "1",
    "PI_TELEMETRY": "0",
}
FORWARDER_COMMAND = [
    f"TCP-LISTEN:{FORWARD_PORT},bind=127.0.0.1,fork,reuseaddr",
    f"UNIX-CONNECT:{SOCKET_DIR}/{SOCKET_NAME}",
]
TMPFS = "rw,noexec,nosuid,size=32m"
PI_LIMITS = {"cpus": 1, "memory": 1024 * 1024 * 1024, "pids": 64}
FORWARDER_LIMITS = {"cpus": 1, "memory": 256 * 1024 * 1024, "pids": 32}


def docker_environment() -> dict[str, str]:
    """Only what the docker command line needs from the host's environment."""
    return {
        key: value
        for key, value in os.environ.items()
        if key
        in {"PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "XDG_RUNTIME_DIR"}
    }


class IsolationMismatch(RuntimeError):
    pass


def docker(*arguments: str, timeout: float = 30) -> bytes:
    result = subprocess.run(
        ["docker", *arguments],
        capture_output=True,
        timeout=timeout,
        env=docker_environment(),
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode(errors="replace")
        raise RuntimeError(f"docker {arguments[0]} failed: {detail}")
    return result.stdout


def image_id(image: str) -> str:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Use an immutable Docker image ID")
    return image


def user() -> str:
    if os.getuid() == 0:
        raise ValueError("Run model-audit as a non-root user")
    return f"{os.getuid()}:{os.getgid()}"


def lockdown(limits: dict) -> list[str]:
    return [
        "--read-only",
        "--user",
        user(),
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--cpus",
        str(limits["cpus"]),
        "--memory",
        str(limits["memory"]),
        "--memory-swap",
        str(limits["memory"]),
        "--pids-limit",
        str(limits["pids"]),
    ]


def bind(source: Path, target: str, *, readonly: bool) -> list[str]:
    if any(char in str(source) for char in (",", "\n", "\r")):
        raise ValueError("Mount paths cannot contain mount separators")
    return ["--mount", f"type=bind,src={source},dst={target}" + (",readonly" if readonly else "")]


def forwarder_args(name: str, image: str, socket_dir: Path) -> list[str]:
    return [
        "--name",
        name,
        "--network",
        "none",
        *lockdown(FORWARDER_LIMITS),
        *bind(socket_dir.resolve(), SOCKET_DIR, readonly=True),
        image_id(image),
        *FORWARDER_COMMAND,
    ]


def pi_args(
    name: str,
    image: str,
    forwarder: str,
    agent: Path,
    bundle: Path,
    out: Path,
    command: list[str],
    *,
    entrypoint: list[str] | None = None,
    interactive: bool = False,
) -> list[str]:
    """`agent` is the folder with pi's settings files."""
    uid, gid = user().split(":")
    return [
        "--name",
        name,
        *(["--interactive"] if interactive else []),
        "--network",
        f"container:{forwarder}",
        *lockdown(PI_LIMITS),
        "--tmpfs",
        f"/tmp:{TMPFS}",
        "--tmpfs",
        f"/opt/pi-agent:{TMPFS},uid={uid},gid={gid},mode=0700",
        *[
            part
            for file in PI_SETTINGS_FILES
            for part in bind((agent / file).resolve(), f"/opt/pi-agent/{file}", readonly=True)
        ],
        *bind(bundle.resolve(), "/bundle", readonly=True),
        *bind(out.resolve(), "/out", readonly=False),
        *(["--entrypoint", entrypoint[0]] if entrypoint else []),
        image_id(image),
        *(entrypoint[1:] if entrypoint else []),
        *command,
    ]


def inspect(name: str) -> dict:
    return json.loads(docker("inspect", name))[0]


def _locked(info: dict, image: str, limits: dict) -> bool:
    host = info["HostConfig"]
    return (
        info["Image"] == image
        and host["ReadonlyRootfs"] is True
        and host["CapDrop"] == ["ALL"]
        and "no-new-privileges" in host["SecurityOpt"]
        and host["NanoCpus"] == limits["cpus"] * 10**9
        and host["Memory"] == limits["memory"]
        and host["MemorySwap"] == limits["memory"]
        and host["PidsLimit"] == limits["pids"]
        and info["Config"]["User"] == user()
    )


def _mounts(info: dict) -> dict[str, tuple[str, bool]]:
    return {
        mount["Destination"]: (mount["Source"], mount["RW"])
        for mount in info["Mounts"]
        if mount["Type"] == "bind"
    }


def check_forwarder(info: dict, image: str, socket_dir: Path) -> dict:
    config = info["Config"]
    if not (
        _locked(info, image, FORWARDER_LIMITS)
        and info["HostConfig"]["NetworkMode"] == "none"
        and config["Entrypoint"] == ["socat"]
        and config["Cmd"] == FORWARDER_COMMAND
        and len(info["Mounts"]) == 1
        and _mounts(info) == {SOCKET_DIR: (str(socket_dir.resolve()), False)}
        and {item.split("=", 1)[0] for item in config["Env"]} <= {"PATH"}
    ):
        raise IsolationMismatch("forwarder")
    return _record(info)


def check_pi(
    info: dict,
    image: str,
    forwarder_id: str,
    agent: Path,
    bundle: Path,
    out: Path,
    command: list[str],
    *,
    entrypoint: list[str] = PI_ENTRYPOINT,
    interactive: bool = False,
) -> dict:
    config = info["Config"]
    uid, gid = user().split(":")
    env = dict(item.split("=", 1) for item in config["Env"])
    if not (
        _locked(info, image, PI_LIMITS)
        and info["HostConfig"]["NetworkMode"] == f"container:{forwarder_id}"
        and config["OpenStdin"] is interactive
        and (config["Entrypoint"] or []) + (config["Cmd"] or []) == entrypoint + command
        and info["HostConfig"]["Tmpfs"]
        == {
            "/tmp": TMPFS,
            "/opt/pi-agent": f"{TMPFS},uid={uid},gid={gid},mode=0700",
        }
        and len(info["Mounts"]) == 2 + len(PI_SETTINGS_FILES)
        and _mounts(info)
        == {
            "/bundle": (str(bundle.resolve()), False),
            "/out": (str(out.resolve()), True),
            **{
                f"/opt/pi-agent/{file}": (str((agent / file).resolve()), False)
                for file in PI_SETTINGS_FILES
            },
        }
        and set(env) <= set(PI_ENV)
        and all(env.get(key) == value for key, value in PI_ENV.items() if value is not None)
    ):
        raise IsolationMismatch("pi")
    return _record(info)


def _record(info: dict) -> dict:
    host = info["HostConfig"]
    return {
        "image": info["Image"],
        "user": info["Config"]["User"],
        "network": host["NetworkMode"],
        "read_only_root": host["ReadonlyRootfs"],
        "cap_drop": host["CapDrop"],
        "security_options": host["SecurityOpt"],
        "nano_cpus": host["NanoCpus"],
        "memory": host["Memory"],
        "memory_swap": host["MemorySwap"],
        "pids_limit": host["PidsLimit"],
        "tmpfs": host.get("Tmpfs"),
        "mounts": info["Mounts"],
        "entrypoint": info["Config"]["Entrypoint"],
        "command": info["Config"]["Cmd"],
        "open_stdin": info["Config"]["OpenStdin"],
        "environment_names": [item.split("=", 1)[0] for item in info["Config"]["Env"]],
    }


def pi_version(image: str) -> str:
    """The version of pi installed in the image, from its package.json."""
    package = PurePosixPath(PI_ENTRYPOINT[1]).parents[2] / "package.json"
    script = f"process.stdout.write(require({json.dumps(str(package))}).version)"
    command = ["run", "--rm", "--network", "none", *lockdown(PI_LIMITS)]
    command += ["--entrypoint", PI_ENTRYPOINT[0], image_id(image), "-e", script]
    return docker(*command, timeout=60).decode().strip()


def new_name(role: str) -> str:
    return f"model-audit-{role}-{uuid.uuid4().hex[:12]}"


def start_forwarder(image: str, socket_dir: Path) -> tuple[str, str, dict]:
    name = new_name("fwd")
    try:
        docker("create", *forwarder_args(name, image, socket_dir))
        info = inspect(name)
        record = check_forwarder(info, image, socket_dir)
        docker("start", name)
    except BaseException:
        remove(name)
        raise
    return name, info["Id"], record


def create_pi(
    image: str,
    forwarder: str,
    forwarder_id: str,
    agent: Path,
    bundle: Path,
    out: Path,
    command: list[str],
    *,
    entrypoint: list[str] | None = None,
    interactive: bool = False,
) -> tuple[str, dict]:
    name = new_name("pi")
    try:
        docker(
            "create",
            *pi_args(
                name,
                image,
                forwarder,
                agent,
                bundle,
                out,
                command,
                entrypoint=entrypoint,
                interactive=interactive,
            ),
        )
        record = check_pi(
            inspect(name),
            image,
            forwarder_id,
            agent,
            bundle,
            out,
            command,
            entrypoint=entrypoint or PI_ENTRYPOINT,
            interactive=interactive,
        )
    except BaseException:
        remove(name)
        raise
    return name, record


def remove(*names: str) -> None:
    for name in names:
        try:
            docker("rm", "--force", name)
        except RuntimeError:
            pass
