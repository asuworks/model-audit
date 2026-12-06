"""The system, not pi, supplies the cited text: each quoted passage is found in the raw file."""

import pytest

from model_audit.quotes import Files, locate, passages

RECORDS = ",".join(
    f'{{"ratio":{r / 100:.2f},"issued":{70000 + r},"timely":0.{r:04d}}}' for r in range(70, 183, 4)
)
MODEL = "\n".join(
    [
        "REQUESTS = 162_702",
        "NET_GATE1, GATE2 = 0.266, 0.060",
        "",
        "def run():",
        "    for s in SEEDS:",
        "        total = step(s)",
        "    return total",
        "",
        "def other():",
        "    for s in SEEDS:",
        "        pass",
    ]
)
PAGE = (
    "<html>\n<p>Shown to the reader.</p>\n<script>\n" + f"const SWEEP = [{RECORDS}];\n</script>\n"
)


@pytest.fixture
def files(tmp_path):
    (tmp_path / "model.py").write_text(MODEL + "\n")
    (tmp_path / "index.html").write_text(PAGE)
    (tmp_path / "long.py").write_text("\n".join(f"x{n} = {n}" for n in range(1, 41)) + "\n")
    (tmp_path / "README.md").write_text("# Model\n")
    roles = {
        "model.py": "source_code",
        "index.html": "source_code",
        "long.py": "source_code",
        "README.md": "documentation",
    }
    return Files(tmp_path, roles)


def only(files: Files, path: str, quote: str, line: int | None = None) -> dict:
    [found] = files.find(path, quote, line)
    assert found.place is not None, found
    return found.place


def test_a_quote_finds_its_line_whatever_the_hint_says(files):
    place = only(files, "model.py", "NET_GATE1, GATE2 = 0.266, 0.060", 40)
    assert (place["match"], place["start_line"], place["end_line"]) == ("exact", 2, 2)
    assert place["cited_text"] == "NET_GATE1, GATE2 = 0.266, 0.060"
    assert place["hint_agrees"] is False


def test_a_multi_line_quote_cites_whole_lines(files):
    place = only(files, "model.py", "def run():\n    for s in SEEDS:\n        total = step(s)")
    assert (place["start_line"], place["end_line"]) == (4, 6)


def test_a_quote_with_changed_spacing_is_found(files):
    place = only(files, "model.py", "NET_GATE1,  GATE2 =\n0.266, 0.060")
    assert place["match"] == "spacing"
    assert place["cited_text"] == "NET_GATE1, GATE2 = 0.266, 0.060"


def test_a_repeated_passage_is_placed_by_the_hint_or_marked_ambiguous(files):
    placed = only(files, "model.py", "for s in SEEDS:", 11)
    assert (placed["status"], placed["start_line"]) == ("placed_by_hint", 10)
    unplaced = only(files, "model.py", "for s in SEEDS:")
    assert (unplaced["status"], unplaced["ambiguous"], unplaced["start_line"]) == (
        "ambiguous",
        True,
        5,
    )


def test_a_quote_that_is_not_in_the_file_is_rejected(files):
    [found] = files.find("model.py", "NET_GATE1 = 0.3")
    assert (found.place, found.why) == (None, "not_found")


def test_a_quote_of_a_file_pi_never_saw_is_rejected(files):
    [found] = files.find("../secret.py", "anything")
    assert found.why == "no_file"


def test_paths_as_pi_writes_them_name_release_files(files):
    assert files.role("/bundle/model.py") == "source_code"
    assert files.role("./README.md") == "documentation"
    assert only(files, "/bundle/model.py", "REQUESTS = 162_702")["start_line"] == 1


def test_a_fragment_of_a_long_line_cites_only_that_span(files):
    quote = (
        '...{"ratio":0.94,"issued":70094,"timely":0.0094}... '
        '{"ratio":1.82,"issued":70182,"timely":0.0182}]'
    )
    first, last = files.find("index.html", quote, 4)
    assert first.place and last.place
    assert first.place["span_only"] and first.place["hint_agrees"] is True
    assert first.place["cited_text"] == '{"ratio":0.94,"issued":70094,"timely":0.0094}'
    line = PAGE.split("\n")[3]
    start, end = first.place["columns"]
    assert line[start - 1 : end - 1] == first.place["cited_text"]
    assert last.place["cited_text"] == '{"ratio":1.82,"issued":70182,"timely":0.0182}]'


def test_quotes_given_as_code_spans_are_read(files):
    found = files.find("model.py", "`REQUESTS = 162_702` … `NET_GATE1, GATE2 = 0.266, 0.060`")
    assert [item.place["start_line"] for item in found if item.place] == [1, 2]


def test_a_citation_over_30_lines_is_marked_long(files):
    place = only(files, "long.py", "\n".join(f"x{n} = {n}" for n in range(1, 33)))
    assert (place["start_line"], place["end_line"], place["long"]) == (1, 32, True)


def test_documentation_and_what_a_page_shows_are_context_only(files):
    assert files.context_only("README.md", 1, 1)
    assert files.context_only("index.html", 2, 2)
    assert not files.context_only("index.html", 4, 4)
    assert not files.context_only("model.py", 1, 2)


def test_ellipses_separate_passages():
    assert passages("a = 1 ... b = 2\n…\nc = 3") == ["a = 1", "b = 2", "c = 3"]


def test_locate_reports_a_missing_passage():
    assert locate("x = 1\n", "y = 2", [])["status"] == "not_found"


def test_lines_are_counted_a_piece_at_a_time_as_a_whole_read_would(tmp_path):
    long_line = "x" * 1500
    text = "\n".join(
        ["short", long_line, *(["y" * 99] * 12_000), long_line, "last line no newline"]
    )
    (tmp_path / "big.txt").write_text(text)
    lines = text.split("\n")
    expected = [(n, len(line)) for n, line in enumerate(lines, 1) if len(line) > 1000]
    assert Files(tmp_path, {"big.txt": "data"}).shape("big.txt") == (len(lines), expected)
    (tmp_path / "ended.txt").write_text("a\nb\n")
    assert Files(tmp_path, {"ended.txt": "data"}).shape("ended.txt") == (2, [])
