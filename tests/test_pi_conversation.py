"""One pi conversation in RPC mode, through the forwarder and the real proxy to a stand-in ASU."""

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from configs import config
from fake_asu import KEY, FakeASU, Reply, stream, tool_call

from model_audit import containers as c
from model_audit.config import Config, Limits, Step
from model_audit.gateway import Budget
from model_audit.pi import Conversation, Settings, write_agent_files

IMAGE = os.environ.get("MODEL_AUDIT_PI_IMAGE", "")
FORWARDER = os.environ.get("MODEL_AUDIT_FORWARDER_IMAGE", "")
pytestmark = pytest.mark.skipif(
    not (IMAGE and FORWARDER),
    reason="Set MODEL_AUDIT_PI_IMAGE and MODEL_AUDIT_FORWARDER_IMAGE to image IDs",
)


@pytest.fixture
def asu():
    fake = FakeASU()
    yield fake
    fake.close()


ROOMY = Limits(calls=10, seconds=300)
CONFIG = config({"steps": {"find_claims": {"calls": 10, "minutes": 5}}})
STEP = CONFIG.steps.find_claims


@pytest.fixture(autouse=True)
def agent(tmp_path):
    write_agent_files(tmp_path / "agent", CONFIG)


def conversation(
    asu, tmp_path, step: Step = STEP, budget=None, name="conversation", chosen: Config = CONFIG
) -> Conversation:
    inputs = tmp_path / "inputs"
    inputs.mkdir(exist_ok=True)
    (inputs / "model.py").write_text("x = 1\n")
    agent = tmp_path / "agent"
    if chosen is not CONFIG:
        agent = tmp_path / "agent-chosen"
        write_agent_files(agent, chosen)
    return Conversation(
        tmp_path / name,
        inputs=inputs,
        agent=agent,
        system="Audit the release.",
        settings=Settings(IMAGE, FORWARDER, chosen, KEY, asu.connect, pi_version="test"),
        step=step,
        budget=budget or Budget(ROOMY),
    )


def limited(calls: int, seconds: float) -> Step:
    return STEP.model_copy(update={"calls": calls, "minutes": seconds / 60})


def texts(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content or [])


def test_two_prompts_share_one_conversation(asu, tmp_path):
    asu.script(Reply(body=stream(text="first answer")), Reply(body=stream(text="second answer")))
    with conversation(asu, tmp_path) as talk:
        first = talk.ask("first question")
        second = talk.ask("second question")
    assert (first.ended_by, first.stop_reason) == (None, "stop")
    assert (second.ended_by, second.stop_reason) == (None, "stop")
    assert len(asu.seen) == 2
    body = json.loads(asu.seen[1]["body"])
    said = [(m["role"], texts(m)) for m in body["messages"] if m["role"] != "system"]
    assert said == [
        ("user", "first question"),
        ("assistant", "first answer"),
        ("user", "second question"),
    ]
    assert (body["model"], body["reasoning_effort"]) == (STEP.model, STEP.reasoning)
    assert body["stream"] is True and body["stream_options"] == {"include_usage": True}
    assert body["max_tokens"] == CONFIG.models[STEP.model].output_tokens
    assert sorted(tool["function"]["name"] for tool in body["tools"]) == sorted(c.TOOLS)
    assert body["messages"][0]["content"] == "Audit the release.\n\n<cwd>\n/bundle\n</cwd>"
    folder = tmp_path / "conversation"
    record = json.loads((folder / "conversation.json").read_text())
    assert (record["ended_by"], record["prompts"], record["calls"]) == ("closed", 2, 2)
    assert record["peak_memory_bytes"] and record["oom_killed"] is False
    assert len((folder / "commands.jsonl").read_text().splitlines()) == 2
    events = [json.loads(line) for line in (folder / "events.jsonl").open()]
    assert sum(event["type"] == "agent_settled" for event in events) == 2
    assert json.loads((folder / "sandbox" / "pi.json").read_text())["open_stdin"] is True
    assert all(KEY.encode() not in f.read_bytes() for f in folder.rglob("*") if f.is_file())


def test_pi_writes_into_its_out_folder(asu, tmp_path):
    asu.script(
        Reply(body=tool_call("write", {"path": "/out/purpose.toml", "content": "a = 1\n"})),
        Reply(body=stream(text="written")),
    )
    with conversation(asu, tmp_path) as talk:
        reply = talk.ask("write the file")
        assert (talk.out / "purpose.toml").read_text() == "a = 1\n"
    assert reply.stop_reason == "stop" and len(asu.seen) == 2


def test_a_reply_at_the_output_cap_is_cut_off(asu, tmp_path):
    asu.answer(Reply(body=stream(text="thinking", finish="length")))
    with conversation(asu, tmp_path) as talk:
        reply = talk.ask("go")
    assert reply.ended_by is None and reply.stop_reason == "length" and reply.cut_off
    assert len(asu.seen) == 1


def test_the_conversation_ends_when_its_proxy_stops(asu, tmp_path):
    with conversation(asu, tmp_path, limited(calls=1, seconds=300)) as talk:
        assert talk.ask("one").ended_by is None
        stopped = talk.ask("two")
        assert stopped.ended_by == "proxy:refused:call_ceiling"
        assert talk.ask("three").ended_by == "proxy:refused:call_ceiling"
    assert len(asu.seen) == 1
    record = json.loads((tmp_path / "conversation" / "conversation.json").read_text())
    assert record["ended_by"] == "proxy:refused:call_ceiling"


def test_a_conversation_is_stopped_at_its_deadline(asu, tmp_path):
    asu.answer(Reply(pause=30))
    began = time.monotonic()
    with conversation(asu, tmp_path, limited(calls=10, seconds=3)) as talk:
        assert talk.ask("go").ended_by == "time_ceiling"
    assert time.monotonic() - began < 25


def test_the_audit_s_time_shortens_a_conversation(asu, tmp_path):
    asu.answer(Reply(pause=30))
    budget = Budget(Limits(calls=10, seconds=3))
    with conversation(asu, tmp_path, budget=budget) as talk:
        assert talk.ask("go").ended_by == "time_ceiling"


def test_conversations_at_once_each_reach_only_their_own_proxy(tmp_path):
    fakes = [FakeASU(), FakeASU()]
    try:
        for number, fake in enumerate(fakes):
            fake.answer(Reply(body=stream(text=f"answer {number}")))
        budget = Budget(ROOMY)

        def talk(number: int):
            with conversation(fakes[number], tmp_path, budget=budget, name=f"c{number}") as one:
                return one.ask(f"question {number}")

        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(talk, [0, 1]))
    finally:
        for fake in fakes:
            fake.close()
    assert all(reply.stop_reason == "stop" for reply in replies)
    for number, fake in enumerate(fakes):
        [seen] = fake.seen
        assert f"question {number}" in seen["body"].decode()
    assert budget.calls == 2


def test_pi_asks_for_its_step_s_model_level_and_output_cap(asu, tmp_path):
    chosen = config(
        {
            "models": {"glm-5-3": {"output_tokens": 8000}},
            "steps": {"check_claim": {"model": "glm-5-3", "reasoning": "high"}},
        }
    )
    step = chosen.steps.check_claim
    with conversation(asu, tmp_path, step, chosen=chosen) as talk:
        assert talk.ask("go").stop_reason == "stop"
        assert (talk.proxy.model, talk.proxy.efforts) == ("glm-5-3", ("high",))
    [seen] = asu.seen
    body = json.loads(seen["body"])
    assert (body["model"], body["reasoning_effort"]) == ("glm-5-3", "high")
    assert body["max_tokens"] == 8000


def test_a_conversation_ended_by_an_error_says_so(asu, tmp_path):
    with pytest.raises(RuntimeError), conversation(asu, tmp_path):
        raise RuntimeError("stopped by the driver")
    record = json.loads((tmp_path / "conversation" / "conversation.json").read_text())
    assert record["ended_by"] == "driver:RuntimeError"
