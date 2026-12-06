"""Running pi: one conversation in RPC mode inside its own sandbox, and the fix loop that asks
for a file, checks it and sends back what to fix."""

import http.client
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from model_audit import containers as c
from model_audit.common import (
    AGENT_FOLDER,
    DraftError,
    load,
    now,
    peak_memory,
    render,
    say,
    totals,
    write_json,
)
from model_audit.config import Config, Step
from model_audit.gateway import Budget, Proxy, asu
from model_audit.quotes import Files

# pi's two settings files, written into each run folder from its config

PROVIDER = "asu"
PI_LEVELS = ("off", "minimal", "low", "medium", "high")
ASU_PROVIDER = {
    "name": "ASU Research Computing, through the model-audit proxy",
    "baseUrl": f"http://127.0.0.1:{c.FORWARD_PORT}/v1",
    "api": "openai-completions",
    "apiKey": "added-by-the-proxy",
    "compat": {
        "thinkingFormat": "openai",
        "supportsReasoningEffort": True,
        "supportsDeveloperRole": False,
        "supportsStore": False,
        "maxTokensField": "max_tokens",
        "promptCacheKeyMode": "disabled",
        "sendSessionAffinityHeaders": False,
    },
}
PI_SETTINGS = {
    "defaultProjectTrust": "never",
    "quietStartup": True,
    "cacheWarming": "off",
    "compaction": {"enabled": False},
}


def write_agent_files(folder: Path, config: Config) -> None:
    """models.json with each model the agent steps use, at only the levels they use it at, and
    settings.json; no default model, since pi is always started with --model and --thinking."""
    levels: dict[str, set[str]] = {}
    for step in (config.steps.find_claims, config.steps.check_claim):
        levels.setdefault(step.model, set()).add(step.reasoning)
    models = [
        {
            "id": model,
            "reasoning": True,
            "thinkingLevelMap": {level: level if level in used else None for level in PI_LEVELS},
            "input": ["text"],
            "contextWindow": config.models[model].context_window,
            "maxTokens": config.models[model].output_tokens,
            "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
        }
        for model, used in levels.items()
    ]
    models_file, settings_file = c.PI_SETTINGS_FILES
    write_json(folder / models_file, {"providers": {PROVIDER: {**ASU_PROVIDER, "models": models}}})
    write_json(folder / settings_file, PI_SETTINGS)


# pi's RPC protocol over one running process

POLL_SECONDS = 0.25


@dataclass(frozen=True)
class Reply:
    """How the run started by one prompt ended."""

    ended_by: str | None = None  # None when pi settled; otherwise why the driver stopped waiting
    stop_reason: str | None = None  # of the run's last assistant message
    error: str | None = None

    @property
    def cut_off(self) -> bool:
        return self.stop_reason in {"length", "error"}


class RpcError(RuntimeError):
    pass


class Rpc:
    """Sends prompts to pi and waits for each run to settle.

    Every command is appended to `commands.jsonl` and every line pi prints to `events.jsonl`,
    byte for byte. Lines are split on LF only, as pi's protocol requires.
    """

    def __init__(self, process: subprocess.Popen, folder: Path) -> None:
        if process.stdin is None or process.stdout is None:
            raise ValueError("pi needs piped stdin and stdout")
        self.stdin, self.stdout = process.stdin, process.stdout
        self.commands = folder / "commands.jsonl"
        self.events = folder / "events.jsonl"
        self.records: queue.Queue[dict | None] = queue.Queue()
        self.prompts = 0
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        with self.events.open("ab") as events:
            for line in iter(self.stdout.readline, b""):
                events.write(line)
                events.flush()
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    self.records.put(record)
        self.records.put(None)

    def ask(self, message: str, halt: Callable[[], str | None]) -> Reply:
        """Send one prompt and wait until pi settles, pi exits, or `halt` names a reason."""
        self.prompts += 1
        command = {"id": f"prompt-{self.prompts}", "type": "prompt", "message": message}
        line = json.dumps(command, ensure_ascii=False).encode() + b"\n"
        with self.commands.open("ab") as file:
            file.write(line)
        last: dict = {}

        def reply(ended_by: str | None) -> Reply:
            return Reply(ended_by, last.get("stopReason"), last.get("errorMessage"))

        try:
            self.stdin.write(line)
            self.stdin.flush()
        except OSError:
            return reply("pi_exited")
        accepted = settled = False
        while not (accepted and settled):
            reason = halt()
            if reason is not None:
                return reply(reason)
            try:
                record = self.records.get(timeout=POLL_SECONDS)
            except queue.Empty:
                continue
            if record is None:
                return reply("pi_exited")
            kind = record.get("type")
            if kind == "response" and record.get("id") == command["id"]:
                disposition = (record.get("data") or {}).get("disposition")
                if not record.get("success") or disposition != "started":
                    raise RpcError(f"pi did not start the prompt: {json.dumps(record)}")
                accepted = True
            elif kind == "message_end" and record["message"].get("role") == "assistant":
                last = record["message"]
            elif kind == "agent_settled":
                settled = True
        return reply(None)

    def close(self) -> None:
        try:
            self.stdin.close()
        except OSError:
            pass


# One conversation in its own sandbox: a proxy, a forwarder and pi's container

STOP_GRACE = 30


@dataclass(frozen=True)
class Settings:
    """What every conversation of one audit shares."""

    pi_image: str
    forwarder_image: str
    config: Config
    key: str
    connect: Callable[[float], http.client.HTTPConnection] = asu
    pi_version: str = field(kw_only=True)


def pi_command(step: Step, system: str) -> list[str]:
    return [
        *c.PI_FLAGS,
        "--mode",
        "rpc",
        "--model",
        f"{PROVIDER}/{step.model}",
        "--thinking",
        step.reasoning,
        "--system-prompt",
        system,
    ]


class Conversation:
    """Starts pi on `inputs` with `system` as its whole system prompt, on the model, level and
    limits of `step` and with its settings files from `agent`, and keeps everything it did.

    pi writes into `<folder>/out`. A conversation ends for good when its proxy stops, when its
    own time or the audit's is up, or when pi exits; every later `ask` then returns at once.
    """

    def __init__(
        self,
        folder: Path,
        *,
        inputs: Path,
        agent: Path,
        system: str,
        settings: Settings,
        step: Step,
        budget: Budget,
    ) -> None:
        self.folder, self.inputs, self.agent, self.system = folder, inputs, agent, system
        self.settings, self.step, self.budget = settings, step, budget
        self.out = folder / "out"
        self.ended_by: str | None = None
        self.pi = self.forwarder = self.pi_id = ""
        self.process: subprocess.Popen | None = None
        self.rpc: Rpc | None = None

    def __enter__(self) -> "Conversation":
        self.folder.mkdir(parents=True, exist_ok=False)
        self.out.mkdir()
        self.started = now()
        self.began = time.monotonic()
        self.deadline = min(self.began + self.step.limits.seconds, self.budget.deadline)
        self.proxy = Proxy(
            self.settings.key,
            self.folder / "proxy",
            model=self.step.model,
            efforts=(self.step.reasoning,),
            ceiling=self.step.limits,
            budget=self.budget,
            call_seconds=self.settings.config.audit.call_seconds,
            connect=self.settings.connect,
        )
        self.sockets = Path(
            tempfile.mkdtemp(prefix="model-audit-", dir=os.environ.get("XDG_RUNTIME_DIR"))
        )
        self.errors = (self.folder / "stderr.txt").open("wb")
        try:
            self._start()
        except BaseException:
            self._teardown()
            raise
        return self

    def _start(self) -> None:
        sandbox = self.folder / "sandbox"
        self.proxy.serve(self.sockets / c.SOCKET_NAME)
        self.forwarder, forwarder_id, record = c.start_forwarder(
            self.settings.forwarder_image, self.sockets
        )
        write_json(sandbox / "forwarder.json", record)
        command = pi_command(self.step, self.system)
        self.pi, record = c.create_pi(
            self.settings.pi_image,
            self.forwarder,
            forwarder_id,
            self.agent,
            self.inputs,
            self.out,
            command,
            interactive=True,
        )
        write_json(sandbox / "pi.json", record)
        self.pi_id = c.inspect(self.pi)["Id"]
        self.process = subprocess.Popen(
            ["docker", "start", "--attach", "--interactive", self.pi],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.errors,
            env=c.docker_environment(),
        )
        self.rpc = Rpc(self.process, self.folder)

    def halt(self) -> str | None:
        if self.budget.stopped is not None:
            return self.budget.stopped
        if self.proxy.stopped is not None:
            return "proxy:" + self.proxy.stopped
        if time.monotonic() >= self.deadline:
            return "time_ceiling"
        return None

    def ask(self, message: str) -> Reply:
        if self.ended_by is None:
            self.ended_by = self.halt()
        if self.ended_by is not None or self.rpc is None:
            return Reply(ended_by=self.ended_by or "not_started")
        reply = self.rpc.ask(message, self.halt)
        self.ended_by = reply.ended_by
        return reply

    def __exit__(self, kind, *_) -> None:
        if kind is not None and self.ended_by is None:
            self.ended_by = f"driver:{kind.__name__}"
        self._teardown()

    def _teardown(self) -> None:
        peak = peak_memory(self.pi_id) if self.pi_id else None
        exit_code = state = None
        if self.rpc is not None:
            self.rpc.close()
        if self.process is not None:
            try:
                c.docker("stop", "--time", str(STOP_GRACE), self.pi, timeout=STOP_GRACE + 30)
            except (RuntimeError, subprocess.TimeoutExpired):
                pass
            try:
                exit_code = self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.process.kill()
            try:
                state = c.inspect(self.pi)["State"]
            except RuntimeError:
                pass
        if self.rpc is not None:
            self.rpc.reader.join(timeout=30)
        c.remove(self.pi, self.forwarder)
        self.proxy.close()
        shutil.rmtree(self.sockets, ignore_errors=True)
        self.errors.close()
        write_json(
            self.folder / "conversation.json",
            {
                "started": self.started,
                "ended": now(),
                "ended_by": self.ended_by or "closed",
                "seconds": round(time.monotonic() - self.began, 3),
                "prompts": self.rpc.prompts if self.rpc else 0,
                "pi_exit_code": exit_code,
                "oom_killed": state.get("OOMKilled") if state else None,
                "peak_memory_bytes": peak,
                "proxy_refusals": self.proxy.refusals,
                **totals(self.folder / "proxy" / "calls.jsonl"),
            },
        )


# The fix loop


@dataclass
class Checked[T]:
    value: T | None
    problems: list[str] = field(default_factory=list)
    repairs: list[str] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.value is not None and not self.problems


def loaded[M](out: Path, name: str, model: type[M]) -> Checked[M]:
    try:
        draft, repairs = load(out / name, model)  # type: ignore[type-var]
    except DraftError as error:
        if error.kind == "missing":
            return Checked(None, [say("file_missing", file=name)])
        if error.kind == "not_toml":
            return Checked(None, [say("not_toml", error=error.details[0][1])])
        rules = [say("record_rule", where=w, rule=r) for w, r in error.details]
        return Checked(None, rules)
    return Checked(draft, [], repairs)


class Talk(Protocol):
    folder: Path
    out: Path

    def ask(self, message: str) -> Reply: ...


Opener = Callable[..., AbstractContextManager[Talk]]


@dataclass(frozen=True)
class Task:
    file: str
    message: str
    check: Callable[[], Checked]


@dataclass(frozen=True)
class Outcome:
    value: Any = None
    reason: str | None = None


def correction(task: Task, reply: Reply, checked: Checked) -> str:
    cut_off = say("cut_off", file=task.file)
    if reply.cut_off and checked.problems == [say("file_missing", file=task.file)]:
        return cut_off
    rejection = render("rejection", file=task.file, problems=checked.problems)
    return f"{cut_off}\n\n{rejection}" if reply.cut_off else rejection


def log(talk: Talk, task: Task, round_: int, reply: Reply, checked: Checked) -> None:
    line = {
        "time": now(),
        "file": task.file,
        "round": round_,
        "ended_by": reply.ended_by,
        "stop_reason": reply.stop_reason,
        "error": reply.error,
        "accepted": checked.accepted,
        "problems": checked.problems,
        "repairs": checked.repairs,
    }
    with (talk.folder / "checks.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(line, ensure_ascii=False) + "\n")


def work(talk: Talk, task: Task, rounds: int) -> Outcome:
    """Ask for one file until it passes its check, `rounds` fixes run out or the talk ends."""
    message, problems = task.message, []
    for round_ in range(rounds + 1):
        reply = talk.ask(message)
        checked = task.check()
        problems = checked.problems
        log(talk, task, round_, reply, checked)
        if checked.accepted:
            return Outcome(checked.value)
        if reply.ended_by is not None:
            return Outcome(reason=f"{task.file}: the conversation ended ({reply.ended_by})")
        message = correction(task, reply, checked)
    listed = "; ".join(problems)
    return Outcome(reason=f"{task.file} not accepted after {rounds} fix rounds: {listed}")


@dataclass(frozen=True)
class Context:
    """What every pi step of one audit shares."""

    run: Path
    files: Files
    settings: Settings
    budget: Budget
    opener: Opener

    @property
    def config(self) -> Config:
        return self.settings.config

    def open(self, folder: Path, system: str, step: Step) -> AbstractContextManager[Talk]:
        return self.opener(
            folder,
            inputs=self.files.inputs,
            agent=self.run / AGENT_FOLDER,
            system=system,
            settings=self.settings,
            step=step,
            budget=self.budget,
        )


def finish(folder: Path, outcome: Outcome) -> Outcome:
    if folder.is_dir():
        write_json(
            folder / "outcome.json", {"accepted": outcome.reason is None, "reason": outcome.reason}
        )
    return outcome
