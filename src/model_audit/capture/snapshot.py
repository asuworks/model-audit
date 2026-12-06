"""Generate a release manifest from local files without executing model code."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from model_audit.common import ReleaseSnapshot


def _role(path: Path) -> str:
    name = path.name.lower()
    suffix = path.suffix.lower()
    if name in {"codemeta.json", "citation.cff"} or name.startswith(("license", "copying")):
        return "metadata"
    if name in {
        "pyproject.toml",
        "requirements.txt",
        "environment.yml",
        "environment.yaml",
        "dockerfile",
        "docker-compose.yml",
        "uv.lock",
        "poetry.lock",
        "package.json",
    }:
        return "environment"
    if suffix in {
        ".nlogo",
        ".nlogox",
        ".nls",
        ".py",
        ".r",
        ".jl",
        ".java",
        ".c",
        ".cpp",
        ".h",
        ".js",
        ".ts",
        ".m",
        ".ipynb",
    }:
        return "source_code"
    if name.startswith("readme"):
        return "documentation"
    if suffix == ".txt" and "data" in {part.lower() for part in path.parts[:-1]}:
        return "data"
    if suffix in {".pdf", ".md", ".rst", ".txt", ".docx"}:
        return "documentation"
    if suffix in {".csv", ".tsv", ".parquet", ".npy", ".npz", ".xlsx"}:
        return "data"
    return "other"


def _walk_error(error: OSError) -> None:
    raise error


def build_snapshot(
    folder: Path, *, release_url: str | None = None, release_version: str | None = None
) -> ReleaseSnapshot:
    folder = folder.resolve()
    if not folder.is_dir():
        raise ValueError(f"Not a model folder: {folder}")

    files = []
    for directory, subdirectories, filenames in folder.walk(on_error=_walk_error):
        for name in (*subdirectories, *filenames):
            path = directory / name
            if path.is_symlink():
                raise ValueError(f"Symlinks are not supported: {path}")
            if path.is_file():
                files.append(path)
            elif not path.is_dir():
                raise ValueError(f"Not a regular file or directory: {path}")
    if not files:
        raise ValueError(f"Model folder contains no files: {folder}")

    metadata = {}
    metadata_path = folder / "codemeta.json"
    if metadata_path.is_file() and (release_url is None or release_version is None):
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError("codemeta.json must contain a JSON object")
    version = release_version if release_version is not None else metadata.get("version")
    url = release_url
    if url is None:
        download_url = metadata.get("downloadUrl")
        if isinstance(download_url, str):
            parsed = urlsplit(download_url)
            if parsed.hostname in {"comses.net", "www.comses.net"} and parsed.path.endswith(
                f"/releases/{version}/download/"
            ):
                url = parsed._replace(
                    path=parsed.path.removesuffix("download/"), query="", fragment=""
                ).geturl()
        url = url or metadata.get("url") or metadata.get("@id")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("Supply --release-version; codemeta.json has no usable version")
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Supply --release-url; codemeta.json has no usable release URL")

    artifacts = []
    for path in sorted(files):
        relative = path.relative_to(folder).as_posix()
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        artifacts.append(
            {
                "artifact_id": relative,
                "path": relative,
                "role": _role(Path(relative)),
                "sha256": digest,
            }
        )
    return ReleaseSnapshot.model_validate(
        {
            "snapshot_id": f"{folder.name}-{uuid4()}",
            "release_url": url,
            "release_version": version,
            "captured_at": datetime.now(UTC),
            "artifacts": artifacts,
        }
    )
