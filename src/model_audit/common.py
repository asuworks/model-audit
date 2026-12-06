"""What every step shares: files and hashes, base record types, loading pi's TOML files,
the prompts, and the run folder's manifest."""

import hashlib
import json
import re
import tomllib
import typing
from collections.abc import Iterable
from datetime import UTC, datetime
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

# Files and hashes


def now() -> str:
    return datetime.now(UTC).isoformat()


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value, *, replace: bool = False) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    if replace:
        temporary = path.with_suffix(path.suffix + ".tmp")
        with temporary.open("x", encoding="utf-8") as stream:
            stream.write(content)
        temporary.replace(path)
    else:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(content)


def inside(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative).parts
    if (
        not parts
        or relative.startswith("/")
        or "\\" in relative
        or ":" in relative
        or any(part in {".", ".."} for part in relative.split("/"))
        or any(ord(char) < 32 for char in relative)
    ):
        raise ValueError(f"Unsafe relative path: {relative!r}")
    root = root.resolve()
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Symlink is not permitted: {relative}")
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"Path leaves its root: {relative}")
    return path


def verify_files(root: Path, hashes: dict[str, str]) -> None:
    for relative, expected in hashes.items():
        path = inside(root, relative)
        if not path.is_file() or digest(path) != expected:
            raise ValueError(f"Missing or changed file: {relative}")


# Base record types

Text = Annotated[str, StringConstraints(strict=True, min_length=1, pattern=r"\S")]
Sha256 = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{64}$")]
PositiveIndex = Annotated[int, Field(strict=True, gt=0)]
NonNegativeInt = Annotated[int, Field(strict=True, ge=0)]
NonNegativeNumber = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
ArtifactRole = Literal[
    "documentation", "source_code", "metadata", "data", "environment", "reference", "other"
]


def unique(values: Iterable[str], label: str) -> set[str]:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"Duplicate {label}: {value}")
        seen.add(value)
    return seen


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True)


class Artifact(Record):
    artifact_id: Text
    path: Text = Field(description="POSIX path relative to the captured input directory.")
    role: ArtifactRole
    sha256: Sha256
    source_url: HttpUrl | None = None

    @field_validator("path")
    @classmethod
    def relative_path(cls, value: str) -> str:
        parts = value.split("/")
        if "\\" in value or ":" in parts[0] or any(part in {"", ".", ".."} for part in parts):
            raise ValueError("Artifact paths must be relative POSIX paths without dot segments")
        return value


class ReleaseSnapshot(Record):
    snapshot_id: Text
    release_url: HttpUrl
    release_version: Text
    captured_at: AwareDatetime
    archive_sha256: Sha256 | None = None
    artifacts: Annotated[tuple[Artifact, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def unique_artifacts(self) -> Self:
        unique((item.artifact_id for item in self.artifacts), "artifact ID")
        unique((item.path for item in self.artifacts), "artifact path")
        return self


# Loading the TOML files pi writes


class DraftError(ValueError):
    """Why a file cannot be read as its model: it is `missing`, `not_toml`, or breaks `rules`.

    `details` holds one (place, text) pair per broken rule, or the TOML error.
    """

    def __init__(self, name: str, kind: str, details: list[tuple[str, str]]) -> None:
        text = "; ".join(f"{place}: {rule}" for place, rule in details)
        super().__init__(f"{name} {kind.replace('_', ' ')}" + (f": {text}" if text else ""))
        self.kind = kind
        self.details = details


def table_model(model: type[Record], name: str) -> type[Record] | None:
    field = model.model_fields.get(name)
    if field is None or typing.get_origin(field.annotation) is not tuple:
        return None
    element = typing.get_args(field.annotation)[0]
    return element if isinstance(element, type) and issubclass(element, Record) else None


def settle(
    data: dict, model: type[Record], repairs: list[str], where: str = ""
) -> dict[str, tuple[object, str]]:
    """Move keys written after a table header back up to the table they belong to.

    In TOML a plain key after `[[claims.citations]]` lands in the last citation; that slip has
    one fix. Returns the keys that belong to no field here, each with the table it was found in.
    """
    strays: dict[str, tuple[object, str]] = {}
    for name, value in list(data.items()):
        element = table_model(model, name)
        if element is None or not isinstance(value, list) or not value:
            continue
        last = value[-1]
        if not isinstance(last, dict):
            continue
        here = f"{where}{name}[{len(value) - 1}]"
        for key, (item, origin) in settle(last, element, repairs, here + ".").items():
            if key in data:
                last[key] = item
            elif key in model.model_fields:
                data[key] = item
                repairs.append(f"moved {key} out of {origin}")
            else:
                strays[key] = (item, origin)
    for key in [key for key in data if key not in model.model_fields]:
        strays[key] = (data.pop(key), where.removesuffix(".") or "the file")
    return strays


def place(location: tuple) -> str:
    """A pydantic error location as a path, such as `claims[2].citations[0].quote`."""
    text = ""
    for part in location:
        text += f"[{part}]" if isinstance(part, int) else f".{part}" if text else str(part)
    return text or "file"


def load[M: Record](path: Path, model: type[M]) -> tuple[M, list[str]]:
    """The file as its model, and the slips repaired on the way."""
    if not path.is_file():
        raise DraftError(path.name, "missing", [])
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise DraftError(path.name, "not_toml", [("file", str(error))]) from error
    repairs: list[str] = []
    data.update({key: item for key, (item, _) in settle(data, model, repairs).items()})
    try:
        return model.model_validate(data), repairs
    except ValidationError as error:
        details = [
            (place(item["loc"]), item["msg"].removeprefix("Value error, "))
            for item in error.errors(include_url=False, include_input=False)
        ]
        raise DraftError(path.name, "rules", details) from error


# The prompts: a message is one Jinja template, one-line texts are the sections of sentences.md

PROMPTS = Path(__file__).resolve().parent / "prompts"
TEMPLATES = Environment(
    loader=FileSystemLoader(PROMPTS),
    undefined=StrictUndefined,
    autoescape=False,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=False,
)


def render(name: str, **data) -> str:
    """One whole message, laid out by its template; a missing value is an error."""
    return TEMPLATES.get_template(f"{name}.md.j2").render(**data)


@cache
def sentences() -> dict[str, str]:
    """The text under each `## key` of sentences.md; lines of one paragraph are joined.

    `# titles` and the text under them are for human readers only.
    """
    found: dict[str, str] = {}
    key, lines = None, []
    for line in [*(PROMPTS / "sentences.md").read_text(encoding="utf-8").splitlines(), "# end"]:
        if not line.startswith("#"):
            lines.append(line)
            continue
        if key is not None:
            blocks = re.split(r"\n\s*\n", "\n".join(lines).strip())
            found[key] = "\n".join(" ".join(block.split()) for block in blocks if block.strip())
        key = line[3:].strip() if line.startswith("## ") else None
        lines = []
    return found


def whole(name: str) -> str:
    """One prompt file, sent exactly as written."""
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def say(key: str, **values) -> str:
    """One sentence of sentences.md with its blanks filled in."""
    return sentences()[key].format(**values)


# The run folder

CONFIG_FILE = "llm_config.toml"
RELEASES_FOLDER = "releases"
PID_FILE = "audit.pid"  # in the run folder while the audit runs
AGENT_FOLDER = "agent"
FIND_CLAIMS_FOLDER = "find-claims"
CLAIMS_FOLDER = "claims"
BUNDLE_FOLDER = "bundle"
RELEASE_FOLDER = "release"  # the release's own records, as they were when the audit began
POINTS_FOLDER = "points"


def sessions(run: Path) -> list[Path]:
    """The folders of a run's agent sessions: finding the claims, then each claim."""
    return [run / FIND_CLAIMS_FOLDER, *sorted((run / CLAIMS_FOLDER).glob("*"))]


def records(path: Path) -> list[dict]:
    """The JSON objects of a JSON-lines file; lines that are not one are skipped."""
    if not path.is_file():
        return []
    found = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            found.append(item)
    return found


def manifest(folder: Path) -> dict[str, str]:
    return {
        file.relative_to(folder).as_posix(): digest(file)
        for file in sorted(folder.rglob("*"))
        if file.is_file()
    }


def peak_memory(container_id: str) -> int | None:
    path = Path(f"/sys/fs/cgroup/system.slice/docker-{container_id}.scope/memory.peak")
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return None


def totals(calls: Path) -> dict:
    lines = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
    usage = [line["usage"] for line in lines if line.get("usage")]
    return {
        "calls": len(lines),
        "calls_with_usage": len(usage),
        "input_tokens": sum(item.get("prompt_tokens", 0) for item in usage),
        "output_tokens": sum(item.get("completion_tokens", 0) for item in usage),
        "seconds_in_calls": round(sum(line.get("seconds") or 0 for line in lines), 3),
    }
