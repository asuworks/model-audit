"""The command line prepares a release and starts an audit with the images it resolves."""

import json

import pytest
from configs import CONFIG_TOML, config_text
from toy import release

from model_audit import cli


def test_prepare_writes_a_verifiable_release(tmp_path, capsys):
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").write_text("# A model\n")
    (source / "model.py").write_text("x = 1\n")
    output = tmp_path / "release"
    cli.main(
        [
            "prepare",
            str(source),
            "--output",
            str(output),
            "--release-url",
            "https://example.org/model/1.0",
            "--release-version",
            "1.0",
        ]
    )
    assert json.loads(capsys.readouterr().out) == {"release": str(output)}
    assert (output / "bundle.json").is_file() and (output / "inputs" / "model.py").is_file()


@pytest.fixture
def toy(tmp_path) -> str:
    return str(release(tmp_path))


@pytest.fixture
def started(monkeypatch) -> dict:
    """What the audit command started the audit with."""
    started = {}
    monkeypatch.setattr(cli, "image_id", lambda reference: f"id-of:{reference}")
    monkeypatch.setattr(cli, "credential", lambda env_file: f"key-from:{env_file}")
    monkeypatch.setattr(cli.c, "pi_version", lambda image: f"version-in:{image}")

    def audit(release, run, settings):
        started.update(release=release, run=run, settings=settings)
        return {"record": {"written": started.get("written", True)}}

    monkeypatch.setattr(cli, "audit", audit)
    return started


def test_audit_reads_its_config_resolves_both_images_and_reads_the_key(
    tmp_path, toy, started, capsys
):
    key, chosen = tmp_path / "asu.env", tmp_path / "chosen.toml"
    chosen.write_text(config_text({"steps": {"check_claim": {"model": "glm-5-3"}}}))
    files = ["--env-file", str(key), "--config", str(chosen)]
    cli.main(["audit", "--release", toy, "--run", "w", *files])
    settings = started["settings"]
    assert settings.pi_image == "id-of:model-audit-pi"
    assert settings.pi_version == "version-in:id-of:model-audit-pi"
    assert settings.forwarder_image.startswith("id-of:alpine/socat@sha256:")
    assert settings.key == f"key-from:{key}"
    assert settings.config.steps.check_claim.model == "glm-5-3"
    assert settings.config.text == chosen.read_text()
    assert json.loads(capsys.readouterr().out) == {"record": {"written": True}}


def test_an_audit_without_a_record_exits_with_1_after_printing_its_result(toy, started, capsys):
    started["written"] = False
    with pytest.raises(SystemExit) as stop:
        cli.main(["audit", "--release", toy, "--run", "w", "--config", str(CONFIG_TOML)])
    assert stop.value.code == 1
    assert json.loads(capsys.readouterr().out) == {"record": {"written": False}}


def test_audit_reads_audit_toml_in_the_working_folder_by_default(toy, started, monkeypatch):
    monkeypatch.chdir(CONFIG_TOML.parent)
    cli.main(["audit", "--release", toy, "--run", "w"])
    assert started["settings"].config.text == CONFIG_TOML.read_text()


def test_a_mistake_in_the_config_stops_the_audit_before_it_starts(tmp_path, started, capsys):
    chosen = tmp_path / "chosen.toml"
    chosen.write_text(config_text({"audit": {"calls": 0}}))
    with pytest.raises(SystemExit):
        cli.main(["audit", "--release", "r", "--run", "w", "--config", str(chosen)])
    error = json.loads(capsys.readouterr().err)["error"]
    assert error.startswith(f"ConfigError: {chosen}: audit.calls: ") and "settings" not in started


def test_errors_are_reported_without_a_traceback(tmp_path, capsys):
    try:
        cli.main(
            [
                "prepare",
                str(tmp_path / "missing"),
                "--output",
                str(tmp_path / "o"),
                "--release-url",
                "https://example.org/x",
                "--release-version",
                "1",
            ]
        )
    except SystemExit as stop:
        assert stop.code == 1
    assert "error" in json.loads(capsys.readouterr().err)


def test_a_missing_release_stops_the_audit_before_it_starts(tmp_path, started, capsys):
    with pytest.raises(SystemExit):
        cli.main(["audit", "--release", str(tmp_path / "none"), "--run", str(tmp_path / "run")])
    assert "No release folder" in json.loads(capsys.readouterr().err)["error"]
    assert "settings" not in started and not (tmp_path / "run").exists()


def test_audit_in_the_background_starts_the_same_audit_on_its_own(
    tmp_path, toy, monkeypatch, capsys
):
    started = {}

    def start(command, run):
        started.update(command=command, run=run)
        return run.with_name(run.name + ".log")

    monkeypatch.setattr(cli, "start", start)
    run = tmp_path / "runs" / "one"
    background = ["--config", str(CONFIG_TOML), "--background"]
    cli.main(["audit", "--release", toy, "--run", str(run), *background])
    assert started["command"][1:4] == ["-m", "model_audit", "audit"]
    assert "--background" not in started["command"] and started["run"] == run
    assert ["--run", str(run)] == started["command"][6:8]
    assert json.loads(capsys.readouterr().out) == {"run": str(run), "log": f"{run}.log"}


def test_watch_and_stop_exit_with_their_code_and_ctrl_c_only_stops_watching(monkeypatch, capsys):
    monkeypatch.setattr(cli, "watch", lambda run: 1)
    monkeypatch.setattr(cli, "stop", lambda run: 0)
    for command, code in (("watch", 1), ("stop", 0)):
        with pytest.raises(SystemExit) as stop:
            cli.main([command, "--run", "runs/one"])
        assert stop.value.code == code

    def interrupted(run):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "watch", interrupted)
    with pytest.raises(SystemExit) as stop:
        cli.main(["watch", "--run", "runs/one"])
    assert stop.value.code == 130
    assert "the audit goes on" in capsys.readouterr().out
