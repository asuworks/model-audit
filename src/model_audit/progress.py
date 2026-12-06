"""An audit seen from outside its process: started in the background, followed event by event,
and stopped."""

import json
import os
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from model_audit.common import PID_FILE, POINTS_FOLDER, sessions

POLL_SECONDS = 2
PROC = Path("/proc")
RESULT = "result.json"
SAID = {"call_timeout": "cut at the call limit", "pi_disconnected": "pi stopped waiting for it"}
Say = Callable[[str], None]


def log_of(run: Path) -> Path:
    """The log beside the run folder, found through a link such as runs/latest."""
    run = run.resolve()
    return run.with_name(run.name + ".log")


def start(command: list[str], run: Path) -> Path:
    """Run `command`, an audit into `run`, in its own session, so that Ctrl-C in this terminal
    does not reach it, with its output in <run>.log; return once the audit has begun."""
    log = log_of(run)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("x") as output:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    while not ((run / PID_FILE).exists() or (run / RESULT).exists()):
        if process.poll() is not None:
            raise RuntimeError(f"The audit did not start: {log.read_text().strip()}")
        time.sleep(0.2)
    return log


def process_state(pid: int) -> tuple[str, str] | None:
    """A process's state and start time, from the kernel's process table."""
    try:
        fields = (PROC / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
        return fields[0], fields[19]
    except (OSError, IndexError):
        return None


def write_pid(path: Path) -> None:
    """This process's ID and start time, which tell it apart from a later process given the
    same ID."""
    state = process_state(os.getpid())
    path.write_text(" ".join([str(os.getpid()), *([state[1]] if state else [])]) + "\n")


def running(run: Path) -> int | None:
    """The process ID of the audit writing into `run`, while it runs."""
    try:
        written, *started = (run / PID_FILE).read_text().split()
        pid = int(written)
        os.kill(pid, 0)
    except (OSError, ValueError):
        return None
    if not PROC.is_dir():  # no process table to confirm it is the audit, as on macOS
        return pid
    state = process_state(pid)
    if state is None or state[0] == "Z" or [state[1]] != started:
        return None
    return pid


def call(item: dict) -> str:
    took = f"call {item['call']}, {item['seconds']:.0f} s"
    if item.get("reason"):
        return f"{took}, {SAID.get(item['reason'], item['reason'])}"
    if item.get("status") != 200:
        return f"{took}, status {item['status']}"
    return f"{took}, {(item.get('usage') or {}).get('completion_tokens')} tokens written"


def check(item: dict) -> list[str]:
    if item["accepted"]:
        return [f"{item['file']} accepted"]
    if item["ended_by"]:
        head = f"{item['file']} not accepted; the session ended ({item['ended_by']})"
    else:
        head = f"{item['file']} sent back to be fixed"
    return [head, *(f"  - {problem}" for problem in item["problems"])]


class Follower:
    """The events written into a run folder since the last look, one line each."""

    def __init__(self, run: Path) -> None:
        self.run = run
        self.read: dict[Path, int] = {}
        self.ended: set[Path] = set()

    def new(self, path: Path) -> list[dict]:
        if not path.is_file():
            return []
        finished = path.read_text(encoding="utf-8", errors="replace").split("\n")[:-1]
        fresh = finished[self.read.get(path, 0) :]
        self.read[path] = len(finished)
        found = []
        for line in fresh:
            try:
                found.append(json.loads(line))
            except ValueError:
                continue
        return [item for item in found if isinstance(item, dict)]

    def events(self) -> list[str]:
        said = []
        for folder in sessions(self.run):
            name = folder.name
            said += [f"{name}: {call(item)}" for item in self.new(folder / "proxy" / "calls.jsonl")]
            for item in self.new(folder / "checks.jsonl"):
                said += [f"{name}: {line}" for line in check(item)]
            outcome = folder / "outcome.json"
            if outcome.is_file() and outcome not in self.ended:
                try:
                    reason = json.loads(outcome.read_text(encoding="utf-8"))["reason"]
                except ValueError:  # still being written
                    continue
                self.ended.add(outcome)
                said.append(f"{name}: " + (f"failed: {reason}" if reason else "done"))
        said += [
            f"issues: call {item['attempt']} at {item['effort']}: {item['action']}"
            for item in self.new(self.run / POINTS_FOLDER / "attempts.jsonl")
        ]
        return said


def summary(run: Path, result: dict) -> list[str]:
    calls = f"{result['audit_calls']} model calls"
    stopped = ["Stopped on request; what was finished is in the run folder."]
    said = stopped if result.get("stopped") else []
    record = result["record"]
    if not record["written"]:
        return [*said, f"Ended without a record after {calls}: {record['error']}."]
    claims = [f"{claim} {status.replace('_', ' ')}" for claim, status in record["claims"].items()]
    return [
        *said,
        f"Done after {calls}. Claims: {', '.join(claims) or 'none'}.",
        f"Report: {run / 'report.md'}",
    ]


def watch(run: Path, say: Say = print, poll: float = POLL_SECONDS) -> int:
    """Say the run's events as they happen until it ends; 0 when it wrote a record."""
    if not run.is_dir():
        raise ValueError(f"No run folder {run}")
    follower = Follower(run)
    while True:
        alive = running(run) is not None
        ended = (run / RESULT).is_file()
        for line in follower.events():
            say(f"{time.strftime('%H:%M:%S')}  {line}")
        if ended:
            result = json.loads((run / RESULT).read_text(encoding="utf-8"))
            for line in summary(run, result):
                say(line)
            return 0 if result["record"]["written"] else 1
        if not alive:
            say(f"The audit is not running and wrote no {RESULT}; see {log_of(run)}.")
            return 1
        time.sleep(poll)


def stop(run: Path, say: Say = print) -> int:
    """End the audit in `run` as its time limits would: its sessions close, nothing new starts."""
    pid = running(run)
    if pid is None:
        say(f"No audit is running in {run}.")
        return 0
    os.kill(pid, signal.SIGTERM)
    say(f"Stopping the audit in {run}; its agent sessions are closing.")
    while running(run) == pid:
        time.sleep(0.5)
    if (run / RESULT).is_file():
        for line in summary(run, json.loads((run / RESULT).read_text(encoding="utf-8"))):
            say(line)
    return 0
