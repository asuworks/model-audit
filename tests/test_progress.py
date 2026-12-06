"""An audit from outside: started in its own session, followed event by event, and stopped."""

import json
import os
import signal
import subprocess
import sys
import time

import pytest

from model_audit import progress
from model_audit.progress import log_of, running, start, stop, watch, write_pid

SLEEPER = (
    "import pathlib, sys, time; from model_audit.progress import write_pid; "
    "write_pid(pathlib.Path(sys.argv[1])); time.sleep(60)"
)
WROTE_85 = {"completion_tokens": 85}


def stand_in(run) -> subprocess.Popen:
    """A process that, like an audit, writes its own pid file once it runs."""
    process = subprocess.Popen([sys.executable, "-c", SLEEPER, str(run / "audit.pid")])
    while not (run / "audit.pid").is_file() or not (run / "audit.pid").read_text().endswith("\n"):
        time.sleep(0.01)
    return process


def jsonl(path, *items):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(item) + "\n" for item in items))


@pytest.fixture
def run(tmp_path):
    run = tmp_path / "run"
    jsonl(
        run / "find-claims" / "proxy" / "calls.jsonl",
        {"call": 1, "seconds": 12.4, "status": 200, "reason": None, "usage": WROTE_85},
        {"call": 2, "seconds": 600.0, "status": 200, "reason": "call_timeout", "usage": None},
    )
    jsonl(
        run / "find-claims" / "checks.jsonl",
        {"file": "purpose.toml", "accepted": True, "ended_by": None, "problems": []},
        {
            "file": "candidates.toml",
            "accepted": False,
            "ended_by": None,
            "problems": ["claims[3]: there is no objective 'objective-004'"],
        },
    )
    (run / "find-claims" / "outcome.json").write_text('{"accepted": true, "reason": null}')
    jsonl(
        run / "claims" / "claim-001" / "checks.jsonl",
        {"file": "claim-001.toml", "accepted": False, "ended_by": "time_ceiling", "problems": []},
    )
    attempt = {"attempt": 1, "effort": "medium", "action": "accepted"}
    jsonl(run / "points" / "attempts.jsonl", attempt)
    return run


def test_watch_says_each_event_and_the_result(run):
    record = {"written": True, "claims": {"claim-001": "apparent_support"}}
    (run / "result.json").write_text(json.dumps({"record": record, "audit_calls": 9}))
    said = []
    assert watch(run, said.append, poll=0) == 0
    events = [line.split("  ", 1)[1] for line in said[:-2]]
    assert events == [
        "find-claims: call 1, 12 s, 85 tokens written",
        "find-claims: call 2, 600 s, cut at the call limit",
        "find-claims: purpose.toml accepted",
        "find-claims: candidates.toml sent back to be fixed",
        "find-claims:   - claims[3]: there is no objective 'objective-004'",
        "find-claims: done",
        "claim-001: claim-001.toml not accepted; the session ended (time_ceiling)",
        "issues: call 1 at medium: accepted",
    ]
    assert said[-2:] == [
        "Done after 9 model calls. Claims: claim-001 apparent support.",
        f"Report: {run / 'report.md'}",
    ]


def test_watch_ends_when_the_audit_died_without_a_result(run):
    said = []
    assert watch(run, said.append, poll=0) == 1
    assert said[-1].startswith("The audit is not running and wrote no result.json")


def test_only_a_live_audit_process_counts_as_running(tmp_path):
    sleeper = stand_in(tmp_path)
    try:
        assert running(tmp_path) == sleeper.pid
    finally:
        sleeper.kill()
        sleeper.wait()
    assert running(tmp_path) is None


def test_stop_ends_the_audit_with_sigterm(tmp_path):
    sleeper = stand_in(tmp_path)
    said = []
    assert stop(tmp_path, said.append) == 0
    assert sleeper.wait(timeout=10) == -signal.SIGTERM
    assert said == [f"Stopping the audit in {tmp_path}; its agent sessions are closing."]


def test_start_returns_once_the_audit_runs_in_its_own_session(tmp_path):
    run = tmp_path / "runs" / "one"
    script = (
        f"import os, pathlib, time; run = pathlib.Path({str(run)!r}); run.mkdir(); "
        "print('starting', flush=True); (run / 'audit.pid').write_text(str(os.getpid())); "
        "time.sleep(60)"
    )
    log = start([sys.executable, "-c", script], run)
    pid = int((run / "audit.pid").read_text())
    try:
        assert log == tmp_path / "runs" / "one.log"
        assert os.getsid(pid) != os.getsid(0)
        assert log.read_text() == "starting\n"
    finally:
        os.kill(pid, signal.SIGKILL)


def test_start_says_why_an_audit_did_not_start(tmp_path):
    with pytest.raises(RuntimeError, match="The audit did not start: no key"):
        start([sys.executable, "-c", "import sys; sys.exit('no key')"], tmp_path / "run")


def test_without_a_process_table_a_live_process_counts_as_running(tmp_path, monkeypatch):
    monkeypatch.setattr(progress, "PROC", tmp_path / "no-proc")
    sleeper = stand_in(tmp_path)
    assert running(tmp_path) == sleeper.pid
    sleeper.kill()
    sleeper.wait()
    assert running(tmp_path) is None


def test_a_process_that_only_reuses_the_audit_s_pid_does_not_count(tmp_path):
    write_pid(tmp_path / "audit.pid")
    assert running(tmp_path) == os.getpid()
    (tmp_path / "audit.pid").write_text(f"{os.getpid()} 1\n")
    assert running(tmp_path) is None


def test_the_log_is_found_through_the_latest_link(tmp_path):
    (tmp_path / "runs" / "one").mkdir(parents=True)
    (tmp_path / "runs" / "latest").symlink_to("one")
    assert log_of(tmp_path / "runs" / "latest") == (tmp_path / "runs" / "one.log").resolve()


def test_a_stopped_audit_says_so(run):
    result = {"stopped": True, "record": {"written": False, "error": "x"}, "audit_calls": 3}
    (run / "result.json").write_text(json.dumps(result))
    said = []
    assert watch(run, said.append, poll=0) == 1
    assert said[-2:] == [
        "Stopped on request; what was finished is in the run folder.",
        "Ended without a record after 3 model calls: x.",
    ]
