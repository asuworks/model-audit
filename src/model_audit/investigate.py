"""Step 3, checking each claim: one new pi conversation per selected claim, all at once.

Each one gets the claim, its documentation, what finding the claims established about it and the
files it can read, and writes one checked row per statement and condition.
"""

import re
import traceback
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field

from model_audit.common import CLAIMS_FOLDER, Record, Text, render, say
from model_audit.find_claims import ClaimDraft, PurposeDraft, SelectedDraft, spoken
from model_audit.pi import Checked, Context, Outcome, Task, finish, loaded, work
from model_audit.quotes import Files, Quote, quoted

# The findings a row can give

Finding = Literal["holds", "does_not_hold", "cannot_tell", "misstated"]
Relation = Literal["supports", "contradicts", "context"]
Status = Literal[
    "apparent_support", "apparent_conflict", "insufficient_evidence", "misstated_by_extraction"
]
FINDINGS: dict[str, Relation] = {
    "holds": "supports",
    "does_not_hold": "contradicts",
    "cannot_tell": "context",
    "misstated": "context",
}
SPOKEN = {
    "holds": "holds",
    "does_not_hold": "does not hold",
    "cannot_tell": "cannot tell",
    "misstated": "misstated by extraction",
}


def row_names(conditions: int) -> list[str]:
    return ["statement", *(f"condition {number}" for number in range(1, conditions + 1))]


def row_name(written: str) -> str:
    """The row a model means, whatever brackets, case or separators it used."""
    name = re.sub(r"[\[\]_\-]+", " ", written).strip().lower()
    return re.sub(r"^condition\s*(\d+)$", r"condition \1", " ".join(name.split()))


def status_of(findings: list[str]) -> Status:
    if "does_not_hold" in findings:
        return "apparent_conflict"
    if "misstated" in findings:
        return "misstated_by_extraction"
    return "insufficient_evidence" if "cannot_tell" in findings else "apparent_support"


# The file pi writes, and its check


class RowDraft(Record):
    row: Text
    finding: Finding
    because: Text
    citations: tuple[Quote, ...] = ()


class AssessmentDraft(Record):
    claim_id: Text
    summary: Text
    limitations: tuple[Text, ...] = ()
    reviewer_checks: tuple[Text, ...] = Field(default=(), max_length=3)
    rows: tuple[RowDraft, ...] = Field(min_length=1)


def check_assessment(out: Path, files: Files, claim: ClaimDraft) -> Checked[AssessmentDraft]:
    checked = loaded(out, f"{claim.claim_id}.toml", AssessmentDraft)
    draft = checked.value
    if draft is None:
        return checked
    problems = []
    if draft.claim_id != claim.claim_id:
        problems.append(say("claim_id_wrong", given=draft.claim_id, claim=claim.claim_id))
    expected = row_names(len(claim.conditions))
    given: set[str] = set()
    for index, row in enumerate(draft.rows):
        name = row_name(row.row)
        if name not in expected:
            problems.append(
                say("row_unknown", index=index, row=repr(row.row), rows=", ".join(expected))
            )
            continue
        if name in given:
            problems.append(say("row_twice", row=name))
            continue
        given.add(name)
        found, _ = quoted(files, f"rows[{index}].citations", row.citations)
        problems += found
        if found:
            continue
        places = [
            (item.path, item.place)
            for quote in row.citations
            for item in files.find(quote.path, quote.quote, quote.line)
            if item.place is not None
        ]
        context = [files.context_only(path, p["start_line"], p["end_line"]) for path, p in places]
        if row.finding == "misstated":
            if not any(context):
                problems.append(say("row_misstated_needs_documentation", row=name))
        elif row.finding != "cannot_tell" and all(context):
            problems.append(say("row_needs_evidence", row=name, finding=SPOKEN[row.finding]))
    problems += [say("row_missing", row=name) for name in expected if name not in given]
    checked.problems = problems
    return checked


# The step


def cited(files: Files, quotes: Sequence[Quote]) -> list[dict]:
    """Each quote as the text code found in the file, with its path and lines."""
    found_text = []
    for quote in quotes:
        for found in files.find(quote.path, quote.quote, quote.line):
            if found.place is not None:
                first, last = found.place["start_line"], found.place["end_line"]
                lines = str(first) if first == last else f"{first}-{last}"
                text = found.place["cited_text"]
                found_text.append({"path": found.path, "lines": lines, "text": text})
    return found_text


@dataclass(frozen=True)
class Brief:
    """What finding the claims established about one selected claim."""

    claim: ClaimDraft
    selected: SelectedDraft
    purpose: PurposeDraft


def claim_message(files: Files, brief: Brief, file: str) -> str:
    claim, purpose = brief.claim, brief.purpose
    listing = []
    for path in sorted(files.roles):
        lines, long = files.shape(path)
        listing.append(
            {"path": path, "kind": spoken(files.roles[path]), "lines": lines, "long": long}
        )
    return render(
        "claim",
        claim=claim,
        quotes=cited(files, claim.citations),
        purpose=purpose.purpose.summary if purpose.purpose else None,
        objectives=[o for o in purpose.objectives if o.objective_id in claim.objective_ids],
        selected=brief.selected,
        support=[
            {
                "kind": item.kind,
                "description": item.description,
                "quotes": cited(files, item.citations),
            }
            for item in claim.reported_support
        ],
        files=listing,
        file=file,
    )


def investigate(context: Context, brief: Brief) -> Outcome:
    claim = brief.claim
    folder = context.run / CLAIMS_FOLDER / claim.claim_id
    file = f"{claim.claim_id}.toml"
    try:
        with context.open(folder, render("investigate"), context.config.steps.check_claim) as talk:
            task = Task(
                file,
                claim_message(context.files, brief, file),
                lambda: check_assessment(talk.out, context.files, claim),
            )
            outcome = work(talk, task, context.config.audit.fix_rounds)
    except Exception as error:  # one claim's failure must not end the others
        outcome = Outcome(reason=f"driver error: {type(error).__name__}: {error}")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "driver-error.txt").write_text(traceback.format_exc())
    return finish(folder, outcome)
