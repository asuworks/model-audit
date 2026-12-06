"""Everything pi is told renders, and every TOML example in it fits its model."""

import re
import tomllib

import pytest

from model_audit.common import render, sentences
from model_audit.find_claims import (
    CandidatesDraft,
    ClaimDraft,
    ObjectiveDraft,
    PurposeDraft,
    SelectedDraft,
    SelectionDraft,
)
from model_audit.investigate import AssessmentDraft

CLAIM = ClaimDraft(
    claim_id="claim-003",
    statement="Policy A lowers prevalence.",
    claim_type="finding",
    purpose_connection="It answers objective-001.",
    citations=({"path": "README.md", "quote": "Policy A lowers prevalence"},),  # type: ignore[arg-type]
    conditions=("ten seeds", "mean prevalence"),
    support_limitations=("None.",),
)
QUOTED = [{"path": "README.md", "lines": "3", "text": "Policy A lowers prevalence."}]
OBJECTIVE = ObjectiveDraft(
    objective_id="objective-001",
    kind="question",
    statement="Does policy A lower prevalence?",
    formulation="explicit",
    citations=({"path": "README.md", "quote": "policy A"},),  # type: ignore[arg-type]
)
SELECTED = SelectedDraft(
    claim_id="claim-003",
    why_fundamental="It is the model's answer.",
    contribution_if_false="The recommendation would fall.",
    centrality_citations=({"path": "README.md", "quote": "policy A"},),  # type: ignore[arg-type]
)
MESSAGES = {
    "purpose": (dict(file="purpose.toml"), PurposeDraft),
    "candidates": (dict(file="candidates.toml", max_candidates=8), CandidatesDraft),
    "selection": (dict(file="selection.toml", max_claims=5), SelectionDraft),
    "claim": (
        dict(
            claim=CLAIM,
            quotes=QUOTED,
            purpose="A toy model of two policies.",
            objectives=[OBJECTIVE],
            selected=SELECTED,
            support=[{"kind": "worked_example", "description": "A run.", "quotes": QUOTED}],
            files=[
                {"path": "README.md", "kind": "documentation", "lines": 3, "long": []},
                {"path": "index.html", "kind": "other", "lines": 600, "long": [(512, 10977)]},
            ],
            file="claim-003.toml",
        ),
        AssessmentDraft,
    ),
}


@pytest.mark.parametrize("name", MESSAGES)
def test_each_example_is_a_valid_file(name):
    data, model = MESSAGES[name]
    text = render(name, **data)
    [example] = re.findall(r"```toml\n(.*?)```", text, flags=re.S)
    model.model_validate(tomllib.loads(example))
    assert f"/out/{data.get('file')}" in text


def test_the_claim_message_names_every_row_and_its_documentation():
    text = render("claim", **MESSAGES["claim"][0])
    assert "[statement] Policy A lowers prevalence." in text
    assert "[condition 1] ten seeds" in text and "[condition 2] mean prevalence" in text
    assert "README.md, lines 3:\nPolicy A lowers prevalence." in text
    assert 'claim_id = "claim-003"' in text
    assert "Purpose of the release: A toy model of two policies." in text
    assert "Objective objective-001 (question, explicit): Does policy A lower prevalence?" in text
    assert "Why it was selected: It is the model's answer." in text
    assert "Support the author reports, worked example: A run.\n  README.md, lines 3:\n" in text
    assert "Support limitation: None." in text
    assert "- `index.html` (other, 600 lines; line 512 is 10,977 characters long)" in text


def test_system_texts_carry_the_shared_rules():
    others = [{"path": "model.py", "kind": "source code"}]
    finding = render("find_claims", documents=["README.md"], others=others)
    checking = render("investigate")
    for text in (finding, checking):
        for heading in ("## Your tools", "## Citations", "## The files you write, in TOML"):
            assert f"\n\n{heading}\n" in text
        assert "coding assistant" not in text
    assert "- `README.md`" in finding and "- `model.py` (source code)" in finding
    assert "`misstated`" in checking


def test_corrections_list_what_to_fix():
    text = render("rejection", file="purpose.toml", problems=["a is wrong", "b is missing"])
    assert text.startswith("/out/purpose.toml was not accepted.")
    assert text.endswith("- a is wrong\n- b is missing")
    assert "{file}" in sentences()["cut_off"]


def test_a_contradiction_in_the_documentation_keeps_a_claim_eligible():
    selection = " ".join(render("selection", file="selection.toml", max_claims=5).split())
    assert "is an ambiguity of the documentation, not an extraction problem" in selection
    assert "`needs_reextraction` only for a statement that changes" in selection
    checking = " ".join(render("investigate").split())
    assert "check the claim in each, and say in `because` which implementation" in checking
