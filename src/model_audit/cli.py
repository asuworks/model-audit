"""The command line: make a release, audit it, and follow or stop the audit."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from model_audit import containers as c
from model_audit.audit import audit
from model_audit.capture.download import download, release_name
from model_audit.capture.prepare import prepare, verify_bundle
from model_audit.common import CONFIG_FILE, RELEASES_FOLDER
from model_audit.config import read_config
from model_audit.gateway import credential
from model_audit.pi import Settings
from model_audit.progress import start, stop, watch

ENV_FILE = Path(".env")


def image_id(reference: str) -> str:
    """The immutable ID of a local image, given its tag or digest."""
    return c.docker("image", "inspect", "--format", "{{.Id}}", reference).decode().strip()


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="model-audit", description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    command = commands.add_parser("download", help="download a CoMSES release and prepare it")
    command.add_argument("url")
    command.add_argument(
        "--output", type=Path, help="new folder (default: releases/<codebase>-<version>)"
    )
    command = commands.add_parser(
        "prepare", help="prepare a release from a git checkout's commit or a local folder"
    )
    command.add_argument("source", type=Path)
    command.add_argument(
        "--output", type=Path, help="new folder (default: releases/<folder>-<version>)"
    )
    command.add_argument("--release-url", help="default for a git checkout: its origin remote")
    command.add_argument("--release-version", help="default for a git checkout: its short commit")
    command.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="PATH",
        help="a file or folder to leave out of the release, which records it; may be repeated",
    )
    command = commands.add_parser("audit", help="audit a prepared release")
    command.add_argument("--release", type=Path, required=True, help="a prepared release folder")
    command.add_argument("--run", type=Path, required=True, help="new folder for this audit")
    command.add_argument(
        "--config",
        type=Path,
        default=Path(CONFIG_FILE),
        help="the models, reasoning levels and limits of the audit",
    )
    command.add_argument("--pi-image", default=c.PI_IMAGE, help="tag or ID of pi's image")
    command.add_argument("--forwarder-image", default=c.FORWARDER_IMAGE)
    command.add_argument("--env-file", type=Path, default=ENV_FILE, help="file with ASU_RC_API_KEY")
    command.add_argument(
        "--background",
        action="store_true",
        help="start the audit on its own, output in <run>.log, and return once it runs",
    )
    for name, about in (("watch", "follow an audit until it ends"), ("stop", "stop an audit")):
        command = commands.add_parser(name, help=about)
        command.add_argument("--run", type=Path, required=True, help="the audit's run folder")
    return root


def execute(args: argparse.Namespace) -> dict:
    match args.command:
        case "download":
            output = args.output or Path(RELEASES_FOLDER) / release_name(args.url)
            return {"release": str(download(args.url, output))}
        case "prepare":
            release = prepare(
                args.source,
                args.output,
                args.release_url,
                args.release_version,
                tuple(args.exclude),
            )
            return {"release": str(release)}
        case _:
            config = read_config(args.config)
            if not args.release.is_dir():
                raise ValueError(f"No release folder {args.release}")
            verify_bundle(args.release)
            if args.background:
                command = [sys.executable, "-m", "model_audit", "audit"]
                command += ["--release", str(args.release), "--run", str(args.run)]
                command += ["--config", str(args.config), "--env-file", str(args.env_file)]
                command += ["--pi-image", args.pi_image, "--forwarder-image", args.forwarder_image]
                return {"run": str(args.run), "log": str(start(command, args.run))}
            pi_image = image_id(args.pi_image)
            settings = Settings(
                pi_image,
                image_id(args.forwarder_image),
                config,
                credential(args.env_file),
                pi_version=c.pi_version(pi_image),
            )
            return audit(args.release, args.run, settings)


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    try:
        if args.command in {"watch", "stop"}:
            raise SystemExit((watch if args.command == "watch" else stop)(args.run))
        result = execute(args)
    except KeyboardInterrupt:
        if args.command != "watch":
            raise
        print(f"Stopped following {args.run}; the audit goes on (make stop ends it).")
        raise SystemExit(130) from None
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": f"{type(error).__name__}: {error}"}), file=sys.stderr)
        raise SystemExit(1) from error
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result.get("record", {"written": True})["written"]:
        raise SystemExit(1)
