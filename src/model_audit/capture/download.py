"""Capture versioned and shared CoMSES releases without executing their contents."""

import http.client
import re
import stat
import tempfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from model_audit.common import ReleaseSnapshot, digest, inside, now, read_json, write_json

MAX_DOWNLOAD = 200 * 1024 * 1024
MAX_METADATA = 10 * 1024 * 1024
MAX_HTML = 10 * 1024 * 1024
MAX_EXPANDED = 1024 * 1024 * 1024
MAX_FILES = 10_000
HOSTS = {"comses.net", "www.comses.net"}
Observer = Callable[[dict], None]


def _release_target(url: str) -> tuple[str, str | None, str | None]:
    parsed = urlsplit(url)
    published = re.fullmatch(
        r"/codebases/([A-Za-z0-9][A-Za-z0-9_.-]*)/releases/([0-9]+\.[0-9]+\.[0-9]+)/?",
        parsed.path,
    )
    shared = re.fullmatch(
        r"/codebase-release/([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})/?",
        parsed.path,
    )
    if (
        url != url.strip()
        or any(ord(char) < 32 or ord(char) == 127 for char in url)
        or parsed.scheme != "https"
        or parsed.hostname not in HOSTS
        or parsed.username
        or parsed.password
        or parsed.port not in {None, 443}
        or "?" in url
        or "#" in url
        or not (published or shared)
    ):
        raise ValueError("Use an HTTPS CoMSES versioned release or UUID review/share URL")
    if shared:
        return f"https://www.comses.net/codebase-release/{shared[1].lower()}/", None, None
    assert published is not None
    identifier, version = published.groups()
    return f"https://www.comses.net/codebases/{identifier}/releases/{version}/", identifier, version


def release_url(url: str) -> tuple[str, str, str]:
    canonical, identifier, version = _release_target(url)
    if identifier is None or version is None:
        raise ValueError("Use an HTTPS CoMSES URL identifying a specific published release")
    return canonical, identifier, version


def release_name(url: str) -> str:
    """A folder name for the release a URL names: the start of its codebase ID and its version,
    or the start of its review UUID."""
    canonical, identifier, version = _release_target(url)
    if identifier is None:
        return canonical.rstrip("/").rsplit("/", 1)[-1][:8]
    return f"{identifier[:8]}-{version}"


def _request_url(url: str) -> str:
    suffix = "download/" if url.endswith("/download/") else ""
    return _release_target(url.removesuffix(suffix) if suffix else url)[0] + suffix


class CoMSESRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(
        self,
        requested_url: str | None = None,
        *,
        receipt_dir: Path | None = None,
        capture_root: Path | None = None,
        observer: Observer | None = None,
    ):
        super().__init__()
        self.requested_url = requested_url
        self.receipt_dir = receipt_dir
        self.capture_root = capture_root
        self.observer = observer
        self.redirects = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.redirects += 1
        record = {
            "schema_version": 1,
            "requested_url": req.full_url,
            "resolved_url": None,
            "http_status": code,
            "status": "rejected",
            "recorded_at": now(),
        }
        try:
            resolved = _request_url(newurl)
            record["resolved_url"] = newurl
            if self.requested_url is not None and resolved != _request_url(self.requested_url):
                raise ValueError("CoMSES capture redirected to a different release resource")
            redirect = super().redirect_request(req, fp, code, msg, headers, newurl)
            record["status"] = "allowed"
            return redirect
        finally:
            if self.receipt_dir is not None:
                path = self.receipt_dir / f"redirect-{self.redirects:02d}.json"
                write_json(path, record)
                _observe(self.observer, "http_redirect", path, self.capture_root)


def _observe(
    observer: Observer | None, event: str, receipt: Path, capture_root: Path | None = None
) -> None:
    if observer is not None:
        root = capture_root or receipt.parent
        observer(
            {
                "event": event,
                "receipt": str(receipt),
                "capture_root": str(root),
                "receipt_relative": receipt.relative_to(root).as_posix(),
                "record": read_json(receipt),
            }
        )


def fetch(
    url: str,
    target: Path,
    *,
    accept: str,
    limit: int,
    receipt_dir: Path | None = None,
    observer: Observer | None = None,
) -> dict:
    expected = _request_url(url)
    if limit < 1:
        raise ValueError("Capture byte limit must be positive")
    request = urllib.request.Request(
        url, headers={"Accept": accept, "User-Agent": "model-audit (static inspection)"}
    )
    if receipt_dir is not None:
        write_json(
            receipt_dir / "request.json",
            {
                "schema_version": 1,
                "requested_url": url,
                "method": "GET",
                "accept": accept,
                "limit_bytes": limit,
                "started_at": now(),
            },
        )
    record = {
        "schema_version": 1,
        "requested_url": url,
        "resolved_url": None,
        "http_status": None,
        "content_type": None,
        "bytes_captured": 0,
        "sha256": None,
        "body_complete": False,
        "status": "failed",
        "error_type": None,
    }
    created = False
    try:
        with target.open("xb") as stream:
            created = True
            if receipt_dir is not None:
                _observe(observer, "http_request", receipt_dir / "request.json", target.parent)
            opener = urllib.request.build_opener(
                CoMSESRedirect(
                    url, receipt_dir=receipt_dir, capture_root=target.parent, observer=observer
                )
            )
            try:
                response = opener.open(request, timeout=45)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                resolved = response.geturl()
                normalized = _request_url(resolved)
                record.update(
                    resolved_url=resolved,
                    http_status=response.status,
                    content_type=response.headers.get_content_type(),
                )
                if normalized != expected:
                    raise ValueError("CoMSES response identifies a different release resource")
                length_header = response.headers.get("Content-Length")
                length = int(length_header) if length_header is not None else None
                total = 0
                while True:
                    interrupted = None
                    try:
                        chunk = response.read(min(1024 * 1024, limit - total + 1))
                    except http.client.IncompleteRead as error:
                        chunk, interrupted = error.partial, error
                    stream.write(chunk[: limit - total])
                    total += len(chunk)
                    if total > limit:
                        raise ValueError(f"Download exceeds {limit} bytes")
                    if interrupted is not None:
                        raise interrupted
                    if not chunk:
                        break
                if length is not None and total != length:
                    raise ValueError("HTTP body does not match its declared length")
                record["body_complete"] = True
                if response.status != 200:
                    raise ValueError("CoMSES returned an unsuccessful HTTP status")
                record["status"] = "captured"
    except BaseException as error:
        record["status"] = "failed"
        record["error_type"] = type(error).__name__
        raise
    finally:
        if created:
            record.update(bytes_captured=target.stat().st_size, sha256=digest(target))
        record["finished_at"] = now()
        if receipt_dir is not None:
            write_json(receipt_dir / "response.json", record)
            _observe(observer, "http_response", receipt_dir / "response.json", target.parent)
    return record


def unpack(archive: Path, destination: Path) -> None:
    destination.mkdir(exist_ok=False)
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        if len(entries) > MAX_FILES or sum(item.file_size for item in entries) > MAX_EXPANDED:
            raise ValueError("Archive exceeds the file-count or expanded-size limit")
        seen = set()
        for entry in entries:
            name = entry.filename.rstrip("/")
            path = inside(destination, name)
            if name in seen:
                raise ValueError(f"Duplicate archive path: {name}")
            seen.add(name)
            kind = stat.S_IFMT(entry.external_attr >> 16)
            if kind not in {0, stat.S_IFREG, stat.S_IFDIR}:
                raise ValueError(f"Archive contains a link or special file: {name}")
            if entry.flag_bits & 1:
                raise ValueError("Encrypted archives are not supported")
            if entry.file_size > max(entry.compress_size, 1) * 1000:
                raise ValueError("Archive exceeds the compression-ratio limit")
            if entry.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with package.open(entry) as source, path.open("xb") as output:
                    copied = 0
                    while chunk := source.read(1024 * 1024):
                        copied += len(chunk)
                        if copied > entry.file_size or copied > MAX_EXPANDED:
                            raise ValueError("Archive entry exceeds its declared size")
                        output.write(chunk)


def _metadata_link(value) -> str:
    if not isinstance(value, str):
        raise ValueError("CoMSES metadata is missing a release identity link")
    if value.startswith("/") and not value.startswith("//"):
        value = "https://www.comses.net" + value
    return _release_target(value)[0]


def _metadata_identity(url: str, metadata: dict) -> dict:
    requested, identifier, version = _release_target(url)
    if not isinstance(metadata, dict) or not isinstance(metadata.get("codebase"), dict):
        raise ValueError("CoMSES metadata must contain a release and codebase object")
    actual_identifier = metadata["codebase"].get("identifier")
    actual_version = metadata.get("versionNumber")
    status = metadata.get("status")
    if not isinstance(actual_identifier, str) or not isinstance(actual_version, str):
        raise ValueError("CoMSES metadata has no usable identifier or version")
    canonical, _, _ = release_url(
        f"https://www.comses.net/codebases/{actual_identifier}/releases/{actual_version}/"
    )
    if not isinstance(status, str) or not status.strip():
        raise ValueError("CoMSES metadata has no release status")
    if identifier is None:
        if _metadata_link(metadata.get("shareUrl")) != requested:
            raise ValueError("CoMSES metadata share identity does not match the requested URL")
        if _metadata_link(metadata.get("absoluteUrl")) != canonical:
            raise ValueError("CoMSES metadata canonical identity does not match its release")
    elif (
        status != "published"
        or actual_identifier != identifier
        or actual_version != version
        or (
            metadata.get("absoluteUrl") is not None
            and _metadata_link(metadata["absoluteUrl"]) != canonical
        )
    ):
        raise ValueError("CoMSES metadata does not identify the requested published release")
    return {
        "release_url": requested,
        "canonical_url": canonical,
        "identifier": actual_identifier,
        "version": actual_version,
        "release_status": status,
        "route": "share" if identifier is None else "published",
    }


class AcquisitionError(ValueError):
    def __init__(self, phase: str, capture_path: Path, error: BaseException):
        super().__init__(
            f"Acquisition failed during {phase} ({type(error).__name__}); "
            f"capture retained at {capture_path}"
        )
        self.capture_path = capture_path


def download(url: str, output: Path, *, observer: Observer | None = None) -> Path:
    """Capture a release, notifying observers after each receipt is saved.

    Observer paths move on success; receipt_relative stays valid below the returned path.
    """
    from model_audit.capture.prepare import finish_bundle, verify_bundle

    requested, _, _ = _release_target(url)
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}; reuse it or choose a new directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix=f"{output.name}.failed-", dir=output.parent))
    phase = "start"
    try:
        write_json(
            root / "acquisition-start.json",
            {"schema_version": 1, "requested_url": url, "status": "started", "started_at": now()},
        )
        _observe(observer, "acquisition_started", root / "acquisition-start.json")
        captures = {}
        metadata = {}
        identity = {}
        for index, (name, path, accept, limit) in enumerate(
            (
                ("metadata", "metadata.json", "application/json", MAX_METADATA),
                ("html", "release.html", "text/html", MAX_HTML),
                ("archive", "archive.zip", "*/*", MAX_DOWNLOAD),
            ),
            1,
        ):
            phase = name
            receipt_dir = root / "http" / f"{index:02d}-{name}"
            response = fetch(
                requested + ("download/" if name == "archive" else ""),
                root / path,
                accept=accept,
                limit=limit,
                receipt_dir=receipt_dir,
                observer=observer,
            )
            captures[name] = {
                "path": path,
                "sha256": response["sha256"],
                "request": (receipt_dir / "request.json").relative_to(root).as_posix(),
                "response": (receipt_dir / "response.json").relative_to(root).as_posix(),
            }
            if name == "metadata":
                metadata = read_json(root / path)
                identity = _metadata_identity(url, metadata)
            elif name == "html" and response["content_type"] not in {
                "text/html",
                "application/xhtml+xml",
            }:
                raise ValueError("CoMSES did not return an HTML release page")
        phase = "archive_unpack"
        unpack(root / "archive.zip", root / "inputs")
        write_json(
            root / "acquisition.json",
            {
                "schema_version": 1,
                "kind": "comses_acquisition",
                "status": "captured",
                "requested_url": url,
                "captured_at": now(),
                "identity": identity,
                "captures": captures,
            },
        )
        _observe(observer, "acquisition_captured", root / "acquisition.json")
        phase = "preparation"
        finish_bundle(root, requested, identity["version"], metadata)
        verify_bundle(root)
        _observe(observer, "bundle_prepared", root / "bundle.json")
        phase = "publication_local"
        if output.exists() or output.is_symlink():
            raise ValueError("Output directory was created during acquisition")
        root.rename(output)
    except BaseException as error:
        write_json(
            root / "acquisition-failure.json",
            {
                "schema_version": 1,
                "status": "failed",
                "phase": phase,
                "error_type": type(error).__name__,
                "failed_at": now(),
            },
        )
        if not isinstance(error, Exception):
            raise
        raise AcquisitionError(phase, root, error) from None
    return output


def verify_acquisition(root: Path, manifest: dict, snapshot: ReleaseSnapshot) -> None:
    try:
        _verify_acquisition(root, manifest, snapshot)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("Malformed acquisition record") from error


def _verify_acquisition(root: Path, manifest: dict, snapshot: ReleaseSnapshot) -> None:
    acquisition = read_json(root / "acquisition.json")
    if (
        acquisition.get("schema_version") != 1
        or acquisition.get("kind") != "comses_acquisition"
        or acquisition.get("status") != "captured"
        or manifest.get("acquisition") != "acquisition.json"
        or "acquisition.json" not in manifest["files"]
    ):
        raise ValueError("Unsupported or incomplete acquisition record")
    identity = _metadata_identity(acquisition["requested_url"], read_json(root / "metadata.json"))
    if (
        acquisition["identity"] != identity
        or str(snapshot.release_url) != identity["release_url"]
        or snapshot.release_version != identity["version"]
    ):
        raise ValueError("Acquisition identity does not match the snapshot")
    captures = acquisition["captures"]
    if set(captures) != {"metadata", "html", "archive"}:
        raise ValueError("Acquisition is missing a required capture")
    for index, (name, path, accept) in enumerate(
        (
            ("metadata", "metadata.json", "application/json"),
            ("html", "release.html", "text/html"),
            ("archive", "archive.zip", "*/*"),
        ),
        1,
    ):
        capture = captures[name]
        prefix = f"http/{index:02d}-{name}"
        if capture["path"] != path or any(
            capture[key] != f"{prefix}/{key}.json" for key in ("request", "response")
        ):
            raise ValueError("Acquisition capture paths do not match their roles")
        for relative in (path, capture["request"], capture["response"]):
            if relative not in manifest["files"]:
                raise ValueError("Acquisition capture is not covered by bundle hashes")
        request = read_json(root / capture["request"])
        response = read_json(root / capture["response"])
        expected_url = identity["release_url"] + ("download/" if name == "archive" else "")
        if (
            request["schema_version"] != 1
            or response["schema_version"] != 1
            or request["method"] != "GET"
            or request["requested_url"] != expected_url
            or request["accept"] != accept
            or response["requested_url"] != expected_url
            or _request_url(response["resolved_url"]) != expected_url
            or response["status"] != "captured"
            or response["http_status"] != 200
            or not isinstance(response["content_type"], str)
            or (
                name == "html"
                and response["content_type"] not in {"text/html", "application/xhtml+xml"}
            )
            or not response["body_complete"]
            or response["error_type"] is not None
            or response["sha256"] != capture["sha256"]
            or response["sha256"] != digest(root / path)
            or response["bytes_captured"] != (root / path).stat().st_size
            or response["bytes_captured"] > request["limit_bytes"]
        ):
            raise ValueError("Acquisition HTTP receipt does not match its captured body")
