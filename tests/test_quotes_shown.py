"""pi is shown the release's inputs without the files written for coding agents."""

import pytest
from toy import release

from model_audit.quotes import for_agents, shown


@pytest.mark.parametrize(
    "path",
    [
        "AGENTS.md",
        "src/julia/CLAUDE.md",
        "agents.md",
        ".cursorrules",
        ".github/copilot-instructions.md",
        ".github/prompts/refactor-julia.md",
        ".github/instructions/style.md",
        ".claude/commands/review.md",
        "tools/.cursor/rules/a.mdc",
    ],
)
def test_files_for_agents_are_recognised(path):
    assert for_agents(path)


@pytest.mark.parametrize(
    "path",
    ["README.md", "docs/agents-and-patches.md", ".github/workflows/ci.yml", "src/agent.py"],
)
def test_other_files_are_shown(path):
    assert not for_agents(path)


def test_the_shown_copy_leaves_out_agent_files(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    files, withheld = shown(release(tmp_path), run)
    assert withheld == ["AGENTS.md"]
    assert sorted(files.roles) == ["README.md", "model.py"]
    assert sorted(p.name for p in (run / "bundle").rglob("*")) == ["README.md", "model.py"]
    assert files.inputs == run / "bundle"
    assert sorted(p.name for p in (run / "release").iterdir()) == ["bundle.json", "snapshot.json"]
