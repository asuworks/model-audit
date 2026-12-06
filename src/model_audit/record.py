"""Step 4: the audit record, and assembling it from the files the checks accepted.

Code supplies everything pi did not write: the cited text, ids, file roles, relations, status,
spend and the files no step read.
"""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from model_audit.common import (
    BUNDLE_FOLDER,
    CLAIMS_FOLDER,
    FIND_CLAIMS_FOLDER,
    POINTS_FOLDER,
    RELEASE_FOLDER,
    ArtifactRole,
    NonNegativeInt,
    NonNegativeNumber,
    PositiveIndex,
    Record,
    ReleaseSnapshot,
    Text,
    read_json,
    records,
    sessions,
    unique,
)
from model_audit.find_claims import (
    ClaimDraft,
    SelectedDraft,
    check_candidates,
    check_purpose,
    check_selection,
)
from model_audit.investigate import (
    FINDINGS,
    Finding,
    Relation,
    Status,
    check_assessment,
    row_name,
    row_names,
    status_of,
)
from model_audit.quotes import ADVISED_LINES, Files, Quote, for_agents

# The record


class CitedText(Record):
    """Exact text of a file at a place, copied by code, never written by a model."""

    id: Text
    path: Text
    lines: tuple[PositiveIndex, PositiveIndex] = Field(description="First and last line.")
    columns: tuple[PositiveIndex, PositiveIndex] | None = Field(
        default=None,
        description="Inside one long line: first column, and the column after the last.",
    )
    text: Text
    kind: ArtifactRole
    relation: Relation | None = None
    shows: Text | None = None
    long: bool = False
    ambiguous: bool = False

    @model_validator(mode="after")
    def coherent_place(self) -> Self:
        if self.lines[1] < self.lines[0]:
            raise ValueError("Lines must run forwards")
        if self.columns is not None and (
            self.lines[0] != self.lines[1] or self.columns[1] <= self.columns[0]
        ):
            raise ValueError("Columns belong to one line and must run forwards")
        return self


class ClaimRow(Record):
    row: Text
    text: Text
    finding: Finding
    because: Text = Field(description="The model's words; only the citations are checked.")
    citations: tuple[CitedText, ...]

    @model_validator(mode="after")
    def derived_relations(self) -> Self:
        for cited in self.citations:
            allowed = (
                {"context"}
                if cited.kind == "documentation"
                else {"context", FINDINGS[self.finding]}
            )
            if cited.relation not in allowed:
                raise ValueError(f"{cited.id}: relation must be one of {sorted(allowed)}")
        return self


class DocumentationNotes(Record):
    ambiguities: tuple[Text, ...] = ()
    support_limitations: tuple[Text, ...] = ()


class Spend(Record):
    calls: NonNegativeInt
    seconds: NonNegativeNumber
    input_tokens: NonNegativeInt | None = None
    cached_input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None


class ClaimRecord(Record):
    claim_id: Text
    objective_ids: tuple[Text, ...]
    selection_rank: PositiveIndex
    why_fundamental: Text
    statement: Text
    claimed_in: tuple[CitedText, ...]
    documentation_notes: DocumentationNotes
    outcome: Literal["assessed", "not_assessed"]
    reason: Text | None
    status: Status | None
    summary: Text | None
    rows: tuple[ClaimRow, ...]
    limitations: tuple[Text, ...]
    reviewer_checks: tuple[Text, ...]
    spend: Spend | None
    rejected_citations: NonNegativeInt = 0
    records: Text

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.outcome == "assessed":
            if self.reason is not None or not self.rows or self.summary is None:
                raise ValueError("An assessed claim has rows and a summary and no reason")
            if self.status != status_of([row.finding for row in self.rows]):
                raise ValueError("The status must follow from the rows")
        elif self.reason is None or self.status is not None or self.rows:
            raise ValueError("A claim not assessed has a reason and no status or rows")
        cited = [*self.claimed_in, *(c for row in self.rows for c in row.citations)]
        unique((item.id for item in cited), "citation ID")
        if any(not item.id.startswith(f"{self.claim_id}/") for item in cited):
            raise ValueError("Citation IDs begin with the claim ID")
        unique((row.row for row in self.rows), "row")
        return self

    def citations(self) -> dict[str, CitedText]:
        return {
            item.id: item
            for item in (*self.claimed_in, *(c for row in self.rows for c in row.citations))
        }


class Objective(Record):
    objective_id: Text
    kind: Literal["question", "objective"]
    statement: Text
    formulation: Literal["explicit", "inferred"]


class ReleaseFile(Record):
    path: Text
    kind: ArtifactRole


class UncheckedClaim(Record):
    claim_id: Text
    statement: Text
    reason: Text
    explanation: Text


class Point(Record):
    """One point to raise with the authors, resting only on IDs of checked text and notes."""

    point: Text
    why_it_matters: Text
    to_ask: Text
    rests_on: Annotated[tuple[Text, ...], Field(min_length=1)]
    claims: tuple[Text, ...]


class MethodQuestion(Record):
    question: Text
    rests_on: Annotated[tuple[Text, ...], Field(min_length=1)]


class AuditRecord(Record):
    """Everything the report shows, for one release."""

    schema_version: Literal["1.0.0"] = "1.0.0"
    made_by: Text
    release_title: Text | None = None
    release_url: Text
    release_version: Text
    excluded_from_release: tuple[Text, ...] = ()
    withheld_from_agent: tuple[Text, ...] = ()
    snapshot_id: Text
    document_type: Text
    purpose: Text | None
    objectives: tuple[Objective, ...]
    open_questions: tuple[Text, ...]
    claims: tuple[ClaimRecord, ...]
    unchecked_claims: tuple[UncheckedClaim, ...]
    missed_claims: tuple[Text, ...]
    not_read: tuple[Text, ...]
    files: tuple[ReleaseFile, ...] = ()
    points: tuple[Point, ...] = ()
    method_questions: tuple[MethodQuestion, ...] = ()
    points_reason: Text | None = None
    spend: Spend | None = None

    @model_validator(mode="after")
    def known_references(self) -> Self:
        unique((claim.claim_id for claim in self.claims), "claim ID")
        known = notes(self)
        for item in (*self.points, *self.method_questions):
            unknown = [ref for ref in item.rests_on if ref not in known]
            if unknown:
                raise ValueError(f"Unknown references: {', '.join(unknown)}")
        return self


def notes(audit: AuditRecord) -> dict[str, str]:
    """Every fact the points call may refer to, by ID: checked text, rows, limitations and notes.

    Rows and notes get IDs from their place.
    """
    found: dict[str, str] = {}
    for number, question in enumerate(audit.open_questions, 1):
        found[f"q{number}"] = question
    for claim in audit.claims:
        found.update({key: item.text for key, item in claim.citations().items()})
        for kind, items in (
            ("a", claim.documentation_notes.ambiguities),
            ("l", claim.documentation_notes.support_limitations),
        ):
            for number, text in enumerate(items, 1):
                found[f"{claim.claim_id}/{kind}{number}"] = text
        for number, row in enumerate(claim.rows):
            found[f"{claim.claim_id}/r{number}"] = f"{row.row}: {row.finding}. {row.because}"
        for number, text in enumerate(claim.limitations, 1):
            found[f"{claim.claim_id}/m{number}"] = text
    return found


class Points(Record):
    points: tuple[Point, ...]
    method_questions: tuple[MethodQuestion, ...]


# Assembling it


def total(spends: list[Spend | None]) -> Spend:
    present = [item for item in spends if item is not None]

    def summed(name: str) -> int | None:
        values = [getattr(item, name) for item in present]
        return sum(values) if values and None not in values else None

    return Spend(
        calls=sum(item.calls for item in present),
        seconds=float(sum(item.seconds for item in present)),
        input_tokens=summed("input_tokens"),
        cached_input_tokens=summed("cached_input_tokens"),
        output_tokens=summed("output_tokens"),
    )


class Citer:
    """Turns pi's quotes into checked text for one claim, numbering them as the report expects."""

    def __init__(self, files: Files, claim_id: str) -> None:
        self.files = files
        self.claim_id = claim_id
        self.numbers = {"c": 0, "d": 0}
        self.rejected = 0

    def cite(
        self, quotes: Sequence[Quote], prefix: str, finding: str | None
    ) -> tuple[CitedText, ...]:
        cited = []
        for quote in quotes:
            role = self.files.role(quote.path)
            for found in self.files.find(quote.path, quote.quote, quote.line):
                if found.place is None or role is None:
                    self.rejected += 1
                    continue
                first, last = found.place["start_line"], found.place["end_line"]
                relation = None
                if finding is not None:
                    context = self.files.context_only(found.path, first, last)
                    relation = "context" if context else FINDINGS[finding]
                self.numbers[prefix] += 1
                columns = found.place["columns"]
                cited.append(
                    CitedText(
                        id=f"{self.claim_id}/{prefix}{self.numbers[prefix]}",
                        path=found.path,
                        lines=(first, last),
                        columns=tuple(columns) if columns else None,
                        text=found.place["cited_text"],
                        kind=role,  # type: ignore[arg-type]
                        relation=relation,  # type: ignore[arg-type]
                        shows=quote.shows,
                        long=last - first + 1 > ADVISED_LINES,
                        ambiguous=found.place["ambiguous"],
                    )
                )
        return tuple(cited)


def spend_of(calls: Path) -> Spend | None:
    if not calls.is_file():
        return None
    lines = records(calls)
    usage = [line["usage"] for line in lines if isinstance(line.get("usage"), dict)]
    cached = [(u.get("prompt_tokens_details") or {}).get("cached_tokens") for u in usage]
    return Spend(
        calls=len(lines),
        seconds=float(sum(line.get("seconds") or 0 for line in lines)),
        input_tokens=sum(u.get("prompt_tokens", 0) for u in usage),
        cached_input_tokens=None if None in cached else sum(c or 0 for c in cached),
        output_tokens=sum(u.get("completion_tokens", 0) for u in usage),
    )


def not_assessed_reason(folder: Path, problems: list[str]) -> str:
    outcome = folder / "outcome.json"
    if outcome.is_file():
        reason = json.loads(outcome.read_text()).get("reason")
        if reason:
            return reason
    return "; ".join(problems) or "not run"


def claim_record(
    rank: int, claim: ClaimDraft, selected: SelectedDraft, folder: Path, files: Files
) -> ClaimRecord:
    citer = Citer(files, claim.claim_id)
    claimed_in = citer.cite(claim.citations, "d", None)
    common: dict[str, Any] = dict(
        claim_id=claim.claim_id,
        objective_ids=claim.objective_ids,
        selection_rank=rank,
        why_fundamental=selected.why_fundamental,
        statement=claim.statement,
        claimed_in=claimed_in,
        documentation_notes=DocumentationNotes(
            ambiguities=claim.ambiguities, support_limitations=claim.support_limitations
        ),
        spend=spend_of(folder / "proxy" / "calls.jsonl"),
        records=f"{CLAIMS_FOLDER}/{claim.claim_id}",
    )
    checked = check_assessment(folder / "out", files, claim)
    if not checked.accepted or checked.value is None:
        return ClaimRecord(
            **common,
            outcome="not_assessed",
            reason=not_assessed_reason(folder, checked.problems),
            status=None,
            summary=None,
            rows=(),
            limitations=(),
            reviewer_checks=(),
            rejected_citations=citer.rejected,
        )
    draft = checked.value
    names = row_names(len(claim.conditions))
    texts = dict(zip(names, (claim.statement, *claim.conditions), strict=True))
    given = {row_name(row.row): row for row in draft.rows}
    rows = tuple(
        ClaimRow(
            row=name,
            text=texts[name],
            finding=given[name].finding,
            because=given[name].because,
            citations=citer.cite(given[name].citations, "c", given[name].finding),
        )
        for name in names
    )
    return ClaimRecord(
        **common,
        outcome="assessed",
        reason=None,
        status=status_of([row.finding for row in rows]),
        summary=draft.summary,
        rows=rows,
        limitations=draft.limitations,
        reviewer_checks=draft.reviewer_checks,
        rejected_citations=citer.rejected,
    )


def files_read(run: Path, files: Files) -> set[str]:
    """The files pi read in the run's agent sessions, from their own event streams only."""
    read = set()
    for session in sessions(run):
        for event in records(session / "events.jsonl"):
            arguments = event.get("args")
            if (
                event.get("type") == "tool_execution_start"
                and event.get("toolName") == "read"
                and isinstance(arguments, dict)
            ):
                read.add(files.name(str(arguments.get("path", ""))))
    return read


def spend(run: Path) -> Spend | None:
    """What the run's model calls took: its agent sessions and the issues for the authors."""
    spends = [spend_of(folder / "proxy" / "calls.jsonl") for folder in sessions(run)]
    spends.append(spend_of(run / POINTS_FOLDER / "proxy" / "calls.jsonl"))
    return total(spends) if any(item is not None for item in spends) else None


class AssemblyError(ValueError):
    pass


def assemble(run: Path, made_by: str) -> tuple[AuditRecord, list[str]]:
    """The audit record of a run folder, from the run's own copy of the release and its records
    only, and the slips repaired in pi's files on the way.

    Raises AssemblyError when finding the claims did not reach accepted files.
    """
    kept = run / RELEASE_FOLDER
    bundle = read_json(kept / "bundle.json")
    snapshot = ReleaseSnapshot.model_validate_json((kept / "snapshot.json").read_text())
    withheld = sorted(a.path for a in snapshot.artifacts if for_agents(a.path))
    shown = [a for a in snapshot.artifacts if a.path not in withheld]
    files = Files(run / BUNDLE_FOLDER, {a.path: a.role for a in shown})
    out = run / FIND_CLAIMS_FOLDER / "out"
    purpose = check_purpose(out, files)
    if not purpose.accepted or purpose.value is None:
        raise AssemblyError("finding the claims did not reach an accepted purpose.toml")
    objectives = [item.objective_id for item in purpose.value.objectives]
    candidates = check_candidates(out, files, objectives)
    if not candidates.accepted or candidates.value is None:
        raise AssemblyError("finding the claims did not reach an accepted candidates.toml")
    by_id = {claim.claim_id: claim for claim in candidates.value.claims}
    selection = check_selection(out, files, list(by_id))
    if not selection.accepted or selection.value is None:
        raise AssemblyError("finding the claims did not reach an accepted selection.toml")
    claims = [
        claim_record(rank, by_id[item.claim_id], item, run / CLAIMS_FOLDER / item.claim_id, files)
        for rank, item in enumerate(selection.value.selected_claims, 1)
    ]
    questions: list[str] = []
    for part in (purpose.value, candidates.value, selection.value):
        questions += [item for item in part.open_questions if item not in questions]
    read = files_read(run, files)
    metadata = kept / "metadata.json"
    title = None
    if metadata.is_file():
        title = json.loads(metadata.read_text()).get("codebase", {}).get("title") or None
    audit = AuditRecord(
        made_by=made_by,
        release_title=title,
        release_url=str(snapshot.release_url),
        release_version=snapshot.release_version,
        excluded_from_release=tuple(bundle.get("excluded", ())),
        withheld_from_agent=tuple(withheld),
        snapshot_id=snapshot.snapshot_id,
        document_type=purpose.value.document_type,
        purpose=purpose.value.purpose.summary if purpose.value.purpose else None,
        objectives=tuple(
            Objective(
                objective_id=item.objective_id,
                kind=item.kind,
                statement=item.statement,
                formulation=item.formulation,
            )
            for item in purpose.value.objectives
        ),
        open_questions=tuple(questions),
        claims=tuple(claims),
        unchecked_claims=tuple(
            UncheckedClaim(
                claim_id=item.claim_id,
                statement=by_id[item.claim_id].statement,
                reason=item.reason,
                explanation=item.explanation,
            )
            for item in selection.value.excluded_claims
        ),
        missed_claims=tuple(item.statement for item in selection.value.missed_claims),
        not_read=tuple(path for path in sorted(files.roles) if path not in read),
        files=tuple(ReleaseFile(path=a.path, kind=a.role) for a in shown),
        spend=spend(run),
    )
    return audit, purpose.repairs + candidates.repairs + selection.repairs
