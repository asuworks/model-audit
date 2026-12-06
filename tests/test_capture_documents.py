import json
import shutil
import subprocess
from pathlib import Path

import pytest

from model_audit.capture import documents, prepare
from model_audit.capture.prepare import prepare_local, verify_bundle
from model_audit.common import digest, read_json, write_json

URL = "https://www.comses.net/codebases/fixture/releases/1.0.0/"


def captured(tmp_path, files):
    source = tmp_path / "original"
    for name, body in files.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body if isinstance(body, bytes) else body.encode())
    before = {
        p.relative_to(source).as_posix(): p.read_bytes() for p in source.rglob("*") if p.is_file()
    }
    output = prepare_local(source, tmp_path / "bundle", URL, "1.0.0")
    for name, body in before.items():
        assert (source / name).read_bytes() == (output / "inputs" / name).read_bytes() == body
    manifest, snapshot = verify_bundle(output)
    outcomes = read_json(output / "preparation.json")
    assert outcomes["schema_version"] == 1
    assert outcomes["kind"] == "document_preparation"
    assert outcomes["prose_adapter_limits"]["derived_bytes"] > 0
    assert outcomes["eligible_document_ids"] == manifest["documents"]
    return output, manifest, snapshot, {item["artifact_id"]: item for item in outcomes["outcomes"]}


def test_notebook_markdown_and_html_prose_are_isolated_from_implementation(tmp_path):
    notebook = json.dumps(
        {
            "nbformat": 4,
            "cells": [
                {"cell_type": "markdown", "source": ["# Purpose\n", "Measure storage."]},
                {
                    "cell_type": "code",
                    "source": "CODE_SECRET",
                    "outputs": [{"text": "OUTPUT_SECRET"}],
                },
                {"cell_type": "raw", "source": "RAW_SECRET"},
                {"cell_type": "markdown", "source": "## Condition\nOnly dry years."},
            ],
        }
    )
    html = """<html><head><style>STYLE_SECRET</style><script>SCRIPT_SECRET</script></head>
<body><h1>Experiment</h1><p>Storage &amp; runoff.</p><div hidden>HIDDEN_SECRET</div>
<table><caption>Measured values</caption><tr><th>Year</th><th>Value</th></tr>
<tr><td>2020</td><td>12</td></tr></table><script>BODY_SECRET</script></body></html>"""
    output, manifest, snapshot, outcomes = captured(
        tmp_path,
        {"analysis.ipynb": notebook, "report.html": html, "data/values.txt": "DATA_SECRET"},
    )
    assert {a.path: a.role for a in snapshot.artifacts}["data/values.txt"] == "data"
    assert "analysis.ipynb" in manifest["implementation"]
    assert {"analysis.ipynb", "report.html", "data/values.txt"}.isdisjoint(manifest["documents"])
    for name in ("analysis.ipynb", "report.html"):
        outcome = outcomes[name]
        assert outcome["status"] == "available"
        assert outcome["source_sha256"] == digest(output / "inputs" / name)
        assert outcome["derived_artifact_id"] in manifest["documents"]
        assert outcome["mapping"]
        assert outcome["limitations"]
    assert [m["cell_index"] for m in outcomes["analysis.ipynb"]["mapping"]] == [0, 3]
    prose = "\n".join((output / "inputs" / name).read_text() for name in manifest["documents"])
    for expected in (
        "Purpose",
        "Measure storage.",
        "Only dry years.",
        "Experiment",
        "Storage & runoff.",
        "Measured values",
        "Year",
        "2020",
        "12",
    ):
        assert expected in prose
    assert "SECRET" not in prose


@pytest.mark.parametrize(
    "name,body,reason",
    [
        ("broken.ipynb", "{invalid", "invalid_notebook"),
        ("old.ipynb", '{"nbformat":3,"worksheets":[]}', "unsupported_notebook"),
        ("broken.html", b"\xff", "invalid_utf8"),
        ("notes.docx", b"unsupported document", "unsupported_format"),
        ("notes.txt", b"\xff", "invalid_utf8"),
    ],
)
def test_unavailable_prose_is_explicit_and_not_offered_as_parsed_document(
    tmp_path, name, body, reason
):
    output, manifest, _, outcomes = captured(tmp_path, {name: body, "README.md": "Readable guide."})
    assert name not in manifest["documents"]
    assert outcomes[name]["status"] == (
        "unsupported" if reason.startswith("unsupported") else "unavailable"
    )
    assert outcomes[name]["reason"] == reason
    assert outcomes[name]["derived_artifact_id"] is None
    assert any(name in limitation for limitation in manifest["limitations"])
    assert (output / "inputs" / name).is_file()


def test_notebook_without_markdown_records_empty_scope(tmp_path):
    _, manifest, _, outcomes = captured(
        tmp_path,
        {"code.ipynb": '{"nbformat":4,"cells":[{"cell_type":"code","source":"not prose"}]}'},
    )
    assert manifest["documents"] == []
    assert outcomes["code.ipynb"]["status"] == "no_prose"


@pytest.mark.parametrize("failure", ["missing_parser", "malformed_pdf"])
def test_pdf_parser_limitations_preserve_bundle_and_unavailable_scope(
    tmp_path, monkeypatch, failure
):
    if failure == "missing_parser":
        monkeypatch.setattr(documents.shutil, "which", lambda name: None)
    else:
        monkeypatch.setattr(documents.shutil, "which", lambda name: "/fixture/" + name)

        def invalid(command, **kwargs):
            raise subprocess.CalledProcessError(1, command, stderr=b"Syntax Error: invalid PDF")

        monkeypatch.setattr(documents.subprocess, "run", invalid)
    _, manifest, _, outcomes = captured(
        tmp_path, {"bad.pdf": b"%PDF-malformed", "README.md": "Readable guide."}
    )
    assert outcomes["bad.pdf"]["status"] == "unavailable"
    assert manifest["documents"] == ["README.md"]


@pytest.mark.parametrize("error", [OSError("disk failure"), PermissionError("capture unreadable")])
def test_pdf_io_failures_still_abort_preparation(tmp_path, monkeypatch, error):
    source = tmp_path / "original"
    source.mkdir()
    (source / "document.pdf").write_bytes(b"%PDF-fixture")

    def fail(*args):
        raise error

    monkeypatch.setattr(documents, "pdf_prose", fail)
    with pytest.raises(OSError):
        prepare_local(source, tmp_path / "bundle", URL, "1.0.0")
    assert not (tmp_path / "bundle").exists()


def test_derivative_source_mapping_is_verified_even_after_manifest_rehash(tmp_path):
    output, manifest, _, _ = captured(tmp_path, {"guide.html": "<h1>Purpose</h1><p>Storage.</p>"})
    preparation = read_json(output / "preparation.json")
    preparation["outcomes"][0]["source_sha256"] = "a" * 64
    write_json(output / "preparation.json", preparation, replace=True)
    manifest["files"]["preparation.json"] = digest(output / "preparation.json")
    write_json(output / "bundle.json", manifest, replace=True)
    with pytest.raises(ValueError, match="preparation|Preparation"):
        verify_bundle(output)


def test_a_pdf_becomes_a_page_by_page_text_pi_can_read(tmp_path, monkeypatch):
    monkeypatch.setattr(documents.shutil, "which", lambda name: "/fixture/" + name)

    def extract(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=b"First page\fSecond page\f")

    monkeypatch.setattr(documents.subprocess, "run", extract)
    output, manifest, _, outcomes = captured(tmp_path, {"document.pdf": b"%PDF-fixture"})
    derived = "_audit/document.pdf.prose.md"
    assert outcomes["document.pdf"]["status"] == "available"
    assert outcomes["document.pdf"]["derived_artifact_id"] == derived
    assert manifest["documents"] == [derived]
    text = (output / "inputs" / derived).read_text()
    assert text == "## Page 1\n\nFirst page\n\n## Page 2\n\nSecond page\n"
    assert [item["page"] for item in outcomes["document.pdf"]["mapping"]] == [1, 2]


def tiny_pdf(text: str) -> bytes:
    """A one-page PDF showing `text`, written by hand."""
    stream = f"BT /F1 18 Tf 20 100 Td ({text}) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 144] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body, offsets = b"%PDF-1.4\n", []
    for number, item in enumerate(objects, 1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{item}\nendobj\n".encode()
    xref = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    body += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    body += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return body


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="needs Poppler")
def test_real_poppler_reads_a_pdf_and_rejects_a_broken_one(tmp_path):
    output, manifest, _, outcomes = captured(
        tmp_path, {"odd.pdf": tiny_pdf("Policy A lowers prevalence"), "bad.pdf": b"%PDF-malformed"}
    )
    assert outcomes["bad.pdf"]["reason"] == "invalid_pdf"
    assert manifest["documents"] == ["_audit/odd.pdf.prose.md"]
    assert "Policy A lowers prevalence" in (output / "inputs/_audit/odd.pdf.prose.md").read_text()


def test_pdf_output_failure_is_not_relabelled_as_parser_unavailability(tmp_path, monkeypatch):
    monkeypatch.setattr(documents.shutil, "which", lambda name: "/fixture/" + name)

    def fail(command, **kwargs):
        raise subprocess.CalledProcessError(2, command, stderr=b"Output I/O error")

    monkeypatch.setattr(documents.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        captured(tmp_path, {"document.pdf": b"%PDF-fixture"})
    assert not (tmp_path / "bundle").exists()


def test_source_change_is_not_hidden_by_parser_failure(tmp_path, monkeypatch):
    from model_audit.capture.documents import DocumentUnavailable

    def changed(path):
        path.write_text("changed capture")
        raise DocumentUnavailable("invalid_notebook")

    monkeypatch.setattr(prepare, "adapted_prose", changed)
    with pytest.raises(ValueError, match="changed file"):
        captured(tmp_path, {"notebook.ipynb": '{"nbformat":4,"cells":[]}'})
    assert not (tmp_path / "bundle").exists()


def test_derivative_write_failure_aborts_preparation(tmp_path, monkeypatch):
    original = Path.open

    def fail(path, mode="r", *args, **kwargs):
        if path.name.endswith(".prose.md") and mode == "x":
            raise OSError("output unavailable")
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail)
    with pytest.raises(OSError, match="output unavailable"):
        captured(tmp_path, {"page.html": "<p>Visible text</p>"})
    assert not (tmp_path / "bundle").exists()


def test_outcomes_distinguish_omitted_prose_from_data_and_code(tmp_path):
    _, manifest, _, outcomes = captured(
        tmp_path,
        {
            "README.md": "",
            "data/values.txt": "1 2 3",
            "model.py": "raise RuntimeError()",
            "old.docx": b"unsupported",
        },
    )
    assert outcomes["README.md"]["status"] == "no_prose"
    assert outcomes["old.docx"]["status"] == "unsupported"
    for name in ("README.md", "old.docx"):
        assert outcomes[name]["prose_candidate"]
    for name in ("data/values.txt", "model.py"):
        assert not outcomes[name]["prose_candidate"]
        assert outcomes[name]["status"] == "not_eligible"
    assert not manifest["documents"]


def test_inline_hidden_and_unclosed_script_text_never_enter_html_derivative(tmp_path):
    output, _, _, outcomes = captured(
        tmp_path,
        {
            "README.html": '<h2>Title</h2><p>Visible</p><div style="display: none">SECRET1</div>'
            '<p aria-hidden="true">SECRET2</p><script>SECRET3'
        },
    )
    derivative = output / "inputs" / outcomes["README.html"]["derived_artifact_id"]
    assert "Title" in derivative.read_text() and "Visible" in derivative.read_text()
    assert "SECRET" not in derivative.read_text()


def test_self_closing_script_and_style_are_unavailable_in_extraction_scope(tmp_path):
    html = (
        "<h1>Claim</h1><script/>SCRIPT_SECRET()</script>"
        "<style/>CSS_SECRET</style><p>Visible text.</p>"
    )
    output, manifest, _, outcomes = captured(
        tmp_path, {"guide.html": html, "README.md": "Safe prose remains available."}
    )
    outcome = outcomes["guide.html"]
    assert outcome["status"] == "unavailable"
    assert outcome["reason"] == "self_closing_excluded_element"
    assert outcome["derived_artifact_id"] is None and outcome["mapping"] == []
    assert manifest["documents"] == ["README.md"]
    assert (output / "inputs/README.md").read_text() == "Safe prose remains available."


@pytest.mark.parametrize(
    "tag", ["script", "style", "template", "iframe", "object", "noscript", "head", "div hidden"]
)
@pytest.mark.parametrize("closed", [False, True])
def test_self_closing_excluded_elements_are_unavailable_with_or_without_end_tags(
    tmp_path, tag, closed
):
    ending = f"</{tag.split()[0]}><p>After.</p>" if closed else ""
    output, manifest, _, outcomes = captured(
        tmp_path, {"guide.html": f"<p>Before.</p><{tag}/>SECRET{ending}"}
    )
    assert outcomes["guide.html"]["status"] == "unavailable"
    assert outcomes["guide.html"]["reason"] == "self_closing_excluded_element"
    assert not manifest["documents"]
    assert not list((output / "inputs/_audit").rglob("*.md"))


def test_self_closed_drawing_inside_a_hidden_image_keeps_the_page_available(tmp_path):
    html = (
        '<p>Before.</p><svg aria-hidden="true"><defs><g>'
        '<circle r="2"/><path d="M0 0"/></g></defs></svg><p>After.</p>'
    )
    output, manifest, _, outcomes = captured(tmp_path, {"guide.html": html})
    assert outcomes["guide.html"]["status"] == "available"
    assert manifest["documents"] == ["_audit/guide.html.prose.md"]
    prose = (output / "inputs/_audit/guide.html.prose.md").read_text()
    assert "Before." in prose and "After." in prose


def test_safe_visible_html_and_its_source_mappings_remain_available(tmp_path):
    html = "<h1>Claim</h1><br/><script>SECRET</script><p>Visible text.</p><img/>"
    output, _, _, outcomes = captured(tmp_path, {"guide.html": html})
    outcome = outcomes["guide.html"]
    prose = (output / "inputs" / outcome["derived_artifact_id"]).read_text()
    assert prose == "# Claim\n\nVisible text.\n"
    assert [item["source_column"] for item in outcome["mapping"]] == [
        html.index("Claim"),
        html.index("Visible text."),
    ]
    assert [item["source_line"] for item in outcome["mapping"]] == [1, 1]


def test_invalid_markdown_cell_is_unavailable_without_partial_derivative(tmp_path):
    _, manifest, _, outcomes = captured(
        tmp_path,
        {
            "bad.ipynb": json.dumps(
                {
                    "nbformat": 4,
                    "cells": [
                        {"cell_type": "markdown", "source": "Good prose"},
                        {"cell_type": "markdown", "source": [1]},
                    ],
                }
            )
        },
    )
    assert outcomes["bad.ipynb"]["status"] == "unavailable"
    assert not manifest["documents"]


@pytest.mark.parametrize("name", ["page.html", "notebook.ipynb"])
def test_oversized_source_is_captured_without_entering_parser(tmp_path, monkeypatch, name):

    monkeypatch.setattr(documents, "MAX_PROSE_BYTES", 8)

    def forbidden(*args):
        raise AssertionError("Oversized input reached the parser")

    monkeypatch.setattr(documents.ProseHTML, "feed", forbidden)
    monkeypatch.setattr(documents, "notebook_prose", forbidden)
    _, manifest, _, outcomes = captured(tmp_path, {name: "a" * 9})
    assert outcomes[name]["reason"] == "prose_byte_limit"
    assert outcomes[name]["status"] == "unavailable"
    assert not manifest["documents"]


@pytest.mark.parametrize(
    "limit,value,name,body,reason",
    [
        (
            "MAX_NOTEBOOK_CELLS",
            1,
            "test.ipynb",
            '{"nbformat":4,"cells":[{},{}]}',
            "notebook_cell_limit",
        ),
        ("MAX_HTML_DEPTH", 1, "test.html", "<div><p>Nested</p></div>", "html_depth_limit"),
        ("MAX_HTML_UNITS", 1, "test.html", "<p>One</p><p>Two</p>", "html_text_unit_limit"),
        ("MAX_DERIVED_BYTES", 4, "test.html", "<p>ééé</p>", "derived_prose_byte_limit"),
    ],
)
def test_adapter_limits_preserve_unavailable_scope(
    tmp_path, monkeypatch, limit, value, name, body, reason
):

    monkeypatch.setattr(documents, limit, value)
    output, manifest, _, outcomes = captured(tmp_path, {name: body})
    assert outcomes[name]["reason"] == reason
    assert outcomes[name]["status"] == "unavailable"
    assert not manifest["documents"]
    assert not list((output / "inputs/_audit").rglob("*.md"))


def test_changed_source_copy_is_rejected_before_adaptation(tmp_path, monkeypatch):
    copy = prepare.shutil.copytree

    def changed(source, target):
        result = copy(source, target)
        (target / "README.md").write_text("changed during copy")
        return result

    monkeypatch.setattr(prepare.shutil, "copytree", changed)
    with pytest.raises(ValueError, match="changed file"):
        captured(tmp_path, {"README.md": "Original prose"})
    assert not (tmp_path / "bundle").exists()


def test_script_lines_are_the_lines_inside_a_page_scripts():
    from model_audit.capture.documents import script_lines

    page = "<p>shown</p>\n<script>\nconst DATA = 1;\n</script>\n<p>shown</p>\n<script>x()\n"
    assert script_lines(page) == {2, 3, 4, 6, 7}
