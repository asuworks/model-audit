"""Prepare document representations and a verifiable release bundle."""

import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from model_audit.capture.documents import (
    ADAPTER_SUFFIXES,
    ADAPTERS,
    DocumentUnavailable,
    adapted_prose,
    adapter_limits,
    read_text,
)
from model_audit.capture.snapshot import build_snapshot
from model_audit.common import (
    RELEASES_FOLDER,
    ReleaseSnapshot,
    digest,
    inside,
    now,
    read_json,
    verify_files,
    write_json,
)


def finish_bundle(
    root: Path,
    url: str,
    version: str,
    metadata: dict | None = None,
    excluded: tuple[str, ...] = (),
) -> dict:
    if (root / "acquisition-failure.json").exists():
        raise ValueError("Cannot prepare a failed acquisition")
    inputs = root / "inputs"
    warnings = []
    derivations = []
    if (inputs / "_audit").exists():
        raise ValueError("The archive uses the reserved _audit directory")
    original = build_snapshot(inputs, release_url=url, release_version=version)
    derived = inputs / "_audit"
    derived.mkdir()
    if metadata:
        codebase = metadata.get("codebase", {})
        description = codebase.get("description")
        if description:
            metadata_path = root / "metadata.json"
            if not metadata_path.exists():
                write_json(metadata_path, metadata)
            elif read_json(metadata_path) != metadata:
                raise ValueError("Captured metadata differs from the preparation input")
            target = derived / "release-description.md"
            target.write_text(
                f"# {codebase.get('title', 'CoMSES release')}\n\n{description}\n\n"
                f"## Release notes\n\n{metadata.get('releaseNotes', '')}\n",
                encoding="utf-8",
            )
            derivations.append(
                {
                    "artifact_id": target.relative_to(inputs).as_posix(),
                    "source": "metadata.json",
                    "source_sha256": digest(metadata_path),
                    "method": "CoMSES description fields",
                    "mapping": ["/codebase/title", "/codebase/description", "/releaseNotes"],
                }
            )
        associated = codebase.get("associatedPublicationText")
        warnings.append(
            "Associated publications are not automatically retrieved. "
            + (
                f"Release publication references: {associated}"
                if associated
                else "No associated-publication link was supplied in the release metadata."
            )
        )
    outcomes = []
    documents = {item["artifact_id"] for item in derivations}
    for artifact in original.artifacts:
        path = inside(inputs, artifact.path)
        suffix = path.suffix.lower()
        candidate = artifact.role == "documentation" or suffix in ADAPTER_SUFFIXES
        outcome = {
            "artifact_id": artifact.artifact_id,
            "source_sha256": artifact.sha256,
            "source_bytes": path.stat().st_size,
            "prose_candidate": candidate,
            "status": "not_eligible",
            "reason": f"artifact_role:{artifact.role}",
            "adapter": ADAPTERS.get(suffix),
            "derived_artifact_id": None,
            "derived_sha256": None,
            "mapping": [],
            "limitations": "",
        }
        try:
            if suffix in ADAPTER_SUFFIXES:
                result = adapted_prose(path)
                text = result.pop("text")
                outcome.update(result)
                if outcome["status"] == "available":
                    target = derived / (
                        artifact.path + (".info.md" if suffix == ".nlogo" else ".prose.md")
                    )
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("x", encoding="utf-8") as stream:
                        stream.write(text)
                    derivative_id = target.relative_to(inputs).as_posix()
                    outcome.update(derived_artifact_id=derivative_id, derived_sha256=digest(target))
                    documents.add(derivative_id)
                    derivations.append(
                        {
                            "artifact_id": derivative_id,
                            "source": artifact.path,
                            "source_sha256": artifact.sha256,
                            "method": result["adapter"],
                            "mapping": result["mapping"],
                            "limitations": result["limitations"],
                        }
                    )
            elif candidate:
                if suffix in {".md", ".txt", ".rst"}:
                    outcome["adapter"] = "utf8_text"
                    if not read_text(path).strip():
                        outcome.update(status="no_prose", reason="empty_document")
                        outcomes.append(outcome)
                        warnings.append(f"Documentation prose no_prose for {artifact.artifact_id}")
                        continue
                else:
                    raise DocumentUnavailable("unsupported_format", unsupported=True)
                outcome.update(status="available", reason=None)
                documents.add(artifact.artifact_id)
        except DocumentUnavailable as error:
            outcome.update(status=error.status, reason=error.reason)
        if candidate and outcome["status"] != "available":
            warnings.append(
                f"Documentation prose {outcome['status']} for {artifact.artifact_id}: "
                f"{outcome['reason']}"
            )
        outcomes.append(outcome)
    verify_files(inputs, {a.path: a.sha256 for a in original.artifacts})
    snapshot = build_snapshot(inputs, release_url=url, release_version=version)
    archive = root / "archive.zip"
    if archive.exists():
        snapshot = ReleaseSnapshot.model_validate(
            {
                **snapshot.model_dump(mode="json"),
                "archive_sha256": digest(archive),
            }
        )
    write_json(
        root / "preparation.json",
        {
            "schema_version": 1,
            "kind": "document_preparation",
            "prose_adapter_limits": adapter_limits(),
            "outcomes": outcomes,
            "eligible_document_ids": sorted(documents),
        },
    )
    write_json(root / "snapshot.json", snapshot)
    manifest = {
        "schema_version": 1,
        "prepared_at": now(),
        "kind": "prepared_release",
        "release_url": url,
        "excluded": list(excluded),
        "snapshot_sha256": digest(root / "snapshot.json"),
        "documents": sorted(documents),
        "preparation": "preparation.json",
        "implementation": [
            a.artifact_id for a in snapshot.artifacts if a.role in {"source_code", "environment"}
        ],
        "derivations": derivations,
        "limitations": warnings,
        "files": {
            p.relative_to(root).as_posix(): digest(p)
            for p in sorted(root.rglob("*"))
            if p.is_file()
        },
    }
    acquisition = root / "acquisition.json"
    if acquisition.is_file() and read_json(acquisition).get("kind") == "comses_acquisition":
        manifest["acquisition"] = "acquisition.json"
    write_json(root / "bundle.json", manifest)
    return manifest


def verify_bundle(root: Path) -> tuple[dict, ReleaseSnapshot]:
    if (root / "acquisition-failure.json").exists():
        raise ValueError("Cannot use a failed acquisition as a bundle")
    manifest = read_json(root / "bundle.json")
    if manifest.get("schema_version") != 1:
        raise ValueError("Unsupported bundle schema")
    verify_files(root, manifest["files"])
    if digest(root / "snapshot.json") != manifest["snapshot_sha256"]:
        raise ValueError("Snapshot changed")
    snapshot = ReleaseSnapshot.model_validate_json((root / "snapshot.json").read_text())
    acquisition = root / "acquisition.json"
    if manifest.get("acquisition") is not None or (
        acquisition.is_file() and read_json(acquisition).get("kind") == "comses_acquisition"
    ):
        from model_audit.capture.download import verify_acquisition

        verify_acquisition(root, manifest, snapshot)
    verify_files(root / "inputs", {a.path: a.sha256 for a in snapshot.artifacts})
    actual = {
        p.relative_to(root / "inputs").as_posix()
        for p in (root / "inputs").rglob("*")
        if p.is_file()
    }
    if actual != {a.path for a in snapshot.artifacts}:
        raise ValueError("Bundle contains unrecorded input files")
    ids = {a.artifact_id: a for a in snapshot.artifacts}
    if any(item not in ids or ids[item].role != "documentation" for item in manifest["documents"]):
        raise ValueError("Document selection contains a non-document artifact")
    if any(
        item not in ids or ids[item].role not in {"source_code", "environment"}
        for item in manifest["implementation"]
    ):
        raise ValueError("Implementation selection contains an invalid artifact")
    if snapshot.archive_sha256 is not None:
        if (
            not (root / "archive.zip").is_file()
            or digest(root / "archive.zip") != snapshot.archive_sha256
        ):
            raise ValueError("Original download archive is missing or changed")
    if manifest.get("preparation") is not None or (root / "preparation.json").is_file():
        try:
            verify_preparation(root, manifest, snapshot)
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("Malformed document preparation record") from error
    return manifest, snapshot


def verify_preparation(root: Path, manifest: dict, snapshot: ReleaseSnapshot) -> None:
    if manifest["preparation"] != "preparation.json" or "preparation.json" not in manifest["files"]:
        raise ValueError("Document preparation is not covered by bundle hashes")
    record = read_json(root / "preparation.json")
    if record["schema_version"] != 1 or record["kind"] != "document_preparation":
        raise ValueError("Unsupported document preparation record")
    ids = {a.artifact_id: a for a in snapshot.artifacts}
    outcomes = {item["artifact_id"]: item for item in record["outcomes"]}
    originals = {key for key in ids if not key.startswith("_audit/")}
    if set(outcomes) != originals or len(outcomes) != len(record["outcomes"]):
        raise ValueError("Document preparation does not account for every captured original")
    documents = {
        item["artifact_id"] for item in manifest["derivations"] if item["source"] == "metadata.json"
    }
    for derivation in manifest["derivations"]:
        if derivation["source"] == "metadata.json" and (
            "metadata.json" not in manifest["files"]
            or derivation["source_sha256"] != digest(root / "metadata.json")
        ):
            raise ValueError("Document preparation metadata source binding changed")
    for key, item in outcomes.items():
        if (
            item["source_sha256"] != ids[key].sha256
            or item["source_bytes"] != inside(root / "inputs", ids[key].path).stat().st_size
        ):
            raise ValueError("Document preparation is bound to a different source")
        if item["status"] not in {
            "available",
            "no_prose",
            "unavailable",
            "unsupported",
            "not_eligible",
        }:
            raise ValueError("Invalid document preparation status")
        if item["prose_candidate"] is not (item["status"] != "not_eligible"):
            raise ValueError("Document preparation confuses excluded and unavailable scope")
        derivative = item["derived_artifact_id"]
        if derivative is not None:
            if (
                item["status"] != "available"
                or derivative not in ids
                or ids[derivative].role != "documentation"
                or ids[derivative].sha256 != item["derived_sha256"]
                or not item["mapping"]
            ):
                raise ValueError("Invalid document preparation derivative")
            lines = len(inside(root / "inputs", ids[derivative].path).read_text().splitlines())
            for mapping in item["mapping"]:
                span = mapping["derived_lines"]
                if not 1 <= span["start"] <= span["end"] <= lines:
                    raise ValueError("Document preparation mapping exceeds its derivative")
            matches = [d for d in manifest["derivations"] if d["artifact_id"] == derivative]
            if len(matches) != 1 or any(
                matches[0][field] != value
                for field, value in {
                    "source": key,
                    "source_sha256": item["source_sha256"],
                    "method": item["adapter"],
                    "mapping": item["mapping"],
                }.items()
            ):
                raise ValueError("Document preparation derivation records disagree")
        if item["status"] == "available":
            documents.add(derivative or key)
    if (
        sorted(documents) != record["eligible_document_ids"]
        or sorted(documents) != manifest["documents"]
    ):
        raise ValueError("Document preparation eligible scope disagrees with the bundle")


def prepare_local(
    source: Path, output: Path, url: str, version: str, excluded: tuple[str, ...] = ()
) -> Path:
    output = output.absolute()
    source = source.resolve()
    original = build_snapshot(source, release_url=url, release_version=version)
    if output.exists() or output.is_symlink() or output.is_relative_to(source):
        raise ValueError("Choose a new output directory outside the original input folder")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".audit-prepare-", dir=output.parent) as temporary:
        root = Path(temporary) / "bundle"
        root.mkdir()
        shutil.copytree(source, root / "inputs")
        verify_files(root / "inputs", {a.path: a.sha256 for a in original.artifacts})
        finish_bundle(root, url, version, excluded=excluded)
        shutil.move(str(root), output)
    return output


# A release from a local folder or a git checkout


def prepare(
    source: Path,
    output: Path | None,
    url: str | None,
    version: str | None,
    exclude: tuple[str, ...] = (),
) -> Path:
    """A release from a local folder, by default in releases/<folder>-<version>.

    A git checkout gives the files of its commit, without .git or untracked and ignored files; its
    URL and version default to its origin remote and short commit, and it must be fully committed.
    The paths in `exclude` are left out of the release, which records them.
    """
    name = source.resolve().name
    checkout = (source / ".git").exists()
    if checkout:
        if git(source, "status", "--porcelain"):
            raise ValueError(f"{source} has uncommitted changes; commit them first")
        url = url or web_address(git(source, "remote", "get-url", "origin"))
        version = version or git(source, "rev-parse", "--short", "HEAD")
    elif url is None or version is None:
        raise ValueError("A folder that is not a git checkout needs a release URL and version")
    output = output or Path(RELEASES_FOLDER) / f"{name}-{version}"
    with tempfile.TemporaryDirectory(prefix="model-audit-release-") as scratch:
        staged = Path(scratch) / name
        if checkout:
            export_commit(source, staged)
        else:
            shutil.copytree(source, staged, symlinks=True)
        excluded = tuple(sorted({path.strip("/") for path in exclude}))
        for path in excluded:
            target = inside(staged, path)
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            else:
                raise ValueError(f"Nothing at {path} in {source} to exclude")
        return prepare_local(staged, output, url, version, excluded)


def git(source: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(source), *arguments], capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise ValueError(f"git {arguments[0]} failed in {source}: {done.stderr.strip()}")
    return done.stdout.strip()


def web_address(remote: str) -> str:
    """A git remote as the https address of its repository, without credentials."""
    scp = re.fullmatch(r"(?:[^@/]+@)?([^:/]+):(?!//)(.+)", remote)
    if scp:
        host, path = scp.groups()
    else:
        parts = urlsplit(remote)
        if not parts.hostname:
            raise ValueError(f"The remote {remote!r} has no web address; give the release URL")
        host, path = parts.hostname, parts.path
    return f"https://{host}/{path.strip('/').removesuffix('.git')}"


def export_commit(source: Path, folder: Path) -> None:
    """The files of the checked-out commit, as `git archive` gives them."""
    folder.mkdir(parents=True)
    with subprocess.Popen(
        ["git", "-C", str(source), "archive", "--format=tar", "HEAD"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as archive:
        assert archive.stdout is not None
        with tarfile.open(fileobj=archive.stdout, mode="r|") as files:
            files.extractall(folder, filter="data")
    if archive.returncode != 0:
        raise ValueError(f"git archive failed in {source}")
