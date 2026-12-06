"""Quotes as pointers: pi quotes a file, code finds the passage and copies the exact text.

Also the copy of the release pi sees, without the files written for coding agents, and the
checks every quote gets.
"""

import re
import shutil
import typing
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pydantic import Field

from model_audit.capture.documents import script_lines
from model_audit.capture.prepare import verify_bundle
from model_audit.common import (
    BUNDLE_FOLDER,
    RELEASE_FOLDER,
    PositiveIndex,
    Record,
    Text,
    say,
)

SHOWN = 80


LONG_LINE = 1000  # characters
ADVISED_LINES = 30
ELLIPSIS = re.compile(r"\.\.\.|…")


def passages(quote: str) -> list[str]:
    spans = re.findall(r"`([^`]+)`", quote)
    rest = ELLIPSIS.sub("", re.sub(r"`[^`]+`", "", quote))
    pieces = spans if spans and not rest.strip(" \n,;:") else [quote]
    return [
        part.strip()
        for piece in pieces
        for part in ELLIPSIS.split(piece)
        if part.strip() and part.strip(" ,;:")
    ]


def normalized(text: str) -> tuple[str, list[int]]:
    out, where, gap = [], [], False
    for index, char in enumerate(text):
        if char.isspace():
            gap = bool(out)
            continue
        if gap:
            out.append(" ")
            where.append(index)
            gap = False
        out.append(char)
        where.append(index)
    return "".join(out), where


def occurrences(text: str, passage: str) -> tuple[str, list[tuple[int, int]]]:
    found = [(m.start(), m.start() + len(passage)) for m in re.finditer(re.escape(passage), text)]
    if found:
        return "exact", found
    flat, where = normalized(text)
    target = normalized(passage)[0]
    spans = [
        (where[m.start()], where[m.start() + len(target) - 1] + 1)
        for m in re.finditer(re.escape(target), flat)
    ]
    return ("spacing" if spans else "not_found"), spans


def locate(text: str, passage: str, hints: list[int]) -> dict:
    how, spans = occurrences(text, passage)
    starts = [0, *[i + 1 for i, c in enumerate(text) if c == "\n"]]

    def line_of(offset: int) -> int:
        low, high = 0, len(starts) - 1
        while low < high:
            mid = (low + high + 1) // 2
            low, high = (mid, high) if starts[mid] <= offset else (low, mid - 1)
        return low + 1

    record: dict = {"passage": passage, "match": how, "occurrences": len(spans)}
    if not spans:
        record["status"] = "not_found"
        return record
    # A repeated passage is placed at the occurrence nearest the hint, else the first.
    distance = [min((abs(line_of(s) - h) for h in hints), default=0) for s, _ in spans]
    best = min(distance)
    start, end = spans[distance.index(best)]
    ambiguous = distance.count(best) > 1
    record["status"] = (
        "ambiguous" if ambiguous else "placed_by_hint" if len(spans) > 1 else "resolved"
    )
    first, last = line_of(start), line_of(max(start, end - 1))
    lines = text.split("\n")
    long_line = any(len(lines[n - 1]) > LONG_LINE for n in range(first, last + 1))
    span_only = long_line and first == last
    record.update(
        start_line=first,
        end_line=last,
        start_char=start,
        end_char=end,
        columns=[start - starts[first - 1] + 1, end - starts[first - 1] + 1] if span_only else None,
        cited_text=text[start:end] if span_only else "\n".join(lines[first - 1 : last]),
        ambiguous=ambiguous,
        span_only=span_only,
        long=last - first + 1 > ADVISED_LINES,
        hint_agrees=(first in hints) if hints else None,
    )
    return record


@dataclass(frozen=True)
class Found:
    """One quoted passage: where it is in the file, or why it is not there."""

    path: str
    passage: str
    place: dict | None = None
    why: str | None = None  # "no_file" or "not_found"


class Files:
    """The release's inputs as pi saw them at /bundle, with the role of each file."""

    def __init__(self, inputs: Path, roles: dict[str, str]) -> None:
        self.inputs = inputs
        self.roles = roles
        self._texts: dict[str, str] = {}
        self._scripts: dict[str, set[int]] = {}

    @classmethod
    def of_release(cls, release: Path) -> "Files":
        _, snapshot = verify_bundle(release)
        roles = {artifact.path: artifact.role for artifact in snapshot.artifacts}
        return cls(release / "inputs", roles)

    @staticmethod
    def name(path: str) -> str:
        """A path as pi may write it, such as `/bundle/README.md`, relative to the release."""
        return path.removeprefix("/bundle/").removeprefix("./")

    def role(self, path: str) -> str | None:
        return self.roles.get(self.name(path))

    def text(self, path: str) -> str:
        name = self.name(path)
        if name not in self._texts:
            self._texts[name] = (self.inputs / name).read_text(encoding="utf-8", errors="replace")
        return self._texts[name]

    def shape(self, path: str) -> tuple[int, list[tuple[int, int]]]:
        """The file's number of lines, and each line longer than LONG_LINE with its length;
        read a piece at a time and not kept, since most files are never quoted."""
        count, long, length = 0, [], 0
        with (self.inputs / self.name(path)).open(encoding="utf-8", errors="replace") as stream:
            while piece := stream.read(1 << 20):
                *ended, length_after = piece.split("\n")
                for line in ended:
                    count, length = count + 1, length + len(line)
                    if length > LONG_LINE:
                        long.append((count, length))
                    length = 0
                length += len(length_after)
        if length:
            count += 1
            if length > LONG_LINE:
                long.append((count, length))
        return count, long

    def find(self, path: str, quote: str, line: int | None = None) -> list[Found]:
        name = self.name(path)
        if self.role(name) is None:
            return [Found(name, quote, why="no_file")]
        text = self.text(name)
        found = []
        for passage in passages(quote) or [quote]:
            place = locate(text, passage, [line] if line else [])
            if place["status"] == "not_found":
                found.append(Found(name, passage, why="not_found"))
            else:
                found.append(Found(name, passage, place=place))
        return found

    def context_only(self, path: str, first: int, last: int) -> bool:
        """Documentation, or what a web page shows its reader, can only be context."""
        name = self.name(path)
        if self.role(name) == "documentation":
            return True
        if Path(name).suffix.lower() not in {".html", ".htm"}:
            return False
        if name not in self._scripts:
            self._scripts[name] = script_lines(self.text(name))
        return any(line not in self._scripts[name] for line in range(first, last + 1))


class Quote(Record):
    path: Text
    line: PositiveIndex | None = None
    quote: Text
    shows: Text | None = None


Quotes = typing.Annotated[tuple[Quote, ...], Field(min_length=1)]


AGENT_FILES = frozenset(
    name.lower()
    for name in (
        "AGENTS.md",
        "AGENT.md",
        "CLAUDE.md",
        "GEMINI.md",
        ".cursorrules",
        ".windsurfrules",
        ".clinerules",
        "copilot-instructions.md",
    )
)
AGENT_FOLDERS = (
    (".github", "prompts"),
    (".github", "instructions"),
    (".github", "chatmodes"),
    (".cursor",),
    (".claude",),
    (".gemini",),
    (".codex",),
    (".windsurf",),
)


def for_agents(path: str) -> bool:
    parts = tuple(part.lower() for part in PurePosixPath(path).parts)
    if parts and parts[-1] in AGENT_FILES:
        return True
    folders = parts[:-1]
    return any(
        folders[start : start + len(folder)] == folder
        for folder in AGENT_FOLDERS
        for start in range(len(folders) - len(folder) + 1)
    )


RELEASE_RECORDS = ("bundle.json", "snapshot.json", "metadata.json")


def shown(release: Path, run: Path) -> tuple[Files, list[str]]:
    """Copy the files pi may see into `<run>/bundle` and the release's own records into
    `<run>/release`; return the files pi sees and the paths withheld from it."""
    files = Files.of_release(release)
    withheld = sorted(path for path in files.roles if for_agents(path))
    folder = run / BUNDLE_FOLDER
    folder.mkdir(parents=False, exist_ok=False)
    (run / RELEASE_FOLDER).mkdir()
    for name in RELEASE_RECORDS:
        if (release / name).is_file():
            shutil.copyfile(release / name, run / RELEASE_FOLDER / name)
    for path in sorted(files.roles):
        if path in withheld:
            continue
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(files.inputs / path, target)
    roles = {path: role for path, role in files.roles.items() if path not in withheld}
    return Files(folder, roles), withheld


# The checks every quote gets


def as_written(passage: str) -> str:
    """A passage as pi wrote it, on one line and cut short, with nothing escaped."""
    text = " ".join(passage.split())
    return f'"{text if len(text) <= SHOWN else text[: SHOWN - 1] + "…"}"'


def doubled(files: Files, found: Found) -> bool:
    """True when the passage is in the file once each doubled backslash is written once."""
    halved = found.passage.replace("\\\\", "\\")
    return halved != found.passage and any(
        item.place is not None for item in files.find(found.path, halved)
    )


def quoted(
    files: Files, where: str, quotes: Sequence[Quote], *, documentation: bool = False
) -> tuple[list[str], list[str]]:
    """Problems with each quote, and the cited text of those found."""
    problems, texts = [], []
    for number, quote in enumerate(quotes):
        here = f"{where}[{number}]"
        role = files.role(quote.path)
        if role is None:
            problems.append(say("no_such_file", where=here, path=quote.path))
            continue
        if documentation and role != "documentation":
            problems.append(say("quote_not_documentation", where=here, path=quote.path))
        for found in files.find(quote.path, quote.quote, quote.line):
            if found.place is None:
                key = "quote_backslashes_doubled" if doubled(files, found) else "quote_not_found"
                problems.append(
                    say(key, where=here, passage=as_written(found.passage), path=found.path)
                )
            else:
                texts.append(found.place["cited_text"])
    return problems, texts
