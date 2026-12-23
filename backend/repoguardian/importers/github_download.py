"""Download a public GitHub repository as a ZIP archive (no git, no authentication).

Safety: the start URL and EVERY redirect hop must pass ``url_validator`` (HTTPS, an allow-listed
GitHub host, no credentials, default port); the body is size-capped while streaming and under a
total time limit; and it must begin with the ZIP signature. The result is only a file on disk:
the archive then goes through the same hardened extractor as an uploaded ZIP.

NOT EXERCISED AGAINST github.com in this build (the development sandbox had no GitHub access).
Tests run it against a local HTTP stub using an injected validator; real-world behaviour such as
GitHub's response headers, rate limits and archives that contain symlinks is unverified.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from repoguardian import __version__
from repoguardian.core.errors import DownloadFailed
from repoguardian.importers.github_url import GitHubRepoRef, is_allowed_download_url

_CHUNK = 64 * 1024
MAX_REDIRECTS = 3


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS
    max_repeats = MAX_REDIRECTS

    def __init__(self, validator: Callable[[str], bool]):
        self._validator = validator

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self._validator(newurl):
            raise DownloadFailed("redirect_blocked", "GitHub redirected the download to a location that is not allowed.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_archive(
    ref: GitHubRepoRef,
    dest_file: Path,
    *,
    max_bytes: int,
    timeout_s: float = 60.0,
    url: str | None = None,
    url_validator: Callable[[str], bool] = is_allowed_download_url,
    use_env_proxies: bool = True,
) -> int:
    """Stream the archive to ``dest_file`` (which must not exist). Returns bytes written.

    ``url`` and ``url_validator`` exist so tests can target a local stub; production code uses the defaults.
    System proxy settings are honoured by default so users behind a corporate proxy can import.
    """
    target = url or ref.archive_url
    if not url_validator(target):
        raise DownloadFailed("url_blocked", "The archive URL is not an allowed GitHub download address.")

    handlers: list = [_CheckedRedirect(url_validator)]
    if not use_env_proxies:
        handlers.insert(0, urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    request = urllib.request.Request(
        target, headers={"User-Agent": f"RepoGuardian-AI/{__version__}", "Accept": "application/zip"}
    )
    deadline = time.monotonic() + timeout_s
    written = 0
    created = False
    try:
        with opener.open(request, timeout=timeout_s) as response:
            if not url_validator(response.geturl()):
                raise DownloadFailed("redirect_blocked", "The download ended at a location that is not allowed.")
            declared = response.headers.get("Content-Length", "")
            if declared.isdigit() and int(declared) > max_bytes:
                raise DownloadFailed("download_too_large", "The repository archive is larger than the allowed size.")
            with open(dest_file, "xb") as out:
                created = True
                while True:
                    chunk = response.read(_CHUNK)
                    if not chunk:
                        break
                    if written == 0 and not chunk.startswith(b"PK"):
                        raise DownloadFailed("not_a_zip", "The download is not a ZIP archive.")
                    written += len(chunk)
                    if written > max_bytes:
                        raise DownloadFailed("download_too_large", "The repository archive is larger than the allowed size.")
                    if time.monotonic() > deadline:
                        raise DownloadFailed("download_timeout", f"The download took longer than {timeout_s:.0f}s.")
                    out.write(chunk)
        if written == 0:
            raise DownloadFailed("not_a_zip", "The download was empty.")
        return written
    except DownloadFailed:
        _discard(dest_file, created)
        raise
    except urllib.error.HTTPError as exc:
        _discard(dest_file, created)
        if exc.code == 404:
            raise DownloadFailed("repo_not_found", "Repository not found. It may not exist or may be private.") from None
        if exc.code in (403, 429):
            raise DownloadFailed("rate_limited", "GitHub refused the request (rate limit or access denied).") from None
        raise DownloadFailed("download_failed", f"GitHub answered HTTP {exc.code}.") from None
    except TimeoutError:
        _discard(dest_file, created)
        raise DownloadFailed("download_timeout", f"The download took longer than {timeout_s:.0f}s.") from None
    except (urllib.error.URLError, OSError):
        _discard(dest_file, created)
        raise DownloadFailed("download_failed", "Could not reach GitHub. Check your internet connection.") from None
    except BaseException:
        _discard(dest_file, created)
        raise


def _discard(path: Path, created: bool) -> None:
    if created:
        path.unlink(missing_ok=True)
