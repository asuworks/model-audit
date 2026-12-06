"""Inert document prose conversions with explicit source locations."""

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

MAX_PROSE_BYTES = 2 * 1024 * 1024
MAX_DERIVED_BYTES = 2 * 1024 * 1024
MAX_NOTEBOOK_CELLS = 10_000
MAX_HTML_UNITS = 10_000
MAX_HTML_DEPTH = 256
MAX_PDF_PAGES = 250
PDF_SECONDS = 90
ADAPTERS = {
    ".ipynb": "notebook_markdown_v1",
    ".html": "html_visible_text_v1",
    ".htm": "html_visible_text_v1",
    ".nlogo": "netlogo_info_v1",
    ".pdf": "pdf_text_v1",
}
ADAPTER_SUFFIXES = set(ADAPTERS)


def adapter_limits() -> dict[str, int]:
    return {
        "source_bytes": MAX_PROSE_BYTES,
        "derived_bytes": MAX_DERIVED_BYTES,
        "notebook_cells": MAX_NOTEBOOK_CELLS,
        "html_text_units": MAX_HTML_UNITS,
        "html_depth": MAX_HTML_DEPTH,
        "pdf_pages": MAX_PDF_PAGES,
    }


class DocumentUnavailable(ValueError):
    def __init__(self, reason: str, *, unsupported: bool = False):
        super().__init__(reason)
        self.reason = reason
        self.status = "unsupported" if unsupported else "unavailable"


def read_text(source: Path) -> str:
    with source.open("rb") as stream:
        raw = stream.read(MAX_PROSE_BYTES + 1)
    if len(raw) > MAX_PROSE_BYTES:
        raise DocumentUnavailable("prose_byte_limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DocumentUnavailable("invalid_utf8") from error
    if "\x00" in text:
        raise DocumentUnavailable("binary_text")
    return text


def _compose(units: list[tuple[str, dict]]) -> tuple[str, list[dict]]:
    parts = []
    line = 1
    byte_count = 0
    mappings = []
    for prose, source in units:
        if not prose.strip():
            continue
        if parts:
            parts.append("\n")
            line += 1
            byte_count += 1
        rendered = prose + ("" if prose.endswith("\n") else "\n")
        byte_count += len(rendered.encode("utf-8"))
        if byte_count > MAX_DERIVED_BYTES:
            raise DocumentUnavailable("derived_prose_byte_limit")
        end = line + len(rendered.splitlines()) - 1
        parts.append(rendered)
        mappings.append({**source, "derived_lines": {"start": line, "end": end}})
        line = end + 1
    return "".join(parts), mappings


def pdf_prose(source: Path) -> tuple[str, list[dict]]:
    """The PDF's text page by page, each page under a `## Page n` heading."""
    if not shutil.which("pdftotext"):
        raise DocumentUnavailable("pdf_parser_unavailable")
    try:
        result = subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", str(source), "-"],
            check=True,
            capture_output=True,
            timeout=PDF_SECONDS,
        )
    except subprocess.CalledProcessError as error:
        if error.returncode == 3:
            raise DocumentUnavailable("pdf_permissions") from error
        if error.returncode == 1 and b"Syntax Error" in (error.stderr or b""):
            raise DocumentUnavailable("invalid_pdf") from error
        raise
    except subprocess.TimeoutExpired as error:
        raise DocumentUnavailable("pdf_parser_timeout") from error
    try:
        pages = result.stdout.decode("utf-8").split("\f")
    except UnicodeDecodeError as error:
        raise DocumentUnavailable("pdf_text_encoding") from error
    if pages and not pages[-1].strip():
        pages.pop()
    if len(pages) > MAX_PDF_PAGES:
        raise DocumentUnavailable("pdf_page_limit")
    return _compose(
        [
            (f"## Page {number}\n\n{page.rstrip()}", {"page": number})
            for number, page in enumerate(pages, 1)
            if page.strip()
        ]
    )


def notebook_prose(text: str) -> tuple[str, list[dict]]:
    try:
        notebook = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as error:
        raise DocumentUnavailable("invalid_notebook") from error
    if not isinstance(notebook, dict):
        raise DocumentUnavailable("invalid_notebook")
    if notebook.get("nbformat") != 4:
        raise DocumentUnavailable("unsupported_notebook", unsupported=True)
    cells = notebook.get("cells")
    if not isinstance(cells, list):
        raise DocumentUnavailable("invalid_notebook")
    if len(cells) > MAX_NOTEBOOK_CELLS:
        raise DocumentUnavailable("notebook_cell_limit")
    units = []
    for index, cell in enumerate(cells):
        if not isinstance(cell, dict) or cell.get("cell_type") not in {"markdown", "code", "raw"}:
            raise DocumentUnavailable("invalid_notebook")
        if cell["cell_type"] != "markdown":
            continue
        source = cell.get("source")
        if isinstance(source, list) and all(isinstance(part, str) for part in source):
            source = "".join(source)
        if not isinstance(source, str):
            raise DocumentUnavailable("invalid_notebook")
        try:
            source.encode("utf-8")
        except UnicodeEncodeError as error:
            raise DocumentUnavailable("invalid_notebook") from error
        if "\x00" in source:
            raise DocumentUnavailable("binary_text")
        units.append((source, {"cell_index": index, "json_pointer": f"/cells/{index}/source"}))
    return _compose(units)


class ProseHTML(HTMLParser):
    excluded = {"head", "script", "style", "template", "iframe", "object", "noscript"}
    void = {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []
        self.units: list[tuple[str, dict]] = []

    def hides(self, tag, attrs) -> bool:
        """Whether an element hides its content by itself, whatever its parents do."""
        attributes = dict(attrs)
        declarations = re.sub(r"\s+", "", attributes.get("style") or "").lower()
        style = {
            key: value.removesuffix("!important")
            for declaration in declarations.split(";")
            if ":" in declaration
            for key, value in [declaration.split(":", 1)]
        }
        return (
            tag in self.excluded
            or "hidden" in attributes
            or (attributes.get("aria-hidden") or "").lower() == "true"
            or style.get("display") == "none"
            or style.get("visibility") in {"hidden", "collapse"}
        )

    def handle_starttag(self, tag, attrs):
        hidden = self.hides(tag, attrs) or bool(self.stack and self.stack[-1][1])
        if tag not in self.void:
            if len(self.stack) >= MAX_HTML_DEPTH:
                raise DocumentUnavailable("html_depth_limit")
            self.stack.append((tag, hidden))

    def handle_startendtag(self, tag, attrs):
        # A browser keeps such a tag open, so the text after it would be hidden there but not here.
        if tag not in self.void and self.hides(tag, attrs):
            raise DocumentUnavailable("self_closing_excluded_element")
        self.handle_starttag(tag, attrs)
        if tag not in self.void:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][1]:
            return
        prose = " ".join(data.split())
        if not prose:
            return
        if len(self.units) >= MAX_HTML_UNITS:
            raise DocumentUnavailable("html_text_unit_limit")
        tags = [tag for tag, _ in self.stack]
        heading = next(
            (tag for tag in reversed(tags) if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}), None
        )
        if heading:
            prose = "#" * int(heading[1]) + " " + prose
        line, column = self.getpos()
        self.units.append((prose, {"source_line": line, "source_column": column, "elements": tags}))


def adapted_prose(source: Path) -> dict:
    suffix = source.suffix.lower()
    text = "" if suffix == ".pdf" else read_text(source)
    if suffix == ".pdf":
        prose, mapping = pdf_prose(source)
        adapter = ADAPTERS[".pdf"]
        limitations = (
            "Text extracted page by page with pdftotext; equations, tables and figures can be "
            "damaged or missing."
        )
    elif suffix == ".ipynb":
        prose, mapping = notebook_prose(text)
        adapter = "notebook_markdown_v1"
        limitations = "Markdown cells only; code, outputs, raw cells and attachments are excluded."
    elif suffix in {".html", ".htm"}:
        parser = ProseHTML()
        try:
            parser.feed(text)
            parser.close()
        except DocumentUnavailable:
            raise
        except (AssertionError, ValueError) as error:
            raise DocumentUnavailable("invalid_html") from error
        prose, mapping = _compose(parser.units)
        adapter = "html_visible_text_v1"
        limitations = (
            "Static text tokens only; entities and whitespace are normalized and tables are "
            "flattened in source order. Scripts, styles and explicitly hidden markup are excluded. "
            "CSS layout, dynamic visibility, images and embedded resources are not interpreted."
        )
    else:
        sections = text.split("@#$#@#$#@")
        prose = sections[2] if len(sections) > 2 else ""
        mapping = (
            [{"section_index": 2, "derived_lines": {"start": 1, "end": len(prose.splitlines())}}]
            if prose.strip()
            else []
        )
        adapter = "netlogo_info_v1"
        limitations = "Third delimited Info section only; model code and interface are excluded."
    if len(prose.encode("utf-8")) > MAX_DERIVED_BYTES:
        raise DocumentUnavailable("derived_prose_byte_limit")
    return {
        "adapter": adapter,
        "status": "available" if prose.strip() else "no_prose",
        "reason": None if prose.strip() else "no_prose_in_selected_scope",
        "text": prose,
        "mapping": mapping,
        "limitations": limitations,
    }


class ScriptLines(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: set[int] = set()
        self.opened: int | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "script" and self.opened is None:
            self.opened = self.getpos()[0]

    def handle_endtag(self, tag):
        if tag == "script" and self.opened is not None:
            self.lines.update(range(self.opened, self.getpos()[0] + 1))
            self.opened = None


def script_lines(html: str) -> set[int]:
    """Line numbers of a web page that lie inside its <script> elements, tags included.

    Embedded data such as a page's saved results lives there; every other line is what the
    page shows its reader.
    """
    parser = ScriptLines()
    parser.feed(html)
    parser.close()
    if parser.opened is not None:
        parser.lines.update(range(parser.opened, html.count("\n") + 2))
    return parser.lines
