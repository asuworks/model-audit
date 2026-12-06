"""The RPC driver against a stand-in process that answers each prompt with scripted records."""

import json
import subprocess
import sys
import time

import pytest

from model_audit.pi import Reply, Rpc, RpcError

STAND_IN = """
import json, sys, time
runs, after = json.loads(sys.argv[1]), sys.argv[2]
for line in sys.stdin.buffer:
    command = json.loads(line)
    if not runs:
        break
    for record in runs.pop(0):
        if record == "pause":
            time.sleep(60)
            continue
        if record.get("type") == "response":
            record = {**record, "id": command["id"]}
        sys.stdout.buffer.write(json.dumps(record, ensure_ascii=False).encode() + b"\\n")
        sys.stdout.buffer.flush()
    if after == "exit" and not runs:
        break
"""
STARTED = {"type": "response", "command": "prompt", "success": True}
STARTED["data"] = {"disposition": "started"}
SETTLED = {"type": "agent_settled", "aborted": False}


def assistant(stop: str = "stop", error: str | None = None, text: str = "ok") -> dict:
    message = {"role": "assistant", "content": [{"type": "text", "text": text}]}
    message["stopReason"] = stop
    if error:
        message["errorMessage"] = error
    return {"type": "message_end", "message": message}


@pytest.fixture
def start(tmp_path):
    processes = []

    def start(runs: list, after: str = "wait") -> Rpc:
        process = subprocess.Popen(
            [sys.executable, "-c", STAND_IN, json.dumps(runs), after],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        processes.append(process)
        return Rpc(process, tmp_path)

    yield start
    for process in processes:
        process.kill()
        process.wait()


def never() -> None:
    return None


def test_each_prompt_waits_for_its_run_to_settle(start, tmp_path):
    rpc = start(
        [
            [STARTED, {"type": "agent_start"}, assistant(), {"type": "agent_end"}, SETTLED],
            [STARTED, assistant(text="again"), SETTLED],
        ]
    )
    assert rpc.ask("first", never) == Reply(None, "stop", None)
    assert rpc.ask("second", never) == Reply(None, "stop", None)
    sent = [json.loads(line) for line in (tmp_path / "commands.jsonl").open()]
    assert sent == [
        {"id": "prompt-1", "type": "prompt", "message": "first"},
        {"id": "prompt-2", "type": "prompt", "message": "second"},
    ]
    rpc.close()
    rpc.reader.join(timeout=10)
    assert len((tmp_path / "events.jsonl").read_text().splitlines()) == 8


def test_pi_s_retries_end_only_at_settled(start):
    rpc = start(
        [
            [
                STARTED,
                assistant("error", "Stream ended without finish_reason"),
                {"type": "agent_end", "willRetry": True},
                {"type": "auto_retry_start", "attempt": 1},
                assistant("length"),
                {"type": "agent_end"},
                SETTLED,
            ]
        ]
    )
    reply = rpc.ask("write it", never)
    assert (reply.ended_by, reply.stop_reason, reply.cut_off) == (None, "length", True)


def test_a_reply_that_failed_carries_its_error(start):
    rpc = start([[STARTED, assistant("error", "upstream 502"), SETTLED]])
    reply = rpc.ask("go", never)
    assert reply.cut_off and reply.error == "upstream 502"


def test_pi_exiting_ends_the_wait(start):
    rpc = start([[STARTED, assistant()]], after="exit")
    assert rpc.ask("go", never).ended_by == "pi_exited"


def test_halt_ends_the_wait(start):
    rpc = start([[STARTED, "pause"]])
    deadline = time.monotonic() + 1

    def halt() -> str | None:
        return "time_ceiling" if time.monotonic() > deadline else None

    began = time.monotonic()
    assert rpc.ask("go", halt).ended_by == "time_ceiling"
    assert time.monotonic() - began < 5


def test_a_refused_prompt_is_an_error(start):
    rpc = start([[{**STARTED, "success": False, "error": "busy"}]])
    with pytest.raises(RpcError, match="busy"):
        rpc.ask("go", never)


def test_records_split_only_on_line_feeds(start, tmp_path):
    rpc = start([[STARTED, assistant(text="a b c"), SETTLED]])
    assert rpc.ask("go", never).stop_reason == "stop"
    rpc.close()
    rpc.reader.join(timeout=10)
    assert len((tmp_path / "events.jsonl").read_bytes().split(b"\n")) == 4
