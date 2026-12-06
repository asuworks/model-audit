"""The points call: one fixed call through its own proxy, accepted only when every item rests on
IDs of the record, with corrections, one retry after a 503 and one at low after a cut."""

import json

import pytest
from configs import config
from fake_asu import KEY, FakeASU, Reply, stream
from toy import ASSESSMENT, CANDIDATES, PURPOSE, SELECTION, release, run_folder

from model_audit.config import Limits
from model_audit.gateway import Budget
from model_audit.pi import Settings
from model_audit.points import points
from model_audit.record import assemble
from model_audit.report import render_report

STEP_ONE = {"purpose.toml": PURPOSE, "candidates.toml": CANDIDATES, "selection.toml": SELECTION}
GOOD = {
    "points": [
        {
            "point": "The ten seeds are not stored with the results.",
            "why_it_matters": "The 20% reduction cannot be traced to a run.",
            "to_ask": "Store the per-seed results.",
            "rests_on": ["claim-001/c1", "claim-001/d1"],
            "claims": ["claim-001"],
        }
    ],
    "method_questions": [{"question": "Are ten seeds enough?", "rests_on": ["claim-001/r1"]}],
}
LOW = {"Content-Type": "text/event-stream", "x-obleth-reasoning-effort": "low"}


@pytest.fixture
def asu():
    fake = FakeASU()
    yield fake
    fake.close()


@pytest.fixture
def record(tmp_path):
    run = run_folder(tmp_path, STEP_ONE, {"claim-001.toml": ASSESSMENT}, release(tmp_path))
    audit, _ = assemble(run, "pi test")
    return audit


def answer(value) -> Reply:
    return Reply(body=stream(text=json.dumps(value)))


def ask_for_points(record, asu, tmp_path, budget=None, changes=None):
    settings = Settings(
        "pi-image", "forwarder-image", config(changes), KEY, asu.connect, pi_version="test"
    )
    budget = budget or Budget(Limits(calls=150, seconds=4 * 3600))
    return points(record, tmp_path / "points", settings, budget)


def attempts(tmp_path) -> list[dict]:
    return [json.loads(line) for line in (tmp_path / "points" / "attempts.jsonl").open()]


def test_an_answer_resting_on_the_record_is_accepted(record, asu, tmp_path):
    asu.answer(answer(GOOD))
    changes = {
        "models": {"glm-5-3": {"output_tokens": 8000}},
        "steps": {"issues_for_authors": {"model": "glm-5-3"}},
    }
    audit, outcome = ask_for_points(record, asu, tmp_path, changes=changes)
    assert outcome == {
        "accepted": True,
        "reason": None,
        "effort": "medium",
        "points": 1,
        "method_questions": 1,
    }
    assert audit.points[0].rests_on == ("claim-001/c1", "claim-001/d1")
    [seen] = asu.seen
    body = json.loads(seen["body"])
    assert (body["model"], body["max_tokens"]) == ("glm-5-3", 8000)
    assert (body["reasoning_effort"], body["temperature"]) == ("medium", 0)
    assert body["response_format"]["json_schema"]["strict"] is True
    assert "[claim-001/c1]" in body["messages"][1]["content"]
    assert "The ten seeds are not stored" in render_report(audit)
    assert json.loads((tmp_path / "points" / "outcome.json").read_text())["accepted"]
    assert (tmp_path / "points" / "proxy" / "001" / "request.json").is_file()


def test_an_unknown_reference_goes_back_as_a_correction(record, asu, tmp_path):
    wrong = json.loads(json.dumps(GOOD))
    wrong["points"][0]["rests_on"] = ["claim-009/c1"]
    asu.script(answer(wrong), answer(GOOD))
    audit, outcome = ask_for_points(record, asu, tmp_path)
    assert outcome["accepted"] and len(asu.seen) == 2
    retry = json.loads(asu.seen[1]["body"])["messages"]
    assert retry[2] == {"role": "assistant", "content": json.dumps(wrong)}
    assert retry[3]["content"].startswith("Your answer was not accepted.")
    assert "there is no item 'claim-009/c1' in the message" in retry[3]["content"]
    assert [line["action"] for line in attempts(tmp_path)] == ["rejected (1 problems)", "accepted"]


def test_a_call_cut_at_its_limit_is_asked_again_at_low(record, asu, tmp_path):
    asu.script(Reply(pause=3), Reply(headers=LOW, body=stream(text=json.dumps(GOOD))))
    audit, outcome = ask_for_points(record, asu, tmp_path, changes={"audit": {"call_seconds": 1}})
    assert outcome["accepted"] and outcome["effort"] == "low"
    efforts = [json.loads(seen["body"])["reasoning_effort"] for seen in asu.seen]
    assert efforts == ["medium", "low"]
    assert attempts(tmp_path)[0]["proxy_reason"] == "call_timeout"
    assert attempts(tmp_path)[0]["action"] == "cut at the call limit; asked again at low"


def test_a_call_cut_before_any_reply_is_asked_again_at_low(record, asu, tmp_path):
    asu.script(Reply(wait=3), Reply(headers=LOW, body=stream(text=json.dumps(GOOD))))
    _, outcome = ask_for_points(record, asu, tmp_path, changes={"audit": {"call_seconds": 1}})
    assert outcome["accepted"] and outcome["effort"] == "low"
    first = attempts(tmp_path)[0]
    assert (first["status"], first["proxy_reason"]) == (502, "call_timeout")


def test_a_503_is_asked_again_once(record, asu, tmp_path):
    busy = Reply(status=503, headers={"Content-Type": "application/json"}, body=b'{"error":{}}')
    asu.script(busy, answer(GOOD))
    _, outcome = ask_for_points(record, asu, tmp_path)
    assert outcome["accepted"] and len(asu.seen) == 2
    asu.script(busy, busy)
    _, outcome = ask_for_points(record, asu, tmp_path / "again")
    assert not outcome["accepted"] and "status 503" in outcome["reason"]


def test_an_answer_never_accepted_leaves_the_reason_in_the_report(record, asu, tmp_path):
    asu.answer(Reply(body=stream(text="not JSON")))
    audit, outcome = ask_for_points(record, asu, tmp_path, changes={"audit": {"fix_rounds": 2}})
    assert outcome["reason"] == "not accepted after 2 corrections" and len(asu.seen) == 3
    assert audit.points == () and audit.points_reason == outcome["reason"]
    assert "The points could not be written (not accepted after 2 corrections)" in render_report(
        audit
    )


def test_the_audit_budget_bounds_the_points_call(record, asu, tmp_path):
    budget = Budget(Limits(calls=0, seconds=3600))
    _, outcome = ask_for_points(record, asu, tmp_path, budget=budget)
    assert outcome["reason"] == "call 1 failed: status 403, refused:audit_call_ceiling"
    assert asu.seen == []
