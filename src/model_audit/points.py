"""Step 5: one fixed call for the points to raise with the authors and the open questions about
method, answered in an enforced JSON form and accepted only when every item rests on IDs of the
record.

The call goes through its own proxy like a pi conversation, so it is recorded exactly. A rejected
answer goes back with what to fix; a 503 is retried once; a call cut at the call limit is retried
once at the step's retry level.
"""

import json
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from pydantic import Field, ValidationError

from model_audit.common import Record, Text, now, render, say, whole, write_json
from model_audit.gateway import Budget, Proxy, ask
from model_audit.pi import Settings
from model_audit.record import AuditRecord, CitedText, MethodQuestion, Point, notes

SHOWN_CHARACTERS = 300


class PointForm(Record):
    point: Text = Field(description="One sentence: what the reviewer should raise.")
    why_it_matters: Text = Field(
        description="One or two sentences: which results or claims it affects, and how."
    )
    to_ask: Text = Field(description="One sentence: what the authors should do or explain.")
    rests_on: tuple[Text, ...] = Field(
        min_length=1,
        description="The IDs in brackets of the items that show the point, such as "
        "claim-001/c3, claim-001/a1 or q2; for a mismatch, both sides.",
    )
    claims: tuple[Text, ...] = Field(
        description="The claim IDs it touches; empty when it touches every result."
    )


class MethodQuestionForm(Record):
    question: Text = Field(
        description="One question about method that the documentation leaves to the "
        "reviewer's judgement."
    )
    rests_on: tuple[Text, ...] = Field(
        min_length=1, description="The IDs in brackets of the items it rests on."
    )


class PointsForm(Record):
    points: tuple[PointForm, ...] = Field(
        max_length=10,
        description="At most 10 points to raise with the authors, the most important first; "
        "empty when there is none.",
    )
    method_questions: tuple[MethodQuestionForm, ...] = Field(
        max_length=6, description="At most 6 open questions about method; empty when there is none."
    )


def schema(form: type[Record]) -> dict:
    """The form as the provider enforces it: definitions in place, no titles, whitespace rules
    left to the validation afterwards."""
    raw = form.model_json_schema()
    definitions = raw.pop("$defs", {})

    def inline(value):
        if isinstance(value, dict):
            if "$ref" in value:
                return inline(definitions[value["$ref"].rsplit("/", 1)[-1]])
            return {
                key: inline(item)
                for key, item in value.items()
                if not (key == "title" and isinstance(item, str))
                and not (key == "pattern" and item == r"\S")
            }
        if isinstance(value, list):
            return [inline(item) for item in value]
        return value

    result = inline(raw)
    assert isinstance(result, dict)
    return result


def shown(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= SHOWN_CHARACTERS else flat[:SHOWN_CHARACTERS] + " [cut]"


def place(cited: CitedText) -> str:
    first, last = cited.lines
    where = f"{cited.path}:{first}" if first == last else f"{cited.path}:{first}-{last}"
    return where + (f", columns {cited.columns[0]}-{cited.columns[1]}" if cited.columns else "")


def message(audit: AuditRecord) -> str:
    """Everything the audit established, each item with its ID, and the answer form."""
    claims = []
    for claim in sorted(audit.claims, key=lambda item: item.selection_rank):
        outcome = (
            claim.status.replace("_", " ") if claim.status else f"not assessed ({claim.reason})"
        )
        claim_notes = [
            SimpleNamespace(id=f"{claim.claim_id}/{key}{number}", kind=kind, text=text)
            for key, kind, items in (
                ("a", "ambiguity in the documentation", claim.documentation_notes.ambiguities),
                (
                    "l",
                    "limit of the support the documentation reports",
                    claim.documentation_notes.support_limitations,
                ),
                ("m", "limitation the check recorded", claim.limitations),
            )
            for number, text in enumerate(items, 1)
        ]
        claims.append(
            SimpleNamespace(
                claim_id=claim.claim_id,
                rank=claim.selection_rank,
                outcome=outcome,
                statement=claim.statement,
                claimed_in=[
                    SimpleNamespace(id=item.id, place=place(item), text=shown(item.text))
                    for item in claim.claimed_in
                ],
                notes=claim_notes,
                rows=[
                    SimpleNamespace(
                        id=f"{claim.claim_id}/r{number}",
                        row=row.row,
                        finding=(
                            "misstated by extraction (an error of this audit, not of the authors)"
                            if row.finding == "misstated"
                            else row.finding.replace("_", " ")
                        ),
                        because=row.because,
                        citations=[
                            SimpleNamespace(
                                id=item.id,
                                place=place(item),
                                kind=item.kind,
                                relation=item.relation,
                                text=shown(item.text),
                            )
                            for item in row.citations
                        ],
                    )
                    for number, row in enumerate(claim.rows)
                ],
            )
        )
    return render(
        "points_message",
        purpose=SimpleNamespace(
            document_type=audit.document_type,
            summary=audit.purpose,
            objectives=audit.objectives,
        ),
        claims=claims,
        files=[
            SimpleNamespace(
                path=item.path,
                kind=item.kind.replace("_", " "),
                unread=item.path in audit.not_read,
            )
            for item in audit.files
        ],
        questions=[
            SimpleNamespace(id=f"q{number}", text=text)
            for number, text in enumerate(audit.open_questions, 1)
        ],
        form=json.dumps(schema(PointsForm), indent=2, ensure_ascii=False),
    )


def problems_of(audit: AuditRecord, answer: str) -> tuple[PointsForm | None, list[str]]:
    """The answer as its form, or what must be fixed in it."""
    try:
        draft = PointsForm.model_validate_json(answer)
    except ValidationError as error:
        return None, [
            say(
                "record_rule",
                where=".".join(str(part) for part in item["loc"]) or "answer",
                rule=item["msg"],
            )
            for item in error.errors(include_url=False, include_input=False)
        ]
    known = notes(audit)
    claim_ids = [claim.claim_id for claim in audit.claims]
    found = []
    for kind, items in (("points", draft.points), ("method_questions", draft.method_questions)):
        for number, item in enumerate(items):
            where = f"{kind}[{number}]"
            found += [
                say("unknown_reference", where=where, reference=repr(reference))
                for reference in item.rests_on
                if reference not in known
            ]
            found += [
                say("unknown_claim", where=where, claim=repr(claim), claims=", ".join(claim_ids))
                for claim in getattr(item, "claims", ())
                if claim not in claim_ids
            ]
    return (None, found) if found else (draft, [])


def points(
    audit: AuditRecord, folder: Path, settings: Settings, budget: Budget
) -> tuple[AuditRecord, dict]:
    """The audit with its points to raise, or with the reason they are missing."""
    step, rounds = settings.config.steps.issues_for_authors, settings.config.audit.fix_rounds
    folder.mkdir(parents=True, exist_ok=False)
    proxy = Proxy(
        settings.key,
        folder / "proxy",
        model=step.model,
        efforts=(step.reasoning, step.retry_reasoning),
        ceiling=step.limits,
        budget=budget,
        call_seconds=settings.config.audit.call_seconds,
        connect=settings.connect,
    )
    sockets = Path(tempfile.mkdtemp(prefix="model-audit-", dir=os.environ.get("XDG_RUNTIME_DIR")))
    asked = [
        {"role": "system", "content": whole("points")},
        {"role": "user", "content": message(audit)},
    ]
    messages = list(asked)
    effort, lowered, retried, corrections = step.reasoning, False, False, 0
    found: PointsForm | None = None
    reason: str | None = None
    try:
        proxy.serve(sockets / "proxy.sock")
        for attempt in range(1, step.calls + 1):
            body = {
                "model": step.model,
                "reasoning_effort": effort,
                "temperature": 0,
                "max_tokens": settings.config.models[step.model].output_tokens,
                "stream": True,
                "stream_options": {"include_usage": True},
                "messages": messages,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "points", "strict": True, "schema": schema(PointsForm)},
                },
            }
            exchange = ask(sockets / "proxy.sock", proxy, body)
            problems: list[str] = []
            if exchange.reason == "call_timeout" and not lowered:
                effort, lowered = step.retry_reasoning, True
                action = f"cut at the call limit; asked again at {effort}"
            elif exchange.status == 503 and not retried:
                action, retried = "ASU unavailable (503); asked again", True
            elif exchange.status != 200 or exchange.reason is not None:
                action = reason = (
                    f"call {attempt} failed: status {exchange.status}, {exchange.reason}"
                )
            else:
                if exchange.finish == "length":
                    problems = [say("reply_cut_off")]
                elif exchange.finish != "stop":
                    problems = [say("reply_unfinished", finish=exchange.finish)]
                else:
                    found, problems = problems_of(audit, exchange.content)
                if found is not None:
                    action = "accepted"
                elif corrections >= rounds:
                    action = reason = f"not accepted after {rounds} corrections"
                else:
                    corrections += 1
                    action = f"rejected ({len(problems)} problems)"
                    messages = [
                        *asked,
                        {"role": "assistant", "content": exchange.content},
                        {"role": "user", "content": render("points_rejection", problems=problems)},
                    ]
            line = {
                "time": now(),
                "attempt": attempt,
                "effort": body["reasoning_effort"],
                "status": exchange.status,
                "finish": exchange.finish,
                "proxy_reason": exchange.reason,
                "action": action,
                "problems": problems,
            }
            with (folder / "attempts.jsonl").open("a", encoding="utf-8") as file:
                file.write(json.dumps(line, ensure_ascii=False) + "\n")
            if found is not None or reason is not None:
                break
        else:
            reason = f"no accepted answer within {step.calls} calls"
    finally:
        proxy.close()
        shutil.rmtree(sockets, ignore_errors=True)
    if found is None:
        result = {"accepted": False, "reason": reason, "effort": effort}
        write_json(folder / "outcome.json", result)
        return audit.model_copy(update={"points_reason": reason}), result
    result = {
        "accepted": True,
        "reason": None,
        "effort": effort,
        "points": len(found.points),
        "method_questions": len(found.method_questions),
    }
    write_json(folder / "outcome.json", result)
    record = AuditRecord.model_validate(
        {
            **audit.model_dump(),
            "points": [Point(**item.model_dump()).model_dump() for item in found.points],
            "method_questions": [
                MethodQuestion(**item.model_dump()).model_dump() for item in found.method_questions
            ],
        }
    )
    return record, result
