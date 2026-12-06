"""Step 6: the report, the audit record laid out in the order a reviewer reads; no model call."""

from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from model_audit.record import AuditRecord, CitedText, notes

PAGE = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parent),
    undefined=StrictUndefined,
    autoescape=False,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)
ORDER = {
    "apparent_conflict": 0,
    "insufficient_evidence": 1,
    "apparent_support": 2,
    "misstated_by_extraction": 3,
    None: 4,
}
SPOKEN = {
    "apparent_conflict": "apparent conflict",
    "insufficient_evidence": "insufficient evidence",
    "apparent_support": "apparent support",
    "misstated_by_extraction": "misstated by extraction",
    "misstated": "misstated by extraction",
    "holds": "holds",
    "does_not_hold": "does not hold",
    "cannot_tell": "cannot tell",
}
CELL_CHARACTERS = 240
KINDS = {
    "source_code": "code",
    "data": "data",
    "documentation": "documentation",
    "metadata": "metadata",
    "environment": "environment files",
    "reference": "reference files",
    "other": "other files",
}


def counted(number: int, singular: str) -> str:
    return f"{number} {singular if number == 1 else singular + 's'}"


def cell(text: str) -> str:
    """Text fit for one Markdown table cell."""
    flat = " ".join(text.split()).replace("|", "\\|")
    return flat if len(flat) <= CELL_CHARACTERS else flat[:CELL_CHARACTERS] + " [cut]"


def where(cited: CitedText) -> str:
    first, last = cited.lines
    lines = f"{first}" if first == last else f"{first}-{last}"
    return f"{cited.path}:{lines}" + (
        f" (columns {cited.columns[0]}-{cited.columns[1]})" if cited.columns else ""
    )


def view(audit: AuditRecord) -> SimpleNamespace:
    """What the page shows, decided here; the template only lays it out."""
    citations = {key: item for claim in audit.claims for key, item in claim.citations().items()}
    facts = notes(audit)

    def evidence(references) -> list[SimpleNamespace]:
        shown = []
        for reference in references:
            if reference in citations:
                item = citations[reference]
                shown.append(SimpleNamespace(where=f"`{where(item)}`", says=cell(item.text)))
            elif reference.startswith("q"):
                shown.append(SimpleNamespace(where="open question", says=cell(facts[reference])))
            else:
                claim_id, _, key = reference.rpartition("/")
                label = {
                    "a": "ambiguity",
                    "l": "support limit",
                    "m": "check's limitation",
                    "r": "check",
                }[key[0]]
                shown.append(
                    SimpleNamespace(where=f"{claim_id}, {label}", says=cell(facts[reference]))
                )
        return shown

    claims = sorted(audit.claims, key=lambda c: (ORDER[c.status], c.selection_rank))
    counts = {
        SPOKEN[status]: sum(1 for c in audit.claims if c.status == status)
        for status in (
            "apparent_conflict",
            "insufficient_evidence",
            "apparent_support",
            "misstated_by_extraction",
        )
    }
    counts["not assessed"] = sum(1 for c in audit.claims if c.outcome == "not_assessed")
    read = sorted(
        {
            item.path
            for claim in audit.claims
            for row in claim.rows
            for item in row.citations
            if item.kind != "documentation"
        }
    )
    found = len(audit.claims) + len(audit.unchecked_claims)
    name = audit.release_title or "a model release"
    return SimpleNamespace(
        title=f"Audit of {name}, version {audit.release_version}",
        checked=f"{len(audit.claims)} of the {counted(found, 'claim')} found in the documentation",
        point_count=counted(len(audit.points), "point"),
        question_count=counted(len(audit.method_questions), "open question"),
        seconds=counted(round(audit.spend.seconds), "second") if audit.spend else "",
        kind_of=KINDS,
        audit=audit,
        found=found,
        counts=[(name, count) for name, count in counts.items() if count],
        cited_files=read,
        points=[
            SimpleNamespace(
                number=number,
                point=point,
                touches=", ".join(point.claims) or "every result",
                evidence=evidence(point.rests_on),
            )
            for number, point in enumerate(audit.points, 1)
        ],
        questions=[
            SimpleNamespace(text=q.question, evidence=evidence(q.rests_on))
            for q in audit.method_questions
        ],
        not_assessed=[c for c in claims if c.outcome == "not_assessed"],
        misstated=[
            SimpleNamespace(
                claim_id=c.claim_id,
                because=next(r.because for r in c.rows if r.finding == "misstated"),
            )
            for c in claims
            if any(r.finding == "misstated" for r in c.rows)
        ],
        claims=[
            SimpleNamespace(
                record=claim,
                status=SPOKEN.get(claim.status, "") if claim.status else "not assessed",
                held=sum(1 for row in claim.rows if row.finding == "holds"),
                kinds=", ".join(
                    sorted({KINDS[item.kind] for row in claim.rows for item in row.citations})
                )
                or "none",
                claimed_in=[SimpleNamespace(where=where(c), text=c.text) for c in claim.claimed_in],
                rows=[
                    SimpleNamespace(
                        row=row,
                        finding=SPOKEN[row.finding],
                        citations=[
                            SimpleNamespace(item=item, where=where(item)) for item in row.citations
                        ],
                    )
                    for row in claim.rows
                ],
            )
            for claim in claims
        ],
        cell=cell,
    )


def render_report(audit: AuditRecord) -> str:
    return PAGE.get_template("report.md.j2").render(page=view(audit))
