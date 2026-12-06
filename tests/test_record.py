"""The checked files of a run become the audit record, with every cited text taken from a file."""

import json
import shutil

import pytest
from toy import ASSESSMENT, CANDIDATES, PURPOSE, SELECTION, release, run_folder

from model_audit.record import AssemblyError, AuditRecord, assemble
from model_audit.report import render_report

STEP_ONE = {"purpose.toml": PURPOSE, "candidates.toml": CANDIDATES, "selection.toml": SELECTION}


@pytest.fixture
def toy(tmp_path):
    return release(tmp_path)


def read(run) -> AuditRecord:
    record, _ = assemble(run, "pi test")
    return AuditRecord.model_validate_json(record.model_dump_json())


def test_checked_files_become_a_valid_audit_record_and_report(toy, tmp_path):
    run = run_folder(tmp_path, STEP_ONE, {"claim-001.toml": ASSESSMENT}, toy)
    events = {
        "type": "tool_execution_start",
        "toolName": "read",
        "args": {"path": "/bundle/model.py"},
    }
    (run / "claims" / "claim-001" / "events.jsonl").write_text(json.dumps(events) + "\n")
    audit = read(run)
    assert [claim.status for claim in audit.claims] == ["apparent_support"]
    assert (audit.purpose, audit.document_type) == (
        "A toy model of two policies.",
        "model_description",
    )
    assert [o.objective_id for o in audit.objectives] == ["objective-001"]
    [claim] = audit.claims
    assert (claim.selection_rank, claim.why_fundamental) == (1, "It is the model's answer.")
    assert [c.id for c in claim.claimed_in] == ["claim-001/d1"]
    assert claim.claimed_in[0].text == "Policy A lowers prevalence by 20% across ten seeds."
    statement, condition = claim.rows
    assert [(c.id, c.kind, c.relation) for c in statement.citations] == [
        ("claim-001/c1", "source_code", "supports")
    ]
    assert statement.citations[0].lines == (4, 4)
    assert (condition.row, condition.text) == ("condition 1", "ten seeds")
    assert claim.records == "claims/claim-001"
    assert claim.spend is not None and claim.spend.calls == 1
    assert audit.spend is not None and (audit.spend.calls, audit.spend.cached_input_tokens) == (
        2,
        120,
    )
    assert audit.not_read == ("README.md",) and audit.withheld_from_agent == ("AGENTS.md",)
    report = render_report(audit)
    assert "Policy A lowers prevalence" in report
    assert (
        "Withheld from the agent as instructions for AI coding assistants: `AGENTS.md`." in report
    )
    assert "AGENTS.md" not in report.split("**Read by no step:**")[1].split("\n")[0]


def test_only_the_run_s_own_records_count_and_the_release_folder_is_not_needed(toy, tmp_path):
    run = run_folder(tmp_path, STEP_ONE, {"claim-001.toml": ASSESSMENT}, toy)
    read_event = {"type": "tool_execution_start", "toolName": "read", "args": {"path": "README.md"}}
    (run / "bundle" / "events.jsonl").write_text(json.dumps(read_event) + "\n{not json\n")
    (run / "bundle" / "proxy").mkdir()
    (run / "bundle" / "proxy" / "calls.jsonl").write_text('{"call": 1}\n')
    (run / "claims" / "claim-001" / "events.jsonl").write_text('{"tick": 1, "agent": 3\n')
    points_call = {"call": 1, "seconds": 7.5, "usage": {"prompt_tokens": 5, "completion_tokens": 2}}
    (run / "points" / "proxy").mkdir(parents=True)
    (run / "points" / "proxy" / "calls.jsonl").write_text(json.dumps(points_call) + "\n")
    shutil.rmtree(toy)
    audit = read(run)
    assert "README.md" in audit.not_read
    assert audit.spend is not None and (audit.spend.calls, audit.spend.seconds) == (3, 12.5)


def test_a_claim_without_an_accepted_assessment_is_not_assessed(toy, tmp_path):
    run = run_folder(
        tmp_path, STEP_ONE, {"claim-001.toml": ASSESSMENT.replace("range(10)", "range(12)")}, toy
    )
    outcome = {"accepted": False, "reason": "claim-001.toml not accepted after 3 fix rounds: x"}
    (run / "claims" / "claim-001" / "outcome.json").write_text(json.dumps(outcome))
    [claim] = read(run).claims
    assert (claim.outcome, claim.reason) == ("not_assessed", outcome["reason"])
    assert claim.claimed_in[0].id == "claim-001/d1"


def test_a_claim_never_run_says_so(toy, tmp_path):
    run = run_folder(tmp_path, STEP_ONE, {}, toy)
    [claim] = read(run).claims
    assert claim.outcome == "not_assessed" and "was not written" in (claim.reason or "")


def test_excluded_and_missed_claims_and_open_questions_are_carried(toy, tmp_path):
    candidates = CANDIDATES + CANDIDATES.split("\n", 3)[3].replace("claim-001", "claim-002")
    selection = SELECTION.replace(
        "open_questions = []", "open_questions = ['''Scope unclear.''']"
    ) + (
        '\n[[excluded_claims]]\nclaim_id = "claim-002"\nreason = "redundant"\n'
        "explanation = '''Same as claim-001.'''\n"
    )
    step_one = STEP_ONE | {"candidates.toml": candidates, "selection.toml": selection}
    run = run_folder(tmp_path, step_one, {"claim-001.toml": ASSESSMENT}, toy)
    audit = read(run)
    assert [(u.claim_id, u.reason) for u in audit.unchecked_claims] == [("claim-002", "redundant")]
    assert audit.open_questions == ("Scope unclear.",)


def test_step_one_without_an_accepted_selection_gives_no_record(toy, tmp_path):
    run = run_folder(tmp_path, {"purpose.toml": PURPOSE, "candidates.toml": CANDIDATES}, {}, toy)
    with pytest.raises(AssemblyError, match="selection.toml"):
        assemble(run, "pi test")


def test_a_call_that_reported_no_usage_leaves_the_cached_count_known(toy, tmp_path):
    run = run_folder(tmp_path, STEP_ONE, {"claim-001.toml": ASSESSMENT}, toy)
    refused = {"call": 2, "seconds": 300.2, "usage": None}
    with (run / "find-claims" / "proxy" / "calls.jsonl").open("a") as calls:
        calls.write(json.dumps(refused) + "\n")
    spend = read(run).spend
    assert spend is not None
    assert (spend.calls, spend.input_tokens, spend.cached_input_tokens) == (3, 200, 120)
