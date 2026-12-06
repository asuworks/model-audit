"""A tiny release and one valid file of each kind pi writes for it."""

import json
from pathlib import Path

from model_audit.capture.prepare import prepare_local
from model_audit.quotes import shown

README = """# Toy model

The model asks whether policy A lowers prevalence.
Policy A lowers prevalence by 20% across ten seeds.
This matters because the town chooses a policy from it.
"""
MODEL = """SEEDS = range(10)

def run(policy):
    return 0.8 if policy == "A" else 1.0
"""
PURPOSE = """document_type = "model_description"
open_questions = []

[purpose]
summary = '''A toy model of two policies.'''

[[purpose.citations]]
path = "README.md"
quote = '''# Toy model'''

[[objectives]]
objective_id = "objective-001"
kind = "question"
statement = '''Does policy A lower prevalence?'''
formulation = "explicit"

[[objectives.citations]]
path = "README.md"
quote = '''whether policy A lowers prevalence'''
"""
CANDIDATES = """open_questions = []
unanswered_objectives = []

[[claims]]
claim_id = "claim-001"
statement = '''Policy A lowers prevalence by 20% across ten seeds.'''
claim_type = "finding"
objective_ids = ["objective-001"]
purpose_connection = '''It answers objective-001.'''
conditions = ['''ten seeds''']
support_limitations = ['''No uncertainty is reported.''']

[[claims.citations]]
path = "README.md"
quote = '''Policy A lowers prevalence by 20% across ten seeds.'''
"""
SELECTION = """open_questions = []

[[selected_claims]]
claim_id = "claim-001"
why_fundamental = '''It is the model's answer.'''
contribution_if_false = '''The town's choice would change.'''

[[selected_claims.centrality_citations]]
path = "README.md"
quote = '''the town chooses a policy from it'''
"""
ASSESSMENT = """claim_id = "claim-001"
summary = '''Both rows hold.'''

[[rows]]
row = "statement"
finding = "holds"
because = '''run returns 0.8 for A against 1.0.'''

[[rows.citations]]
path = "model.py"
quote = '''return 0.8 if policy == "A" else 1.0'''

[[rows]]
row = "condition 1"
finding = "holds"
because = '''SEEDS has ten values.'''

[[rows.citations]]
path = "model.py"
quote = '''SEEDS = range(10)'''
"""


def release(folder: Path) -> Path:
    """The toy release, prepared from a local folder."""
    source = folder / "toy-source"
    source.mkdir()
    (source / "README.md").write_text(README)
    (source / "model.py").write_text(MODEL)
    (source / "AGENTS.md").write_text("Coding agents: run make test before committing.\n")
    return prepare_local(source, folder / "toy-release", "https://example.org/toy/1.0.0", "1.0.0")


def run_folder(
    folder: Path, step_one: dict[str, str], claims: dict[str, str], release: Path
) -> Path:
    """A run folder laid out as a chained audit leaves it: its copy of the release, pi's files,
    and one call per session."""
    run = folder / "run"
    conversations = {"find-claims": step_one} | {
        f"claims/{name.removesuffix('.toml')}": {name: text} for name, text in claims.items()
    }
    for where, files in conversations.items():
        out = run / where / "out"
        out.mkdir(parents=True)
        for name, text in files.items():
            (out / name).write_text(text)
        usage = {
            "prompt_tokens": 100,
            "completion_tokens": 10,
            "prompt_tokens_details": {"cached_tokens": 60},
        }
        (run / where / "proxy").mkdir()
        call = {"call": 1, "seconds": 2.5, "usage": usage}
        (run / where / "proxy" / "calls.jsonl").write_text(json.dumps(call) + "\n")
    shown(release, run)
    return run
