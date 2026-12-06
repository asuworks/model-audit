"""Each file pi writes is checked by code, and every problem names what to fix."""

import pytest
from toy import ASSESSMENT, CANDIDATES, MODEL, PURPOSE, README, SELECTION

from model_audit.find_claims import ClaimDraft, check_candidates, check_purpose, check_selection
from model_audit.investigate import check_assessment
from model_audit.quotes import Files

CLAIM = ClaimDraft(
    claim_id="claim-001",
    statement="Policy A lowers prevalence by 20% across ten seeds.",
    claim_type="finding",
    objective_ids=("objective-001",),
    purpose_connection="It answers objective-001.",
    citations=({"path": "README.md", "quote": "Policy A lowers prevalence"},),  # type: ignore[arg-type]
    conditions=("ten seeds",),
    support_limitations=("None reported.",),
)


@pytest.fixture
def files(tmp_path):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "README.md").write_text(README)
    (inputs / "model.py").write_text(MODEL)
    return Files(inputs, {"README.md": "documentation", "model.py": "source_code"})


@pytest.fixture
def out(tmp_path):
    folder = tmp_path / "out"
    folder.mkdir()
    return folder


def write(out, name: str, text: str):
    (out / name).write_text(text)
    return out


def test_valid_files_are_accepted(files, out):
    write(out, "purpose.toml", PURPOSE)
    write(out, "candidates.toml", CANDIDATES)
    write(out, "selection.toml", SELECTION)
    write(out, "claim-001.toml", ASSESSMENT)
    purpose = check_purpose(out, files)
    assert purpose.accepted and purpose.problems == []
    candidates = check_candidates(out, files, ["objective-001"])
    assert candidates.accepted
    assert check_selection(out, files, ["claim-001"]).accepted
    assert candidates.value is not None
    assert check_assessment(out, files, candidates.value.claims[0]).accepted


def test_a_missing_file_is_named(files, out):
    checked = check_purpose(out, files)
    assert checked.problems == ["/out/purpose.toml was not written; write it"]
    assert not checked.accepted


def test_a_file_that_is_not_toml_says_why(files, out):
    write(out, "purpose.toml", "purpose = '''never closed\n")
    [problem] = check_purpose(out, files).problems
    assert problem.startswith("the file is not valid TOML (")


def test_broken_field_rules_are_listed_by_place(files, out):
    write(out, "purpose.toml", PURPOSE.replace('kind = "question"', 'kind = "aim"'))
    [problem] = check_purpose(out, files).problems
    assert problem.startswith("objectives[0].kind: Input should be 'question' or 'objective'")


def test_an_empty_purpose_must_be_explained(files, out):
    write(out, "purpose.toml", 'document_type = "other"\n')
    assert check_purpose(out, files).problems == [
        "file: An unidentified purpose or empty objectives need an explanation in open_questions"
    ]


def test_a_key_written_after_a_table_is_moved_back(files, out):
    slipped = CANDIDATES.replace("unanswered_objectives = []\n", "") + (
        "unanswered_objectives = []\n"
    )
    write(out, "candidates.toml", slipped)
    checked = check_candidates(out, files, ["objective-001"])
    assert checked.accepted
    assert checked.repairs == ["moved unanswered_objectives out of claims[0].citations[0]"]


def test_a_quote_not_in_the_file_is_named_with_its_place(files, out):
    write(out, "purpose.toml", PURPOSE.replace("# Toy model", "## Toy model"))
    assert check_purpose(out, files).problems == [
        'purpose.citations[0]: "## Toy model" is not in README.md as written; copy the text '
        "character for character from the file, markup included"
    ]


def test_a_quote_of_an_unknown_file_is_named(files, out):
    write(out, "purpose.toml", PURPOSE.replace('path = "README.md"', 'path = "PAPER.md"', 1))
    assert check_purpose(out, files).problems == [
        "purpose.citations[0]: there is no file PAPER.md in /bundle; give the path relative to "
        "/bundle"
    ]


def test_step_one_quotes_come_from_documentation(files, out):
    text = PURPOSE.replace(
        "path = \"README.md\"\nquote = '''# Toy model'''",
        "path = \"model.py\"\nquote = '''SEEDS = range(10)'''",
    )
    write(out, "purpose.toml", text)
    assert check_purpose(out, files).problems == [
        "purpose.citations[0]: model.py is not documentation; quote the documentation here"
    ]


def test_objectives_must_be_accounted_for(files, out):
    write(out, "candidates.toml", CANDIDATES)
    assert check_candidates(out, files, ["objective-001", "objective-002"]).problems == [
        "objective objective-002 is neither linked to a claim nor listed in unanswered_objectives"
    ]


def test_an_unknown_objective_is_named(files, out):
    write(out, "candidates.toml", CANDIDATES)
    assert check_candidates(out, files, ["objective-009"]).problems == [
        "claims[0]: there is no objective 'objective-001'; the objectives are objective-009",
        "objective objective-009 is neither linked to a claim nor listed in unanswered_objectives",
    ]


def test_every_number_of_a_statement_is_quoted(files, out):
    write(
        out,
        "candidates.toml",
        CANDIDATES.replace(
            "by 20% across ten seeds.'''\nclaim", "by 25% across ten seeds.'''\nclaim"
        ),
    )
    assert check_candidates(out, files, ["objective-001"]).problems == [
        "claims[0]: the statement gives 25, which none of the claim's cited lines contains; "
        "take every number from the lines the claim cites, or cite the lines that give it"
    ]


def test_every_candidate_is_selected_or_excluded(files, out):
    write(out, "selection.toml", SELECTION)
    assert check_selection(out, files, ["claim-001", "claim-002"]).problems == [
        "candidate claim-002 is neither selected nor excluded; account for every candidate "
        "exactly once"
    ]


def test_at_most_five_claims_are_selected(files, out):
    block = SELECTION.split("\n", 2)[2]
    many = "open_questions = []\n\n" + "\n".join(
        block.replace("claim-001", f"claim-00{n}") for n in range(1, 7)
    )
    write(out, "selection.toml", many)
    ids = [f"claim-00{n}" for n in range(1, 7)]
    assert check_selection(out, files, ids).problems == [
        "selected_claims has 6 items; give at most 5"
    ]


def test_an_assessment_has_one_row_per_condition(files, out):
    write(out, "claim-001.toml", ASSESSMENT.replace('row = "condition 1"', 'row = "condition 2"'))
    assert check_assessment(out, files, CLAIM).problems == [
        "rows[1]: there is no row 'condition 2'; the rows are statement, condition 1",
        "row condition 1 is missing; give one row for the statement and one for each condition",
    ]


def test_a_finding_needs_code_or_results(files, out):
    text = ASSESSMENT.replace(
        "path = \"model.py\"\nquote = '''SEEDS = range(10)'''",
        "path = \"README.md\"\nquote = '''across ten seeds'''",
    )
    write(out, "claim-001.toml", text)
    assert check_assessment(out, files, CLAIM).problems == [
        "condition 1: a finding of holds needs at least one cited line of code or saved results; "
        "documentation, or what a web page shows its reader, cannot carry a finding alone"
    ]


def test_misstated_needs_documentation(files, out):
    write(
        out, "claim-001.toml", ASSESSMENT.replace('finding = "holds"', 'finding = "misstated"', 1)
    )
    assert check_assessment(out, files, CLAIM).problems == [
        "statement: a row marked misstated needs at least one cited documentation line that "
        "shows what the documentation says"
    ]


def test_an_assessment_names_its_claim(files, out):
    write(
        out,
        "claim-001.toml",
        ASSESSMENT.replace('claim_id = "claim-001"', 'claim_id = "claim-002"'),
    )
    assert check_assessment(out, files, CLAIM).problems == [
        "claim_id is claim-002, but this file is for claim-001"
    ]


SCRIPT = 'if ! "$NETLOGO" --headless \\\n  --model "$MODEL_FILE" \\\n  --threads 1\nthen exit 1\n'


def test_doubled_backslashes_are_named(tmp_path, out):
    inputs = tmp_path / "shell"
    inputs.mkdir()
    (inputs / "run.sh").write_text(SCRIPT)
    (inputs / "README.md").write_text(README)
    (inputs / "model.py").write_text(MODEL)
    roles = {"run.sh": "source_code", "README.md": "documentation", "model.py": "source_code"}
    files = Files(inputs, roles)
    doubled = ASSESSMENT.replace(
        "path = \"model.py\"\nquote = '''SEEDS = range(10)'''",
        "path = \"run.sh\"\nquote = '''--headless \\\\\n  --model \"$MODEL_FILE\" \\\\'''",
    )
    write(out, "claim-001.toml", doubled)
    assert check_assessment(out, files, CLAIM).problems == [
        'rows[1].citations[0]: "--headless \\\\ --model "$MODEL_FILE" \\\\" is not in run.sh as '
        "written, because the file has one backslash wherever your quote has two; between ''' "
        "write each backslash once, as the file has it"
    ]
    write(out, "claim-001.toml", doubled.replace("\\\\", "\\"))
    assert check_assessment(out, files, CLAIM).accepted


@pytest.mark.parametrize("claim_id", ["../../outside", "/tmp/x", "claim-1", "C1"])
def test_a_claim_id_must_be_a_plain_numbered_id(tmp_path, claim_id):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "README.md").write_text(README)
    (tmp_path / "candidates.toml").write_text(CANDIDATES.replace('"claim-001"', f'"{claim_id}"'))
    files = Files(inputs, {"README.md": "documentation"})
    checked = check_candidates(tmp_path, files, ["objective-001"])
    assert checked.value is None
    assert any("write claim IDs as claim-001, claim-002" in item for item in checked.problems)
