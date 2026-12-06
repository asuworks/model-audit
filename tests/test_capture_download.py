import http.client
import io
import json
import urllib.error
import zipfile
from email.message import Message
from pathlib import Path

import pytest

from model_audit.capture import download as downloading
from model_audit.capture import prepare
from model_audit.capture.prepare import verify_bundle
from model_audit.common import digest, read_json, write_json

URL = "https://www.comses.net/codebases/test-model/releases/1.0.0/"
SHARE = "https://www.comses.net/codebase-release/05679496-403e-43a3-84d6-bd9a6e07a265/"


class Response(io.BytesIO):
    def __init__(self, body, url, content_type, *, status=200, length=None):
        super().__init__(body)
        self.url = url
        self.status = status
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.headers["Content-Length"] = str(len(body) if length is None else length)
        self.headers["Set-Cookie"] = "session=must-not-be-recorded"

    def geturl(self):
        return self.url


@pytest.fixture
def http_capture(monkeypatch):
    metadata = {
        "status": "published",
        "versionNumber": "1.0.0",
        "absoluteUrl": URL.removeprefix("https://www.comses.net"),
        "shareUrl": SHARE.removeprefix("https://www.comses.net"),
        "codebase": {"identifier": "test-model", "title": "Test", "description": "Model."},
    }
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("README.md", "A documented model.")
        package.writestr("code.py", "raise RuntimeError('must never execute')")
    state = {"metadata": metadata, "calls": [], "archive": archive.getvalue(), "overrides": {}}

    class Opener:
        def open(self, request, timeout):
            assert timeout == 45
            key = (request.full_url, request.get_header("Accept"))
            state["calls"].append(key)
            if key in state["overrides"]:
                response = state["overrides"][key]
                if isinstance(response, BaseException):
                    raise response
                return response
            if request.full_url.endswith("download/"):
                return Response(state["archive"], request.full_url, "application/zip")
            if key[1] == "application/json":
                return Response(json.dumps(metadata).encode(), request.full_url, "application/json")
            assert key[1] == "text/html"
            return Response(
                b"<html><script>throw 'never execute'</script></html>", key[0], "text/html"
            )

    monkeypatch.setattr(downloading.urllib.request, "build_opener", lambda *args: Opener())
    return state


@pytest.mark.parametrize("requested", [URL, SHARE])
def test_http_capture_binds_identity_html_archive_and_receipts(tmp_path, http_capture, requested):
    if requested == SHARE:
        http_capture["metadata"]["status"] = "under_review"
        http_capture["overrides"][(URL, "application/json")] = urllib.error.HTTPError(
            URL, 404, "Not Found", Message(), io.BytesIO(b"Not published")
        )
    events = []

    def observer(event):
        assert event["receipt"]
        assert Path(event["receipt"]).is_file()
        assert Path(event["capture_root"]) / event["receipt_relative"] == Path(event["receipt"])
        events.append(event)

    output = downloading.download(requested, tmp_path / "bundle", observer=observer)
    manifest, snapshot = verify_bundle(output)
    acquisition = read_json(output / "acquisition.json")
    assert acquisition["status"] == "captured"
    assert acquisition["identity"]["canonical_url"] == URL
    assert acquisition["identity"]["release_status"] == http_capture["metadata"]["status"]
    assert str(snapshot.release_url) == requested
    assert snapshot.archive_sha256 == digest(output / "archive.zip")
    assert snapshot.release_version == "1.0.0"
    assert (output / "release.html").read_bytes().startswith(b"<html>")
    assert "_audit/release-description.md" in manifest["documents"]
    assert manifest["acquisition"] == "acquisition.json"
    assert read_json(output / "metadata.json") == http_capture["metadata"]
    assert http_capture["calls"] == [
        (requested, "application/json"),
        (requested, "text/html"),
        (requested + "download/", "*/*"),
    ]
    for capture in acquisition["captures"].values():
        request = read_json(output / capture["request"])
        response = read_json(output / capture["response"])
        assert request["requested_url"] == response["requested_url"]
        assert response["resolved_url"] == request["requested_url"]
        assert response["http_status"] == 200
        assert response["body_complete"]
        assert response["sha256"] == digest(output / capture["path"])
        assert response["bytes_captured"] == (output / capture["path"]).stat().st_size
        assert capture["request"] in manifest["files"]
        assert capture["response"] in manifest["files"]
        assert "must-not-be-recorded" not in json.dumps(response)
    assert [event["event"] for event in events].count("http_request") == 3
    assert [event["event"] for event in events].count("http_response") == 3
    assert all((output / event["receipt_relative"]).is_file() for event in events)
    with pytest.raises(ValueError, match="already exists"):
        downloading.download(requested, output)


@pytest.mark.parametrize(
    ("requested", "field", "value"),
    [
        (URL, "versionNumber", "2.0.0"),
        (URL, "status", "under_review"),
        (URL, "absoluteUrl", URL.replace("test-model", "different")),
        (SHARE, "shareUrl", SHARE.replace("05679496", "15679496")),
        (SHARE, "absoluteUrl", URL.replace("test-model", "different")),
        (SHARE, "absoluteUrl", None),
        (SHARE, "codebase", {"identifier": "different"}),
        (SHARE, "versionNumber", "2.0.0"),
    ],
)
def test_identity_mismatch_stops_before_archive(tmp_path, http_capture, requested, field, value):
    http_capture["metadata"][field] = value
    output = tmp_path / "bundle"
    with pytest.raises(ValueError, match="metadata"):
        downloading.download(requested, output)
    assert not output.exists()
    assert http_capture["calls"] == [(requested, "application/json")]
    [failed] = tmp_path.glob("bundle.failed-*")
    assert read_json(failed / "acquisition-failure.json")["status"] == "failed"
    assert (failed / "metadata.json").is_file()
    with pytest.raises(ValueError, match="failed acquisition"):
        verify_bundle(failed)


@pytest.mark.parametrize("failure", ["too_large", "truncated", "http_error", "network"])
def test_failed_bodies_and_receipts_are_preserved(tmp_path, monkeypatch, http_capture, failure):
    monkeypatch.setattr(downloading, "MAX_DOWNLOAD", 16)
    body = b"partially-captured-archive"
    if failure == "too_large":
        response = Response(body, SHARE + "download/", "application/zip")
    elif failure == "truncated":
        response = Response(b"partial", SHARE + "download/", "application/zip", length=15)
    elif failure == "http_error":
        response = urllib.error.HTTPError(
            SHARE + "download/", 404, "Not Found", Message(), io.BytesIO(b"missing")
        )
    else:
        response = urllib.error.URLError("private-auth-token-must-not-be-recorded")
    http_capture["overrides"][(SHARE + "download/", "*/*")] = response
    output = tmp_path / "bundle"
    with pytest.raises(ValueError):
        downloading.download(SHARE, output)
    assert not output.exists()
    [failed] = tmp_path.glob("bundle.failed-*")
    receipt = read_json(failed / "http/03-archive/response.json")
    assert receipt["status"] == "failed"
    assert receipt["bytes_captured"] <= 16
    assert receipt["sha256"] == digest(failed / "archive.zip")
    if failure == "too_large":
        assert (failed / "archive.zip").read_bytes() == body[:16]
    if failure == "truncated":
        assert not receipt["body_complete"]
    if failure == "http_error":
        assert receipt["http_status"] == 404
        assert (failed / "archive.zip").read_bytes() == b"missing"
    assert "private-auth-token" not in json.dumps(receipt)
    with pytest.raises(ValueError, match="failed acquisition"):
        verify_bundle(failed)


def test_observer_failure_prevents_dispatch(tmp_path, http_capture):
    def observer(event):
        if event["event"] == "http_request":
            raise OSError("journal unavailable")

    with pytest.raises(ValueError):
        downloading.download(URL, tmp_path / "bundle", observer=observer)
    assert http_capture["calls"] == []
    [failed] = tmp_path.glob("bundle.failed-*")
    assert (failed / "http/01-metadata/request.json").is_file()
    assert (failed / "acquisition-failure.json").is_file()


def test_failed_preparation_cannot_be_verified_as_a_bundle(tmp_path, monkeypatch, http_capture):

    finish = prepare.finish_bundle

    def fail_after_finish(*args, **kwargs):
        finish(*args, **kwargs)
        raise OSError("interrupted after preparing")

    monkeypatch.setattr(prepare, "finish_bundle", fail_after_finish)
    with pytest.raises(ValueError):
        downloading.download(URL, tmp_path / "bundle")
    [failed] = tmp_path.glob("bundle.failed-*")
    assert (failed / "bundle.json").exists()
    with pytest.raises(ValueError, match="failed acquisition"):
        verify_bundle(failed)


def test_new_acquisition_receipts_remain_bound_to_metadata(tmp_path, http_capture):
    output = downloading.download(SHARE, tmp_path / "bundle")
    metadata = read_json(output / "metadata.json")
    metadata["versionNumber"] = "2.0.0"
    write_json(output / "metadata.json", metadata, replace=True)
    manifest = read_json(output / "bundle.json")
    manifest["files"]["metadata.json"] = digest(output / "metadata.json")
    write_json(output / "bundle.json", manifest, replace=True)
    with pytest.raises(ValueError):
        verify_bundle(output)


@pytest.mark.parametrize(
    "url",
    [
        SHARE.replace("https:", "http:"),
        SHARE.replace("comses.net", "comses.net.evil.example"),
        SHARE.replace("05679496", "not-a-uuid"),
        SHARE + "?token=secret",
        SHARE + "#fragment",
        SHARE + "download/",
        "https://www.comses.net/unrelated/",
    ],
)
def test_unrecognized_targets_never_dispatch(tmp_path, http_capture, url):
    with pytest.raises(ValueError):
        downloading.download(url, tmp_path / "bundle")
    assert http_capture["calls"] == []


@pytest.mark.parametrize("name", ["metadata", "html"])
def test_metadata_and_html_have_independent_body_limits(tmp_path, monkeypatch, http_capture, name):
    monkeypatch.setattr(downloading, "MAX_METADATA" if name == "metadata" else "MAX_HTML", 10)
    with pytest.raises(downloading.AcquisitionError) as failure:
        downloading.download(URL, tmp_path / "bundle")
    failed = failure.value.capture_path
    path = "metadata.json" if name == "metadata" else "release.html"
    assert (failed / path).stat().st_size == 10
    assert not (failed / "archive.zip").exists()


@pytest.mark.parametrize("body", [b"[]", b"null", b"invalid JSON", b'{"codebase":[]}'])
def test_invalid_metadata_never_reaches_archive(tmp_path, http_capture, body):
    http_capture["overrides"][(URL, "application/json")] = Response(body, URL, "application/json")
    with pytest.raises(downloading.AcquisitionError):
        downloading.download(URL, tmp_path / "bundle")
    assert http_capture["calls"] == [(URL, "application/json")]


def test_published_metadata_without_optional_canonical_link_still_works(tmp_path, http_capture):
    del http_capture["metadata"]["absoluteUrl"]
    verify_bundle(downloading.download(URL, tmp_path / "bundle"))


def test_html_negotiation_failure_stops_before_archive(tmp_path, http_capture):
    http_capture["overrides"][(URL, "text/html")] = Response(b"{}", URL, "application/json")
    with pytest.raises(downloading.AcquisitionError, match="html"):
        downloading.download(URL, tmp_path / "bundle")
    assert http_capture["calls"] == [(URL, "application/json"), (URL, "text/html")]


def test_incomplete_read_preserves_available_body(tmp_path, http_capture):
    class InterruptedResponse(Response):
        def read(self, size: int | None = -1) -> bytes:
            raise http.client.IncompleteRead(b"partial", 20)

    http_capture["overrides"][(URL + "download/", "*/*")] = InterruptedResponse(
        b"", URL + "download/", "application/zip"
    )
    with pytest.raises(downloading.AcquisitionError) as failure:
        downloading.download(URL, tmp_path / "bundle")
    assert (failure.value.capture_path / "archive.zip").read_bytes() == b"partial"
    receipt = read_json(failure.value.capture_path / "http/03-archive/response.json")
    assert receipt["error_type"] == "IncompleteRead"
    assert not receipt["body_complete"]


def test_unsafe_archive_is_retained_without_usable_bundle(tmp_path, http_capture):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("../outside", "must remain captured only")
    http_capture["archive"] = archive.getvalue()
    with pytest.raises(downloading.AcquisitionError, match="archive_unpack") as failure:
        downloading.download(URL, tmp_path / "bundle")
    assert (failure.value.capture_path / "archive.zip").read_bytes() == archive.getvalue()
    assert not (tmp_path / "outside").exists()
    with pytest.raises(ValueError, match="failed acquisition"):
        verify_bundle(failure.value.capture_path)


@pytest.mark.parametrize("record", ["request.json", "response.json"])
def test_receipt_persistence_failure_stops_dependent_requests(
    tmp_path, monkeypatch, http_capture, record
):
    original = downloading.write_json

    def fail_receipt(path, value, **kwargs):
        if path.name == record:
            raise OSError("storage unavailable")
        return original(path, value, **kwargs)

    monkeypatch.setattr(downloading, "write_json", fail_receipt)
    with pytest.raises(downloading.AcquisitionError):
        downloading.download(URL, tmp_path / "bundle")
    expected_calls = [] if record == "request.json" else [(URL, "application/json")]
    assert http_capture["calls"] == expected_calls
    [failed] = tmp_path.glob("bundle.failed-*")
    with pytest.raises(ValueError, match="failed acquisition"):
        verify_bundle(failed)


def test_resolved_hostname_is_preserved_and_verified(tmp_path, http_capture):
    http_capture["overrides"][(URL, "text/html")] = Response(
        b"<html>release</html>", URL.replace("www.", ""), "text/html"
    )
    output = downloading.download(URL, tmp_path / "bundle")
    verify_bundle(output)
    response = read_json(output / "http/02-html/response.json")
    assert response["resolved_url"] == URL.replace("www.", "")


@pytest.mark.parametrize(
    "target",
    [
        "https://example.com/codebases/test-model/releases/1.0.0/",
        URL.replace("test-model", "other-model"),
        URL.replace("https:", "http:"),
        URL.replace("www.", "user:secret@www."),
        URL + "?secret=token",
        "https://www.comses.net/accounts/login/",
    ],
)
def test_redirects_cannot_change_release_or_expose_auth(target):
    request = downloading.urllib.request.Request(URL)
    with pytest.raises(ValueError):
        downloading.CoMSESRedirect(URL).redirect_request(
            request, io.BytesIO(), 302, "Found", http.client.HTTPMessage(), target
        )


def test_hostname_redirect_has_a_receipt_before_following(tmp_path):
    events = []
    request = downloading.urllib.request.Request(URL)
    handler = downloading.CoMSESRedirect(URL, receipt_dir=tmp_path, observer=events.append)
    redirected = handler.redirect_request(
        request, io.BytesIO(), 302, "Found", http.client.HTTPMessage(), URL.replace("www.", "")
    )
    assert redirected is not None
    assert redirected.full_url == URL.replace("www.", "")
    [event] = events
    assert event["event"] == "http_redirect"
    receipt = read_json(Path(event["receipt"]))
    assert receipt["http_status"] == 302
    assert receipt["resolved_url"] == redirected.full_url


def test_malformed_acquisition_receipt_fails_cleanly(tmp_path, http_capture):
    output = downloading.download(URL, tmp_path / "bundle")
    path = output / "http/01-metadata/response.json"
    write_json(path, {}, replace=True)
    manifest = read_json(output / "bundle.json")
    manifest["files"][path.relative_to(output).as_posix()] = digest(path)
    write_json(output / "bundle.json", manifest, replace=True)
    with pytest.raises(ValueError, match="acquisition"):
        verify_bundle(output)
