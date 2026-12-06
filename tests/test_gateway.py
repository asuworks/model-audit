"""The proxy adds the key, records each exchange exactly and stops where agreed."""

import gzip
import http.client
import json
import os
import tempfile
import threading
import time
from pathlib import Path

import pytest
from fake_asu import KEY, FakeASU, Reply, call, request, stream

from model_audit.config import Limits
from model_audit.gateway import Budget, Proxy, credential

ROOMY = Limits(calls=100, seconds=300)


@pytest.fixture
def asu():
    fake = FakeASU()
    yield fake
    fake.close()


@pytest.fixture
def start(asu, tmp_path):
    proxies = []
    sockets = Path(tempfile.mkdtemp(prefix="model-audit-", dir=os.environ.get("XDG_RUNTIME_DIR")))

    def start(*, ceiling=ROOMY, budget=None, efforts=("medium",), **settings) -> tuple[Proxy, str]:
        settings = {"model": "glm-5-2", "call_seconds": 600, **settings}
        proxy = Proxy(
            KEY,
            tmp_path / f"records-{len(proxies)}",
            efforts=efforts,
            connect=asu.connect,
            ceiling=ceiling,
            budget=budget or Budget(ROOMY),
            **settings,
        )
        path = str(sockets / f"{len(proxies)}.sock")
        proxy.serve(Path(path))
        proxies.append(proxy)
        return proxy, path

    yield start
    for proxy in proxies:
        proxy.close()
    sockets.rmdir()


def lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def no_key_on_disk(records: Path) -> bool:
    files = [file for file in records.rglob("*") if file.is_file()]
    return all(KEY.encode() not in file.read_bytes() for file in files)


def test_a_call_is_forwarded_with_the_key_and_recorded_exactly(asu, start):
    proxy, path = start()
    body = request()
    status, headers, reply = call(path, body)
    assert (status, reply) == (200, stream())
    assert headers["Content-Type"] == "text/event-stream"
    [seen] = asu.seen
    assert seen["body"] == body
    assert seen["headers"]["authorization"] == "Bearer " + KEY
    assert seen["headers"]["x-obleth-boons"] == "off"
    assert seen["headers"]["accept-encoding"] == "identity"
    folder = proxy.records / "001"
    assert (folder / "request.json").read_bytes() == body
    assert (folder / "response.raw").read_bytes() == stream()
    assert not (folder / "response.decoded").exists()
    [line] = lines(proxy.records / "calls.jsonl")
    assert line["status"] == 200 and line["complete"] is True
    assert line["usage"] == {"prompt_tokens": 10, "completion_tokens": 1, "total_tokens": 11}
    assert line["headers"]["x-obleth-reasoning-effort"] == "medium"
    assert line["headers"]["x-request-id"] == "r1"
    assert proxy.stopped is None
    assert no_key_on_disk(proxy.records)


def test_a_gzipped_reply_reaches_pi_decoded(asu, start):
    packed = gzip.compress(stream())
    headers = {**Reply().headers, "Content-Encoding": "gzip"}
    asu.answer(Reply(headers=headers, body=packed))
    proxy, path = start()
    status, received_headers, reply = call(path, request())
    assert (status, reply) == (200, stream())
    assert "Content-Encoding" not in received_headers
    assert (proxy.records / "001" / "response.raw").read_bytes() == packed
    assert (proxy.records / "001" / "response.decoded").read_bytes() == stream()
    assert proxy.stopped is None


@pytest.mark.parametrize(
    ("method", "url", "body", "reason"),
    [
        ("GET", "/v1/models", b"", "method"),
        ("POST", "/v1/embeddings", request(), "path_or_body"),
        ("POST", "/v1/chat/completions", request(model="deepseek"), "model"),
        ("POST", "/v1/chat/completions", request(reasoning_effort="low"), "reasoning_effort"),
        (
            "POST",
            "/v1/chat/completions",
            request(tools=[{"type": "function", "function": {"name": "bash"}}]),
            "tools",
        ),
        ("POST", "/v1/chat/completions", b"not json", "request_not_json"),
    ],
)
def test_a_request_outside_the_agreement_is_refused_and_stops_the_run(
    asu, start, method, url, body, reason
):
    proxy, path = start()
    status, _, _ = call(path, body, method=method, url=url)
    assert status == 403
    assert asu.seen == []
    assert lines(proxy.records / "refused.jsonl")[0]["reason"] == reason
    assert proxy.stopped == "refused:" + reason
    status, _, reply = call(path, request())
    assert status == 403 and b"stopped:refused:" + reason.encode() in reply
    assert asu.seen == []


def test_call_101_is_refused(asu, start):
    proxy, path = start(ceiling=Limits(calls=2, seconds=300))
    assert [call(path, request())[0] for _ in range(3)] == [200, 200, 403]
    assert len(asu.seen) == 2
    assert proxy.stopped == "refused:call_ceiling"


def test_a_call_after_the_time_ceiling_is_refused(asu, start):
    proxy, path = start(ceiling=Limits(calls=100, seconds=0.2))
    time.sleep(0.3)
    assert call(path, request())[0] == 403
    assert asu.seen == []
    assert proxy.stopped == "refused:time_ceiling"


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (Reply(body=stream(usage=False)), "no_usage_in_stream"),
        (
            Reply(
                headers={"Content-Type": "application/json", "x-obleth-reasoning-effort": "medium"},
                body=b"{}",
            ),
            "reply_not_a_stream",
        ),
        (
            Reply(
                headers={"Content-Type": "text/event-stream", "x-obleth-reasoning-effort": "low"}
            ),
            "served_reasoning_effort",
        ),
    ],
)
def test_a_reply_outside_the_agreement_is_passed_on_and_stops_the_run(asu, start, reply, reason):
    asu.answer(reply)
    proxy, path = start()
    status, _, received = call(path, request())
    assert (status, received) == (200, reply.body)
    assert proxy.stopped == reason
    assert call(path, request())[0] == 403
    assert len(asu.seen) == 1


def test_an_error_from_asu_is_passed_on_without_stopping(asu, start):
    error = b'{"error": {"message": "streaming is not supported"}}'
    asu.answer(Reply(status=400, headers={"Content-Type": "application/json"}, body=error))
    proxy, path = start()
    status, _, received = call(path, request())
    assert (status, received) == (400, error)
    [line] = lines(proxy.records / "calls.jsonl")
    assert line["status"] == 400 and line["usage"] is None
    assert proxy.stopped is None


def test_a_call_is_cut_at_its_timeout(asu, start):
    asu.answer(Reply(pause=2))
    proxy, path = start(call_seconds=0.5)
    status, _, received = call(path, request())
    assert (status, received) == (200, b"")
    [line] = lines(proxy.records / "calls.jsonl")
    assert line["reason"] == "call_timeout" and line["complete"] is False
    assert line["seconds"] < 1.5
    assert proxy.stopped is None
    asu.answer(Reply())
    assert call(path, request())[0] == 200


def test_a_reply_that_contains_the_key_is_never_saved(asu, start):
    asu.answer(Reply(echo_key=True))
    proxy, path = start()
    _, _, received = call(path, request())
    assert KEY.encode() not in received
    assert not (proxy.records / "001" / "response.raw").exists()
    assert proxy.stopped == "credential_in_reply"
    assert no_key_on_disk(proxy.records)


def test_asu_unreachable_gives_pi_a_502(tmp_path):
    def nowhere(timeout):
        return http.client.HTTPConnection("127.0.0.1", 9, timeout=timeout)

    proxy = Proxy(
        KEY,
        tmp_path / "records-x",
        model="glm-5-2",
        efforts=("medium",),
        connect=nowhere,
        ceiling=ROOMY,
        budget=Budget(ROOMY),
        call_seconds=600,
    )
    sockets = Path(tempfile.mkdtemp(prefix="model-audit-", dir=os.environ.get("XDG_RUNTIME_DIR")))
    try:
        proxy.serve(sockets / "x.sock")
        status, _, _ = call(str(sockets / "x.sock"), request())
    finally:
        proxy.close()
        sockets.rmdir()
    assert status == 502
    [line] = lines(proxy.records / "calls.jsonl")
    assert line["reason"] == "upstream:ConnectionRefusedError"


def test_a_proxy_set_for_one_model_refuses_the_other(asu, start):
    proxy, path = start(model="glm-5-3")
    assert call(path, request(model="glm-5-3"))[0] == 200
    assert call(path, request(model="glm-5-2"))[0] == 403
    assert proxy.stopped == "refused:model"


def test_proxies_sharing_a_budget_stop_at_the_audit_s_ceiling(asu, start):
    budget = Budget(Limits(calls=3, seconds=300))
    first, first_path = start(budget=budget)
    second, second_path = start(budget=budget)
    assert [call(first_path, request())[0] for _ in range(2)] == [200, 200]
    assert [call(second_path, request())[0] for _ in range(2)] == [200, 403]
    assert len(asu.seen) == 3 and budget.calls == 3
    assert second.stopped == "refused:audit_call_ceiling" and first.stopped is None
    assert call(first_path, request())[0] == 403
    assert first.stopped == "refused:audit_call_ceiling"


def test_a_refused_request_uses_none_of_the_audit_s_calls(asu, start):
    budget = Budget(ROOMY)
    _, path = start(budget=budget)
    assert call(path, request(model="deepseek"))[0] == 403
    assert budget.calls == 0


def test_a_call_after_the_audit_s_time_is_refused(asu, start):
    proxy, path = start(budget=Budget(Limits(calls=100, seconds=0.2)))
    time.sleep(0.3)
    assert call(path, request())[0] == 403
    assert asu.seen == [] and proxy.stopped == "refused:audit_time_ceiling"


def test_a_proxy_allows_only_its_levels_and_the_one_served_must_match(asu, start):
    asu.answer(
        Reply(headers={"Content-Type": "text/event-stream", "x-obleth-reasoning-effort": "low"})
    )
    proxy, path = start(efforts=("medium", "low"))
    assert call(path, request(reasoning_effort="low"))[0] == 200
    assert proxy.stopped is None
    assert call(path, request(reasoning_effort="medium"))[0] == 200
    assert proxy.stopped == "served_reasoning_effort"
    other, other_path = start(efforts=("medium", "low"))
    assert call(other_path, request(reasoning_effort="high"))[0] == 403
    assert other.stopped == "refused:reasoning_effort"


def test_the_key_comes_from_the_environment_or_the_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("ASU_RC_API_KEY", raising=False)
    monkeypatch.delenv("ASU_RC_API_BASE_URL", raising=False)
    env = tmp_path / ".env"
    env.write_text("ASU_RC_API_KEY=from-file\nASU_RC_API_BASE_URL=https://openai.rc.asu.edu/v1\n")
    assert credential(env) == "from-file"
    monkeypatch.setenv("ASU_RC_API_KEY", "from-environment")
    assert credential(env) == "from-environment"
    monkeypatch.delenv("ASU_RC_API_KEY")
    with pytest.raises(ValueError, match="copy .env.example to .env"):
        credential(tmp_path / "missing.env")
    env.write_text("ASU_RC_API_KEY=k\nASU_RC_API_BASE_URL=https://elsewhere.example/v1\n")
    with pytest.raises(ValueError, match="Only the documented ASU endpoint"):
        credential(env)


def test_a_stopped_budget_refuses_every_proxy(asu, start):
    budget = Budget(ROOMY)
    proxy, path = start(budget=budget)
    budget.stop("stopped")
    assert call(path, request())[0] == 403
    assert asu.seen == [] and proxy.stopped == "refused:stopped"


def calling(path: str) -> tuple[threading.Thread, list]:
    """A call made in the background, so the test can act while it waits on ASU."""
    replies: list = []
    caller = threading.Thread(target=lambda: replies.append(call(path, request())))
    caller.start()
    return caller, replies


def waiting(proxy: Proxy) -> None:
    while not (proxy.records / "001" / "request.json").is_file():
        time.sleep(0.02)


def test_closing_a_proxy_cuts_its_call_and_records_it_before_returning(asu, start):
    asu.answer(Reply(pause=30))
    proxy, path = start()
    caller, _ = calling(path)
    waiting(proxy)
    began = time.monotonic()
    proxy.close()
    assert time.monotonic() - began < 10
    [line] = lines(proxy.records / "calls.jsonl")
    assert (line["reason"], line["complete"]) == ("closed", False)
    caller.join(timeout=10)
    assert not caller.is_alive()


def test_a_stopped_audit_cuts_the_calls_under_way(asu, start):
    asu.answer(Reply(pause=30))
    budget = Budget(ROOMY)
    proxy, path = start(budget=budget)
    caller, replies = calling(path)
    waiting(proxy)
    budget.stop("stopped")
    budget.cut()
    caller.join(timeout=10)
    assert not caller.is_alive() and replies[0][0] == 200
    assert lines(proxy.records / "calls.jsonl")[0]["reason"] == "stopped"
    assert call(path, request())[0] == 403
