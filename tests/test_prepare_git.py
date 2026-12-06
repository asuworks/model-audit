"""A release from a git checkout holds exactly its commit, with the URL and version git gives."""

import json
import subprocess

import pytest
from toy import ASSESSMENT, CANDIDATES, PURPOSE, SELECTION, run_folder
from toy import MODEL as TOY_MODEL
from toy import README as TOY_README

from model_audit import cli
from model_audit.capture.download import release_name
from model_audit.capture.prepare import prepare, web_address
from model_audit.record import assemble
from model_audit.report import render_report


def git(folder, *arguments):
    subprocess.run(
        [
            "git",
            "-C",
            str(folder),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.org",
            *arguments,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "toy-model"
    (folder / "results").mkdir(parents=True)
    (folder / "README.md").write_text("# A toy model\n")
    (folder / "model.py").write_text("x = 1\n")
    (folder / ".gitignore").write_text("results/\n")
    (folder / "results" / "local.csv").write_text("a,b\n")
    (folder / "omf-artifacts").mkdir()
    (folder / "omf-artifacts" / "verification-report.md").write_text("# Verified\n")
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "toy")
    git(folder, "remote", "add", "origin", "git@github.com:owner/toy-model.git")
    return folder


def commit_of(folder) -> str:
    command = ["git", "-C", str(folder), "rev-parse", "--short", "HEAD"]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


def test_a_checkout_becomes_a_release_of_its_commit(checkout, tmp_path, capsys):
    cli.main(["prepare", str(checkout)])
    commit = commit_of(checkout)
    release = tmp_path / "releases" / f"toy-model-{commit}"
    assert json.loads(capsys.readouterr().out) == {"release": str(release)}
    bundle = json.loads((release / "bundle.json").read_text())
    assert bundle["release_url"] == "https://github.com/owner/toy-model"
    assert {path.name for path in (release / "inputs").iterdir()} >= {"README.md", "model.py"}
    assert not (release / "inputs" / ".git").exists()
    assert not (release / "inputs" / "results").exists()
    assert json.loads((release / "snapshot.json").read_text())["release_version"] == commit


def test_uncommitted_changes_are_refused(checkout, capsys):
    (checkout / "notes.md").write_text("not committed\n")
    with pytest.raises(SystemExit):
        cli.main(["prepare", str(checkout)])
    assert "has uncommitted changes" in json.loads(capsys.readouterr().err)["error"]


def test_a_plain_folder_needs_its_url_and_version(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "model.py").write_text("x = 1\n")
    with pytest.raises(SystemExit):
        cli.main(["prepare", "plain"])
    assert "needs a release URL and version" in json.loads(capsys.readouterr().err)["error"]
    url = "https://example.org/plain"
    cli.main(["prepare", "plain", "--release-url", url, "--release-version", "1.0"])
    assert json.loads(capsys.readouterr().out) == {"release": str(tmp_path / "releases/plain-1.0")}


@pytest.mark.parametrize(
    ("remote", "address"),
    [
        ("git@github.com:owner/model.git", "https://github.com/owner/model"),
        ("ssh://git@github.com/owner/model.git", "https://github.com/owner/model"),
        ("https://github.com/owner/model.git", "https://github.com/owner/model"),
        ("https://user:token@gitlab.com/group/model", "https://gitlab.com/group/model"),
    ],
)
def test_a_remote_becomes_its_web_address_without_credentials(remote, address):
    assert web_address(remote) == address


def test_a_local_remote_has_no_web_address():
    with pytest.raises(ValueError, match="has no web address"):
        web_address("/srv/git/model.git")


def test_a_comses_release_is_named_after_its_codebase_and_version():
    codebase = "https://www.comses.net/codebases/7f3a1b2c-1111-2222-3333-444455556666"
    assert release_name(f"{codebase}/releases/1.2.0/") == "7f3a1b2c-1.2.0"
    shared = "https://www.comses.net/codebase-release/0a1b2c3d-1111-2222-3333-444455556666/"
    assert release_name(shared) == "0a1b2c3d"


def test_excluded_paths_are_left_out_and_recorded(checkout, tmp_path, capsys):
    cli.main(["prepare", str(checkout), "--exclude", "omf-artifacts/", "--output", "excluded"])
    release = tmp_path / "excluded"
    assert not (release / "inputs" / "omf-artifacts").exists()
    assert (release / "inputs" / "model.py").is_file()
    assert json.loads((release / "bundle.json").read_text())["excluded"] == ["omf-artifacts"]
    assert (checkout / "omf-artifacts" / "verification-report.md").is_file()


@pytest.mark.parametrize(
    ("path", "error"), [("nope", "Nothing at nope"), ("../toy-model", "Unsafe relative path")]
)
def test_an_exclusion_must_name_a_path_inside_the_release(checkout, capsys, path, error):
    with pytest.raises(SystemExit):
        cli.main(["prepare", str(checkout), "--exclude", path])
    assert error in json.loads(capsys.readouterr().err)["error"]


def test_the_report_names_what_was_excluded(tmp_path):
    source = tmp_path / "toy-source"
    source.mkdir()
    (source / "README.md").write_text(TOY_README)
    (source / "model.py").write_text(TOY_MODEL)
    (source / "notes").mkdir()
    (source / "notes" / "draft.md").write_text("A draft.\n")
    url = "https://example.org/toy/1.0.0"
    release = prepare(source, tmp_path / "release", url, "1.0.0", ("notes",))
    run = run_folder(
        tmp_path,
        {"purpose.toml": PURPOSE, "candidates.toml": CANDIDATES, "selection.toml": SELECTION},
        {"claim-001.toml": ASSESSMENT},
        release,
    )
    record, _ = assemble(run, "pi test")
    assert record.excluded_from_release == ("notes",)
    assert "Excluded from the release when it was made, so not seen by the audit: `notes`." in (
        render_report(record)
    )
