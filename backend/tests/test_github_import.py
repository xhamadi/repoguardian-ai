"""GitHub archive download tests, run against a LOCAL HTTP stub with an injected URL validator.

Nothing here contacts github.com. They show the downloader enforces redirect validation, size, time and
format limits; they do not show how github.com itself behaves.
"""

from __future__ import annotations

import io
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from repoguardian.core.errors import ArchiveRejected, DownloadFailed, InvalidRepositoryUrl
from repoguardian.importers.github_download import download_archive
from repoguardian.importers.github_url import GitHubRepoRef, parse_github_url
from tests.helpers import make_zip
from tests.test_service import build_service

REF = GitHubRepoRef("octocat", "Hello-World")


def wrapped_zip_bytes(wrapper="Hello-World-abc123", files=None):
    files = files or {"a.py": "x = 1\n", "pkg/b.py": "y = 2\n", "README.md": "# hi\n"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{wrapper}/", b"")
        for name, content in files.items():
            zf.writestr(f"{wrapper}/{name}", content)
    return buf.getvalue()


class Stub:
    def __init__(self):
        stub = self
        self.zip_bytes = wrapped_zip_bytes()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _redirect(self, location):
                self.send_response(302)
                self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                p = self.path
                try:
                    if p == "/ok.zip":
                        self._send(stub.zip_bytes)
                    elif p == "/redirect-ok":
                        self._redirect("/ok.zip")
                    elif p == "/redirect-evil":
                        self._redirect("http://evil.example/x.zip")
                    elif p == "/loop":
                        self._redirect("/loop")
                    elif p == "/notzip":
                        self._send(b"<html>not a zip</html>")
                    elif p == "/empty":
                        self._send(b"")
                    elif p == "/big":  # honest Content-Length, far over the cap
                        self.send_response(200)
                        self.send_header("Content-Length", str(10_000_000))
                        self.end_headers()
                    elif p == "/stream-big":  # no Content-Length: the cap must be enforced while streaming
                        self.send_response(200)
                        self.send_header("Connection", "close")
                        self.end_headers()
                        self.wfile.write(b"PK" + b"x" * 200_000)
                    elif p == "/slow":
                        self.send_response(200)
                        self.send_header("Content-Length", "100000")
                        self.end_headers()
                        self.wfile.write(b"PK")
                        self.wfile.flush()
                        time.sleep(3)
                    elif p in ("/trickle", "/cut-off"):  # steady but slow; /cut-off then closes early
                        half = len(stub.zip_bytes) if p == "/trickle" else len(stub.zip_bytes) // 2
                        self.send_response(200)
                        self.send_header("Content-Length", str(len(stub.zip_bytes)))
                        self.end_headers()
                        step = max(1, half // 8)
                        for i in range(0, half, step):
                            self.wfile.write(stub.zip_bytes[i : min(i + step, half)])
                            self.wfile.flush()
                            time.sleep(0.15 if p == "/trickle" else 0)
                    elif p in ("/404", "/403"):
                        self.send_response(int(p[1:]))
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                    else:
                        self.send_response(500)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                except ConnectionError:
                    pass

            def _send(self, body):
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=lambda: self._server.serve_forever(poll_interval=0.01), daemon=True)

    @property
    def base(self):
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def options(self, path):
        base = self.base
        return {"url": base + path, "url_validator": lambda u: u.startswith(base + "/"), "use_env_proxies": False}

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def stub():
    with Stub() as s:
        yield s


def fetch(stub, tmp_path, path, **extra):
    dest = tmp_path / "dl.zip"
    opts = {**stub.options(path), "max_bytes": 5_000_000, "stall_timeout_s": 5.0, **extra}
    return dest, lambda: download_archive(REF, dest, **opts)


def test_downloads_a_zip(stub, tmp_path):
    dest, go = fetch(stub, tmp_path, "/ok.zip")
    assert go() == len(stub.zip_bytes)
    assert dest.read_bytes() == stub.zip_bytes


def test_follows_a_redirect_that_passes_validation(stub, tmp_path):
    dest, go = fetch(stub, tmp_path, "/redirect-ok")
    assert go() > 0 and dest.read_bytes()[:2] == b"PK"


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/redirect-evil", "redirect_blocked"),
        ("/notzip", "not_a_zip"),
        ("/empty", "not_a_zip"),
        ("/big", "download_too_large"),
        ("/stream-big", "download_too_large"),
        ("/404", "repo_not_found"),
        ("/403", "rate_limited"),
        ("/loop", "download_failed"),
        ("/oops", "download_failed"),
    ],
)
def test_refusals_are_specific_and_leave_no_file(stub, tmp_path, path, code):
    dest, go = fetch(stub, tmp_path, path, max_bytes=100_000)
    with pytest.raises(DownloadFailed) as exc:
        go()
    assert exc.value.code == code
    assert not dest.exists()


def test_slow_download_times_out(stub, tmp_path):
    dest, go = fetch(stub, tmp_path, "/slow", stall_timeout_s=0.5)
    started = time.monotonic()
    with pytest.raises(DownloadFailed) as exc:
        go()
    assert exc.value.code == "download_timeout" and time.monotonic() - started < 3
    assert not dest.exists()


def test_unreachable_host_is_reported(tmp_path):
    dest = tmp_path / "dl.zip"
    with pytest.raises(DownloadFailed) as exc:
        download_archive(
            REF, dest, max_bytes=1000, stall_timeout_s=2, url="http://127.0.0.1:1/x",
            url_validator=lambda u: True, use_env_proxies=False,
        )  # fmt: skip
    assert exc.value.code == "download_failed" and not dest.exists()


def test_default_validator_rejects_non_github_start_urls(tmp_path):
    with pytest.raises(DownloadFailed) as exc:
        download_archive(REF, tmp_path / "x.zip", max_bytes=1000, url="https://evil.example/x.zip")
    assert exc.value.code == "url_blocked"


# -- through the service ------------------------------------------------------------


def make_service(tmp_path, stub, path="/ok.zip"):
    svc = build_service(tmp_path, [])
    svc.download_options = {k: v for k, v in stub.options(path).items()}
    return svc


def test_import_github_strips_the_wrapper_directory_and_records_provenance(stub, tmp_path):
    svc = make_service(tmp_path, stub)
    repo = svc.import_github("https://github.com/octocat/Hello-World")
    assert (repo["name"], repo["source"], repo["source_ref"]) == ("Hello-World", "github", "octocat/Hello-World")
    assert repo["file_count"] == 3 and repo["primary_language"] == "Python"
    root = svc.settings.data_dir / repo["storage_path"]
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == [
        "README.md", "a.py", "pkg/b.py",
    ]  # fmt: skip
    assert list(svc.settings.tmp_dir.iterdir()) == []  # temporary archive removed


def test_import_github_records_the_branch(stub, tmp_path):
    repo = make_service(tmp_path, stub).import_github("https://github.com/octocat/Hello-World/tree/dev")
    assert repo["source_ref"] == "octocat/Hello-World@dev"


def test_bad_url_fails_before_any_network_access(tmp_path):
    svc = build_service(tmp_path, [])
    svc.download_options = {"url": "http://127.0.0.1:1/never", "url_validator": lambda u: True}
    with pytest.raises(InvalidRepositoryUrl):
        svc.import_github("https://evil.com/octocat/Hello-World")


def test_failed_download_leaves_nothing_behind(stub, tmp_path):
    svc = make_service(tmp_path, stub, "/404")
    with pytest.raises(DownloadFailed):
        svc.import_github("https://github.com/octocat/Hello-World")
    assert svc.list_repositories() == [] and list(svc.settings.tmp_dir.iterdir()) == []
    assert list(svc.settings.repos_dir.iterdir()) == []


def test_downloaded_archive_goes_through_the_same_hardening_as_uploads(stub, tmp_path):
    stub.zip_bytes = wrapped_zip_bytes(files={"../../escape.py": "x = 1\n", "ok.py": "y = 2\n"})
    svc = make_service(tmp_path, stub)
    with pytest.raises(ArchiveRejected) as exc:
        svc.import_github("https://github.com/octocat/Hello-World")
    assert exc.value.code == "path_traversal"
    assert svc.list_repositories() == [] and list(svc.settings.tmp_dir.iterdir()) == []


# -- wrapper-directory stripping (unit level) -----------------------------------------


def test_strip_only_applies_when_everything_is_under_one_root(tmp_path):
    from repoguardian.core.config import ImportLimits
    from repoguardian.importers.zip_import import import_zip

    limits = ImportLimits()

    def run(files, name):
        archive = make_zip(tmp_path / f"{name}.zip", files)
        return sorted(f.path for f in import_zip(archive, tmp_path / name, limits, strip_single_root=True).files)

    assert run({"proj-1/a.py": "x = 1\n", "proj-1/sub/b.py": "x = 1\n"}, "one") == ["a.py", "sub/b.py"]
    assert run({"proj-1/a.py": "x = 1\n", "other/b.py": "x = 1\n"}, "two") == ["other/b.py", "proj-1/a.py"]
    assert run({"a.py": "x = 1\n", "proj-1/b.py": "x = 1\n"}, "mixed") == ["a.py", "proj-1/b.py"]
    # Without the flag the wrapper is kept.
    archive = make_zip(tmp_path / "keep.zip", {"proj-1/a.py": "x = 1\n"})
    assert [f.path for f in import_zip(archive, tmp_path / "keep", limits).files] == ["proj-1/a.py"]


def test_parse_is_still_strict():
    assert parse_github_url("https://github.com/octocat/Hello-World").archive_url.startswith("https://codeload.github.com/")


def test_slow_but_steady_download_outlasts_the_stall_limit(stub, tmp_path):
    # The whole transfer takes over a second, longer than the 0.6 s stall limit, but data keeps arriving.
    dest, go = fetch(stub, tmp_path, "/trickle", stall_timeout_s=0.6)
    began = time.monotonic()
    assert go() == len(stub.zip_bytes) and dest.read_bytes() == stub.zip_bytes
    assert time.monotonic() - began > 0.6


def test_total_limit_stops_an_endless_trickle(stub, tmp_path):
    dest, go = fetch(stub, tmp_path, "/trickle", total_timeout_s=0.3)
    with pytest.raises(DownloadFailed) as exc:
        go()
    assert exc.value.code == "download_timeout" and not dest.exists()


def test_connection_closed_early_is_reported(stub, tmp_path):
    dest, go = fetch(stub, tmp_path, "/cut-off")
    with pytest.raises(DownloadFailed) as exc:
        go()
    assert exc.value.code == "download_failed" and not dest.exists()
