"""Whole audits: pi in its real containers, through the forwarder and proxy, to a stand-in ASU."""

import json
import os
import signal
import threading
import time

import pytest
from configs import config
from fake_asu import KEY, FakeASU, Reply, stream, tool_call
from toy import ASSESSMENT, CANDIDATES, PURPOSE, SELECTION, release

from model_audit import containers as c
from model_audit.audit import audit
from model_audit.config import Config
from model_audit.pi import Settings

IMAGE = os.environ.get("MODEL_AUDIT_PI_IMAGE", "")
FORWARDER = os.environ.get("MODEL_AUDIT_FORWARDER_IMAGE", "")
VERSION = c.pi_version(IMAGE) if IMAGE else ""
pytestmark = pytest.mark.skipif(
    not (IMAGE and FORWARDER),
    reason="Set MODEL_AUDIT_PI_IMAGE and MODEL_AUDIT_FORWARDER_IMAGE to image IDs",
)
WRITTEN = {
    "purpose.toml": PURPOSE,
    "candidates.toml": CANDIDATES,
    "selection.toml": SELECTION,
    "claim-001.toml": ASSESSMENT,
}


def whole_audit(tmp_path, chosen: Config):
    """The result, the run folder, and the body of every call ASU received."""
    toy = release(tmp_path)
    asu = FakeASU()
    for name, text in WRITTEN.items():
        asu.script(
            Reply(body=tool_call("write", {"path": f"/out/{name}", "content": text})),
            Reply(body=stream(text="written")),
        )
    asu.script(Reply(body=stream(text=json.dumps({"points": [], "method_questions": []}))))
    run = tmp_path / "audit"
    try:
        settings = Settings(IMAGE, FORWARDER, chosen, KEY, asu.connect, pi_version=VERSION)
        result = audit(toy, run, settings)
    finally:
        asu.close()
    return result, run, [json.loads(seen["body"]) for seen in asu.seen]


def test_a_whole_chained_audit_through_real_containers(tmp_path):
    result, run, bodies = whole_audit(tmp_path, config())
    assert result["find_claims"] == "accepted" and result["claims"] == {"claim-001": "accepted"}
    assert result["record"]["claims"] == {"claim-001": "apparent_support"}
    assert result["points"]["accepted"] and result["points"]["points"] == 0
    assert result["audit_calls"] == 9 == len(bodies)
    for folder in (run / "find-claims", run / "claims" / "claim-001"):
        record = json.loads((folder / "conversation.json").read_text())
        assert record["ended_by"] == "closed" and record["oom_killed"] is False
    assert (run / "claims" / "claim-001" / "out" / "claim-001.toml").read_text() == ASSESSMENT
    assert all(KEY.encode() not in f.read_bytes() for f in run.rglob("*") if f.is_file())
    assert json.loads((run / "run.json").read_text())["pi_version"] == VERSION
    assert f"pi {VERSION} with read" in (run / "report.md").read_text()


def test_each_step_runs_on_the_model_and_level_it_is_given(tmp_path):
    chosen = config(
        {
            "steps": {
                "find_claims": {"model": "glm-5-3", "reasoning": "high"},
                "check_claim": {"model": "kimi-k3-1-pro", "reasoning": "low"},
                "issues_for_authors": {"model": "glm-5-3", "reasoning": "medium"},
            }
        }
    )
    result, run, bodies = whole_audit(tmp_path, chosen)
    assert result["claims"] == {"claim-001": "accepted"} and result["points"]["accepted"]
    asked = [(body["model"], body["reasoning_effort"]) for body in bodies]
    assert asked == [("glm-5-3", "high")] * 6 + [("kimi-k3-1-pro", "low")] * 2 + [
        ("glm-5-3", "medium")
    ]
    assert (
        "claims found by glm-5-3 at high reasoning, each claim checked by kimi-k3-1-pro at low "
        "reasoning, issues for the authors drafted by glm-5-3 at medium reasoning"
    ) in (run / "report.md").read_text()


def test_sigterm_during_the_claim_checks_ends_every_session_at_once(tmp_path):
    toy = release(tmp_path)
    asu = FakeASU()
    for name, text in list(WRITTEN.items())[:3]:
        asu.script(
            Reply(body=tool_call("write", {"path": f"/out/{name}", "content": text})),
            Reply(body=stream(text="written")),
        )
    asu.answer(Reply(pause=120))

    def stop_during_the_claim():
        while len(asu.seen) < 7:
            time.sleep(0.1)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=stop_during_the_claim, daemon=True).start()
    run, began = tmp_path / "audit", time.monotonic()
    try:
        settings = Settings(IMAGE, FORWARDER, config(), KEY, asu.connect, pi_version=VERSION)
        result = audit(toy, run, settings)
    finally:
        asu.close()
    assert result["stopped"] is True and time.monotonic() - began < 90
    assert result["claims"] == {"claim-001": "claim-001.toml: the conversation ended (stopped)"}
    session = run / "claims" / "claim-001"
    assert json.loads((session / "conversation.json").read_text())["ended_by"] == "stopped"
    cut = json.loads((session / "proxy" / "calls.jsonl").read_text().splitlines()[-1])
    assert cut["reason"] == "stopped"
    assert result["record"]["written"] is True
    assert result["record"]["claims"] == {"claim-001": result["claims"]["claim-001"]}
    assert not (run / "audit.pid").exists() and (run / "manifest.json").is_file()
