import stat
import zipfile

import pytest

from model_audit.capture import download as downloading
from model_audit.capture.download import release_url, unpack
from model_audit.capture.prepare import prepare_local, verify_bundle

URL = "https://www.comses.net/codebases/test-model/releases/1.0.0/"


@pytest.mark.parametrize(
    "url",
    [
        "http://www.comses.net/codebases/test/releases/1.0.0/",
        "https://comses.net.evil.example/codebases/test/releases/1.0.0/",
        "https://user:password@www.comses.net/codebases/test/releases/1.0.0/",
        "https://www.comses.net:444/codebases/test/releases/1.0.0/",
        "https://www.comses.net/codebases/test/",
        URL + "?redirect=elsewhere",
        URL + "#fragment",
    ],
)
def test_release_url_rejects_nonrelease_targets(url):
    with pytest.raises(ValueError):
        release_url(url)


def test_release_url_normalizes_hostname_and_trailing_slash():
    assert release_url(URL.replace("www.", "").rstrip("/")) == (URL, "test-model", "1.0.0")


@pytest.mark.parametrize("name", ["../outside", "/absolute", "C:/outside", "a\\b", "a/../b"])
def test_zip_rejects_paths_that_escape_or_change_meaning(tmp_path, name):
    archive = tmp_path / "model.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr(name, "payload")
    with pytest.raises(ValueError):
        unpack(archive, tmp_path / "inputs")
    assert not (tmp_path / "outside").exists()


def test_zip_rejects_links(tmp_path):
    archive = tmp_path / "model.zip"
    entry = zipfile.ZipInfo("link")
    entry.create_system = 3
    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr(entry, "../../other")
    with pytest.raises(ValueError, match="link or special"):
        unpack(archive, tmp_path / "inputs")


def test_zip_rejects_duplicate_members(tmp_path):
    archive = tmp_path / "model.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("README.md", "one")
        with pytest.warns(UserWarning):
            package.writestr("README.md", "two")
    with pytest.raises(ValueError, match="Duplicate"):
        unpack(archive, tmp_path / "inputs")


def test_zip_limits_expanded_size(tmp_path, monkeypatch):
    archive = tmp_path / "model.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("file", "x" * 20)
    monkeypatch.setattr(downloading, "MAX_EXPANDED", 10)
    with pytest.raises(ValueError, match="expanded-size"):
        unpack(archive, tmp_path / "inputs")


def test_prepare_separates_netlogo_info_and_detects_changes(tmp_path):
    source = tmp_path / "original"
    source.mkdir()
    original = "source-code\n@#$#@#$#@\ninterface\n@#$#@#$#@\n# Purpose\nExplain storage.\n"
    (source / "model.nlogo").write_text(original)
    (source / "model.py").write_text("raise RuntimeError('must never execute')\n")
    (source / "README.md").write_text("Storage delays runoff.\n")
    bundle = prepare_local(source, tmp_path / "bundle", URL, "1.0.0")
    manifest, snapshot = verify_bundle(bundle)
    info = bundle / "inputs/_audit/model.nlogo.info.md"
    assert info.read_text() == "\n# Purpose\nExplain storage.\n"
    assert "_audit/model.nlogo.info.md" in manifest["documents"]
    assert "model.nlogo" not in manifest["documents"]
    assert "model.py" in manifest["implementation"]
    assert (source / "model.nlogo").read_text() == original
    assert snapshot.release_version == "1.0.0"
    info.write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        verify_bundle(bundle)


def test_input_symlinks_and_extra_files_are_rejected(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").write_text("Document.")
    (source / "alias").symlink_to(source / "README.md")
    with pytest.raises(ValueError, match="Symlinks"):
        prepare_local(source, tmp_path / "bundle", URL, "1.0.0")
    (source / "alias").unlink()
    bundle = prepare_local(source, tmp_path / "bundle", URL, "1.0.0")
    (bundle / "inputs/extra.py").write_text("unrecorded")
    with pytest.raises(ValueError, match="unrecorded"):
        verify_bundle(bundle)
