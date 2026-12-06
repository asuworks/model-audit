import hashlib
import json

import pytest

from model_audit.capture.snapshot import build_snapshot


def test_text_data_classification_uses_release_relative_paths_and_keeps_precedence(tmp_path):
    source = tmp_path / "data" / "release"
    names = ["notes.txt", "data/values.txt", "data/README.txt", "data/requirements.txt"]
    for name in names:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("captured text")
    snapshot = build_snapshot(
        source, release_url="https://example.org/release", release_version="1"
    )
    assert {a.path: a.role for a in snapshot.artifacts} == {
        "notes.txt": "documentation",
        "data/values.txt": "data",
        "data/README.txt": "documentation",
        "data/requirements.txt": "environment",
    }


def test_files_get_canonical_ids_hashes_and_roles(tmp_path):
    folder = tmp_path / "model"
    (folder / "docs").mkdir(parents=True)
    (folder / "code").mkdir()
    contents = {
        "docs/manual.md": b"# Initialization\nPopulation defaults to 10.\n",
        "code/model.py": b"from pathlib import Path\nPath('executed.txt').touch()\n",
        "LICENSE": b"Example license text\n",
        "codemeta.json": json.dumps(
            {
                "version": "1.0.0",
                "url": "https://doi.org/10.1234/example",
                "downloadUrl": "https://www.comses.net/codebases/example/releases/1.0.0/download/",
            }
        ).encode(),
    }
    for name, data in contents.items():
        (folder / name).write_bytes(data)
    snapshot = build_snapshot(folder)
    assert str(snapshot.release_url) == "https://www.comses.net/codebases/example/releases/1.0.0/"
    assert snapshot.release_version == "1.0.0"
    assert [item.artifact_id for item in snapshot.artifacts] == sorted(contents)
    assert {item.path: item.role for item in snapshot.artifacts} == {
        "LICENSE": "metadata",
        "code/model.py": "source_code",
        "codemeta.json": "metadata",
        "docs/manual.md": "documentation",
    }
    for item in snapshot.artifacts:
        assert item.sha256 == hashlib.sha256(contents[item.path]).hexdigest()
    assert not (tmp_path / "executed.txt").exists()


@pytest.mark.parametrize("problem", ["missing_metadata", "empty", "invalid_json", "not_a_folder"])
def test_unusable_inputs_are_errors(tmp_path, problem):
    folder = tmp_path / "model"
    if problem != "not_a_folder":
        folder.mkdir()
    if problem == "missing_metadata":
        (folder / "README.md").write_text("Example model\n")
    elif problem == "invalid_json":
        (folder / "codemeta.json").write_text("invalid JSON")
    with pytest.raises((OSError, ValueError)):
        build_snapshot(folder)


@pytest.mark.parametrize("directory_link", [False, True])
def test_links_outside_the_release_are_rejected(tmp_path, directory_link):
    folder = tmp_path / "model"
    folder.mkdir()
    target = tmp_path / "outside"
    if directory_link:
        target.mkdir()
    else:
        target.write_text("external content")
    (folder / "linked").symlink_to(target, target_is_directory=directory_link)
    with pytest.raises(ValueError, match="Symlinks are not supported"):
        build_snapshot(folder, release_url="https://example.org/release", release_version="1.0")
