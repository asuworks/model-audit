"""The chain's fix loop and a whole audit, with a fake conversation that writes scripted files."""

import json
import os
import signal
from collections.abc import Callable
from pathlib import Path

import pytest
from configs import config
from fake_asu import KEY, FakeASU, stream
from fake_asu import Reply as FakeReply
from toy import ASSESSMENT, CANDIDATES, PURPOSE, SELECTION, release

from model_audit.audit import audit
from model_audit.common import digest, sentences
from model_audit.find_claims import check_purpose
from model_audit.pi import Outcome, Reply, Settings, Task, work
from model_audit.quotes import Files

Action = Callable[[Path], Reply]
DONE = Reply(stop_reason="stop")
ROUNDS = 2


def writes(name: str, text: str, reply: Reply = DONE) -> Action:
    def act(out: Path) -> Reply:
        (out / name).write_text(text)
        return reply

    return act


def says(reply: Reply) -> Action:
    return lambda out: reply


class FakeTalk:
    """Plays a script; like a real conversation, it ends once the audit's budget is stopped."""

    def __init__(self, folder: Path, script: list[Action], budget=None) -> None:
        self.folder, self.out, self.script, self.budget = folder, folder / "out", script, budget
        self.messages: list[str] = []

    def __enter__(self) -> "FakeTalk":
        self.out.mkdir(parents=True)
        return self

    def __exit__(self, *_) -> None:
        pass

    def ask(self, message: str) -> Reply:
        self.messages.append(message)
        if self.budget is not None and self.budget.stopped is not None:
            return Reply(ended_by=self.budget.stopped)
        return self.script.pop(0)(self.out)


class Opener:
    """Opens a fake talk per conversation folder, each with its own script."""

    def __init__(self, scripts: dict[str, list[Action]]) -> None:
        self.scripts, self.talks = scripts, {}

    def __call__(self, folder: Path, **settings) -> FakeTalk:
        self.talks[folder.name] = FakeTalk(folder, self.scripts[folder.name], settings["budget"])
        self.talks[folder.name].settings = settings
        return self.talks[folder.name]


@pytest.fixture
def toy(tmp_path):
    return release(tmp_path)


def purpose_task(talk: FakeTalk, files: Files) -> Task:
    return Task("purpose.toml", "Step 1", lambda: check_purpose(talk.out, files))


def run_work(tmp_path, toy, script: list[Action]) -> tuple[Outcome, FakeTalk]:
    files = Files.of_release(toy)
    with FakeTalk(tmp_path / "talk", script) as talk:
        return work(talk, purpose_task(talk, files), ROUNDS), talk


def checks_logged(talk: FakeTalk) -> list[dict]:
    return [json.loads(line) for line in (talk.folder / "checks.jsonl").open()]


def test_a_file_that_passes_is_accepted_at_once(tmp_path, toy):
    outcome, talk = run_work(tmp_path, toy, [writes("purpose.toml", PURPOSE)])
    assert (
        outcome.reason is None and outcome.value.purpose.summary == "A toy model of two policies."
    )
    assert talk.messages == ["Step 1"]
    assert [(line["round"], line["accepted"]) for line in checks_logged(talk)] == [(0, True)]


def test_a_failed_check_goes_back_into_the_conversation(tmp_path, toy):
    broken = PURPOSE.replace("# Toy model", "## Toy model")
    outcome, talk = run_work(
        tmp_path, toy, [writes("purpose.toml", broken), writes("purpose.toml", PURPOSE)]
    )
    assert outcome.reason is None
    correction = talk.messages[1]
    assert correction.startswith("/out/purpose.toml was not accepted. Fix only these items")
    assert 'purpose.citations[0]: "## Toy model" is not in README.md as written' in correction


def test_a_reply_cut_off_before_the_file_is_asked_for_the_file(tmp_path, toy):
    script = [says(Reply(stop_reason="length")), writes("purpose.toml", PURPOSE)]
    outcome, talk = run_work(tmp_path, toy, script)
    assert outcome.reason is None
    assert talk.messages[1] == sentences()["cut_off"].format(file="purpose.toml")


def test_a_file_still_wrong_after_the_fix_rounds_fails(tmp_path, toy):
    broken = writes("purpose.toml", PURPOSE.replace("# Toy model", "## Toy model"))
    outcome, talk = run_work(tmp_path, toy, [broken] * (ROUNDS + 1))
    assert outcome.value is None and len(talk.messages) == ROUNDS + 1
    assert outcome.reason and outcome.reason.startswith(
        f"purpose.toml not accepted after {ROUNDS} fix rounds: purpose.citations[0]"
    )


def test_a_conversation_that_ended_fails_the_task(tmp_path, toy):
    outcome, talk = run_work(tmp_path, toy, [says(Reply(ended_by="time_ceiling"))])
    assert outcome.reason == "purpose.toml: the conversation ended (time_ceiling)"
    assert len(talk.messages) == 1


def test_a_file_written_before_the_conversation_ended_still_counts(tmp_path, toy):
    script = [writes("purpose.toml", PURPOSE, Reply(ended_by="proxy:refused:call_ceiling"))]
    outcome, _ = run_work(tmp_path, toy, script)
    assert outcome.reason is None


POINTS_ANSWER = {
    "points": [
        {
            "point": "The seeds are not stored with the results.",
            "why_it_matters": "The reduction cannot be traced to a run.",
            "to_ask": "Store the per-seed results.",
            "rests_on": ["claim-001/c1"],
            "claims": ["claim-001"],
        }
    ],
    "method_questions": [],
}


@pytest.fixture
def settings():
    fake = FakeASU()
    fake.answer(FakeReply(body=stream(text=json.dumps(POINTS_ANSWER))))
    yield Settings(
        "sha256:" + "0" * 64,
        "sha256:" + "1" * 64,
        config({"audit": {"fix_rounds": ROUNDS}}),
        KEY,
        fake.connect,
        pi_version="test",
    )
    fake.close()


def test_a_whole_audit_runs_every_step_and_writes_the_record(tmp_path, toy, settings):
    opener = Opener(
        {
            "find-claims": [
                writes("purpose.toml", PURPOSE),
                writes("candidates.toml", CANDIDATES),
                writes("selection.toml", SELECTION),
            ],
            "claim-001": [writes("claim-001.toml", ASSESSMENT)],
        }
    )
    run = tmp_path / "audit"
    result = audit(toy, run, settings, opener=opener)
    assert result["find_claims"] == "accepted" and result["claims"] == {"claim-001": "accepted"}
    assert result["record"]["claims"] == {"claim-001": "apparent_support"}
    assert result["points"]["accepted"] and result["audit_calls"] == 1
    written = json.loads((run / "audit.json").read_text())
    assert written["points"][0]["rests_on"] == ["claim-001/c1"]
    assert "The seeds are not stored" in (run / "report.md").read_text()
    finder, checker = opener.talks["find-claims"], opener.talks["claim-001"]
    assert finder.messages[0].startswith("Step 1 of 3") and finder.messages[2].startswith("Step 3")
    system = finder.settings["system"]
    assert "- `README.md`" in system and "- `model.py` (source code)" in system
    assert "AGENTS.md" not in system and not (run / "bundle" / "AGENTS.md").exists()
    assert finder.settings["inputs"] == run / "bundle" == checker.settings["inputs"]
    first = checker.messages[0]
    assert "Purpose of the release: A toy model of two policies." in first
    assert "Objective objective-001 (question, explicit): Does policy A lower prevalence?" in first
    assert "Why it was selected: It is the model's answer." in first
    assert "- `model.py` (source code, 4 lines)" in first and "AGENTS.md" not in first
    assert "[statement] Policy A lowers prevalence by 20% across ten seeds." in checker.messages[0]
    assert "[condition 1] ten seeds" in checker.messages[0]
    assert finder.settings["budget"] is checker.settings["budget"]
    assert finder.settings["step"] == settings.config.steps.find_claims
    assert checker.settings["step"] == settings.config.steps.check_claim
    assert finder.settings["agent"] == run / "agent" == checker.settings["agent"]
    assert json.loads((run / "claims" / "claim-001" / "outcome.json").read_text())["accepted"]
    assert (run / "llm_config.toml").read_text() == settings.config.text
    started = json.loads((run / "run.json").read_text())
    assert started["config_sha256"] == digest(run / "llm_config.toml")
    assert set(started["agent_files"]) == {"models.json", "settings.json"}
    assert started["withheld_for_agents"] == ["AGENTS.md"]
    assert set(started["bundle_files"]) == {"README.md", "model.py"}
    assert "purpose.md.j2" in started["prompts"]
    assert {"audit.json", "report.md", "result.json", "run.json"} <= set(
        json.loads((run / "manifest.json").read_text())
    )


def test_an_audit_stops_after_a_failed_step_one(tmp_path, toy, settings):
    broken = writes("purpose.toml", "document_type = 'other'\n")
    opener = Opener({"find-claims": [broken] * (ROUNDS + 1)})
    result = audit(toy, tmp_path / "audit", settings, opener=opener)
    assert result["find_claims"].startswith(f"purpose.toml not accepted after {ROUNDS} fix rounds")
    assert result["claims"] == {} and result["record"]["written"] is False
    assert "claim-001" not in opener.talks


@pytest.mark.parametrize("sent", [signal.SIGTERM, signal.SIGINT])
def test_sigterm_or_ctrl_c_stops_an_audit_and_seals_its_run(tmp_path, toy, settings, sent):
    def stopped(out: Path) -> Reply:
        os.kill(os.getpid(), sent)
        return DONE

    before = [signal.getsignal(each) for each in (signal.SIGTERM, signal.SIGINT)]
    run = tmp_path / "audit"
    result = audit(toy, run, settings, opener=Opener({"find-claims": [stopped]}))
    assert result["stopped"] is True
    assert result["find_claims"] == "purpose.toml: the conversation ended (stopped)"
    assert result["record"]["written"] is False
    assert json.loads((run / "result.json").read_text()) == result
    assert not (run / "audit.pid").exists() and (run / "manifest.json").is_file()
    assert [signal.getsignal(each) for each in (signal.SIGTERM, signal.SIGINT)] == before
