"""Step 2, finding the claims: one pi conversation, kept open, in three checked stages: purpose
and objectives, candidate claims, selection.

Each file is checked by code before the next one is asked for, and its quotes must come from the
release's documentation.
"""

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, Self

from pydantic import field_validator, model_validator

from model_audit.common import FIND_CLAIMS_FOLDER, Record, Text, render, say
from model_audit.pi import Checked, Context, Outcome, Task, loaded, work
from model_audit.quotes import Files, Quotes, quoted

PURPOSE, CANDIDATES, SELECTION = "purpose.toml", "candidates.toml", "selection.toml"
MAX_CANDIDATES = 8
MAX_CLAIMS = 5
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


# The three files pi writes


class PurposeText(Record):
    summary: Text
    citations: Quotes


class ObjectiveDraft(Record):
    objective_id: Text
    kind: Literal["question", "objective"]
    statement: Text
    formulation: Literal["explicit", "inferred"]
    citations: Quotes


class PurposeDraft(Record):
    document_type: Literal["research_paper", "model_description", "mixed", "other"]
    purpose: PurposeText | None = None
    objectives: tuple[ObjectiveDraft, ...] = ()
    open_questions: tuple[Text, ...] = ()

    @model_validator(mode="after")
    def explained(self) -> Self:
        if (self.purpose is None or not self.objectives) and not self.open_questions:
            raise ValueError(
                "An unidentified purpose or empty objectives need an explanation in open_questions"
            )
        return self


class SupportDraft(Record):
    kind: Literal[
        "experiment",
        "mathematical_argument",
        "figure_or_table",
        "worked_example",
        "author_assertion",
    ]
    description: Text
    citations: Quotes


class ClaimDraft(Record):
    claim_id: Text
    statement: Text
    claim_type: Literal["finding", "capability_or_property", "defining_specification"]
    objective_ids: tuple[Text, ...] = ()
    purpose_connection: Text
    citations: Quotes
    conditions: tuple[Text, ...] = ()
    ambiguities: tuple[Text, ...] = ()
    reported_support: tuple[SupportDraft, ...] = ()
    support_limitations: tuple[Text, ...] = ()

    @field_validator("claim_id")
    @classmethod
    def claim_id_form(cls, value: str) -> str:
        """The ID names the claim's folder, so it may only be claim-001, claim-002 and so on."""
        if not re.fullmatch(r"claim-\d{3}", value):
            raise ValueError("write claim IDs as claim-001, claim-002 and so on")
        return value

    @model_validator(mode="after")
    def explicit_support(self) -> Self:
        if not self.reported_support and not self.support_limitations:
            raise ValueError("Absent reported support needs a support limitation")
        return self


class UnansweredDraft(Record):
    objective_id: Text
    reason: Text


class CandidatesDraft(Record):
    claims: tuple[ClaimDraft, ...] = ()
    unanswered_objectives: tuple[UnansweredDraft, ...] = ()
    open_questions: tuple[Text, ...] = ()

    @model_validator(mode="after")
    def explained(self) -> Self:
        if not self.claims and not self.open_questions:
            raise ValueError("An empty candidate set needs an explanation in open_questions")
        return self


class SelectedDraft(Record):
    claim_id: Text
    why_fundamental: Text
    contribution_if_false: Text
    centrality_citations: Quotes


class ExcludedDraft(Record):
    claim_id: Text
    reason: Literal[
        "peripheral", "redundant", "budget", "needs_reextraction", "not_an_author_claim"
    ]
    explanation: Text


class MissedDraft(Record):
    statement: Text
    why_fundamental: Text
    citations: Quotes


class SelectionDraft(Record):
    selected_claims: tuple[SelectedDraft, ...] = ()
    excluded_claims: tuple[ExcludedDraft, ...] = ()
    missed_claims: tuple[MissedDraft, ...] = ()
    open_questions: tuple[Text, ...] = ()

    @model_validator(mode="after")
    def explained(self) -> Self:
        if not self.selected_claims and not self.open_questions:
            raise ValueError(
                "An empty fundamental selection needs an explanation in open_questions"
            )
        return self


# Their checks


def numbers(text: str) -> set[str]:
    """The numbers a text gives, with thousands separators removed, such as 110708 or 45.8."""
    return {match.replace(",", "") for match in NUMBER.findall(text)}


def twice(where: str, values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    problems = []
    for value in values:
        if value in seen:
            problems.append(say("id_twice", field=where, value=repr(value)))
        seen.add(value)
    return problems


def check_purpose(out: Path, files: Files) -> Checked[PurposeDraft]:
    checked = loaded(out, PURPOSE, PurposeDraft)
    draft = checked.value
    if draft is None:
        return checked
    problems = twice("objectives", [item.objective_id for item in draft.objectives])
    if draft.purpose is not None:
        where = "purpose.citations"
        problems += quoted(files, where, draft.purpose.citations, documentation=True)[0]
    for number, item in enumerate(draft.objectives):
        where = f"objectives[{number}].citations"
        problems += quoted(files, where, item.citations, documentation=True)[0]
    checked.problems = problems
    return checked


def claim_problems(
    where: str, claim: ClaimDraft, files: Files, objectives: list[str], explained: bool
) -> list[str]:
    known = ", ".join(objectives) or "none"
    problems = [
        say("objective_unknown", where=where, objective=repr(item), objectives=known)
        for item in claim.objective_ids
        if item not in objectives
    ]
    if not claim.objective_ids and not explained:
        problems.append(say("claim_without_objective", claim=claim.claim_id))
    found, texts = quoted(files, f"{where}.citations", claim.citations, documentation=True)
    problems += found
    for number, support in enumerate(claim.reported_support):
        here = f"{where}.reported_support[{number}].citations"
        found, more = quoted(files, here, support.citations, documentation=True)
        problems += found
        texts += more
    uncited = sorted(numbers(claim.statement) - numbers(" ".join(texts)))
    if texts and uncited:
        problems.append(say("number_not_cited", where=where, numbers=", ".join(uncited)))
    return problems


def check_candidates(out: Path, files: Files, objectives: list[str]) -> Checked[CandidatesDraft]:
    checked = loaded(out, CANDIDATES, CandidatesDraft)
    draft = checked.value
    if draft is None:
        return checked
    problems = twice("claims", [claim.claim_id for claim in draft.claims])
    if len(draft.claims) > MAX_CANDIDATES:
        problems.append(
            say("too_many", field="claims", count=len(draft.claims), limit=MAX_CANDIDATES)
        )
    for number, claim in enumerate(draft.claims):
        problems += claim_problems(
            f"claims[{number}]", claim, files, objectives, bool(draft.open_questions)
        )
    linked = {item for claim in draft.claims for item in claim.objective_ids}
    unanswered = [item.objective_id for item in draft.unanswered_objectives]
    problems += twice("unanswered_objectives", unanswered)
    problems += [
        say(
            "objective_unknown",
            where="unanswered_objectives",
            objective=repr(item),
            objectives=", ".join(objectives) or "none",
        )
        for item in unanswered
        if item not in objectives
    ]
    for item in objectives:
        if item in linked and item in unanswered:
            problems.append(say("objective_both", objective=item))
        elif item not in linked and item not in unanswered:
            problems.append(say("objective_unaccounted", objective=item))
    checked.problems = problems
    return checked


def check_selection(out: Path, files: Files, candidates: list[str]) -> Checked[SelectionDraft]:
    checked = loaded(out, SELECTION, SelectionDraft)
    draft = checked.value
    if draft is None:
        return checked
    chosen = [item.claim_id for item in draft.selected_claims]
    dropped = [item.claim_id for item in draft.excluded_claims]
    problems = twice("selected_claims and excluded_claims", chosen + dropped)
    if len(chosen) > MAX_CLAIMS:
        problems.append(
            say("too_many", field="selected_claims", count=len(chosen), limit=MAX_CLAIMS)
        )
    for where, ids in (("selected_claims", chosen), ("excluded_claims", dropped)):
        problems += [
            say("claim_unknown", where=where, claim=repr(item), claims=", ".join(candidates))
            for item in ids
            if item not in candidates
        ]
    problems += [
        say("claim_unaccounted", claim=item)
        for item in candidates
        if item not in chosen and item not in dropped
    ]
    for number, item in enumerate(draft.selected_claims):
        where = f"selected_claims[{number}].centrality_citations"
        problems += quoted(files, where, item.centrality_citations, documentation=True)[0]
    for number, item in enumerate(draft.missed_claims):
        where = f"missed_claims[{number}].citations"
        problems += quoted(files, where, item.citations, documentation=True)[0]
    checked.problems = problems
    return checked


# The step


def spoken(role: str) -> str:
    return role.replace("_", " ")


def find_claims(context: Context) -> Outcome:
    """Purpose, candidates and selection, in one conversation; the value is all three drafts."""
    files, folder = context.files, context.run / FIND_CLAIMS_FOLDER
    documents = sorted(path for path, role in files.roles.items() if role == "documentation")
    others = [
        {"path": path, "kind": spoken(files.roles[path])}
        for path in sorted(files.roles)
        if path not in documents
    ]
    system = render("find_claims", documents=documents, others=others)
    rounds = context.config.audit.fix_rounds
    with context.open(folder, system, context.config.steps.find_claims) as talk:
        purpose = work(
            talk,
            Task(PURPOSE, render("purpose", file=PURPOSE), lambda: check_purpose(talk.out, files)),
            rounds,
        )
        if purpose.value is None:
            return purpose
        objectives = [item.objective_id for item in purpose.value.objectives]
        candidates = work(
            talk,
            Task(
                CANDIDATES,
                render("candidates", file=CANDIDATES, max_candidates=MAX_CANDIDATES),
                lambda: check_candidates(talk.out, files, objectives),
            ),
            rounds,
        )
        if candidates.value is None:
            return candidates
        ids = [claim.claim_id for claim in candidates.value.claims]
        selection = work(
            talk,
            Task(
                SELECTION,
                render("selection", file=SELECTION, max_claims=MAX_CLAIMS),
                lambda: check_selection(talk.out, files, ids),
            ),
            rounds,
        )
        if selection.value is None:
            return selection
    return Outcome((purpose.value, candidates.value, selection.value))
