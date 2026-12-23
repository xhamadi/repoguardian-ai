"""Strict parsing of public GitHub repository URLs.

This module only *validates* and *constructs* URLs. It performs no network
access. The archive download itself is not implemented in this build; when it
is, it must call `is_allowed_download_url` on every redirect hop.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from repoguardian.core.errors import InvalidRepositoryUrl

ALLOWED_HOSTS = frozenset({"github.com", "www.github.com"})
ALLOWED_DOWNLOAD_HOSTS = frozenset({"codeload.github.com", "github.com"})

_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_REPO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_REF = re.compile(r"^[A-Za-z0-9._/-]{1,200}$")
_MAX_URL_LENGTH = 300


@dataclass(frozen=True)
class GitHubRepoRef:
    owner: str
    repo: str
    ref: str | None = None

    @property
    def display_name(self) -> str:
        return f"{self.owner}/{self.repo}"

    @property
    def archive_url(self) -> str:
        return f"https://codeload.github.com/{self.owner}/{self.repo}/zip/{self.ref or 'HEAD'}"


def _bad(message: str) -> InvalidRepositoryUrl:
    return InvalidRepositoryUrl("invalid_github_url", message)


def parse_github_url(raw: str) -> GitHubRepoRef:
    if not isinstance(raw, str) or not raw:
        raise _bad("A repository URL is required.")
    if len(raw) > _MAX_URL_LENGTH:
        raise _bad("The URL is too long.")
    # Printable ASCII only: rejects whitespace, control characters and
    # look-alike Unicode in one check.
    if any(ord(ch) <= 32 or ord(ch) > 126 for ch in raw):
        raise _bad("The URL contains whitespace or unsupported characters.")
    try:
        parts = urlsplit(raw)
    except ValueError:
        raise _bad("The URL could not be parsed.") from None
    if parts.scheme != "https":
        raise _bad("Only https:// URLs are accepted.")
    if "@" in parts.netloc:
        raise _bad("URLs with embedded credentials are not accepted.")
    if ":" in parts.netloc:
        raise _bad("URLs with an explicit port are not accepted.")
    if (parts.hostname or "") not in ALLOWED_HOSTS:
        raise _bad("Only github.com repositories are supported.")
    if parts.query or parts.fragment:
        raise _bad("The URL must not contain a query string or fragment.")

    segments = parts.path.strip("/").split("/") if parts.path.strip("/") else []
    if len(segments) == 2:
        owner, repo, ref_parts = segments[0], segments[1], []
    elif len(segments) >= 4 and segments[2] == "tree":
        owner, repo, ref_parts = segments[0], segments[1], segments[3:]
    else:
        raise _bad("Expected https://github.com/<owner>/<repo> (optionally /tree/<branch>).")

    if repo.endswith(".git"):
        repo = repo[: -len(".git")]
    if not _OWNER.match(owner) or owner.endswith("-"):
        raise _bad("The repository owner is not a valid GitHub name.")
    if not _REPO.match(repo) or repo in {".", ".."}:
        raise _bad("The repository name is not valid.")

    ref: str | None = None
    if ref_parts:
        ref = "/".join(ref_parts)
        if not _REF.match(ref) or ".." in ref or ref.startswith(("/", ".")) or ref.endswith(("/", ".")):
            raise _bad("The branch or tag name is not valid.")
    return GitHubRepoRef(owner=owner, repo=repo, ref=ref)


def is_allowed_download_url(url: str) -> bool:
    """True if ``url`` is an acceptable archive download or redirect target."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and (parts.hostname or "") in ALLOWED_DOWNLOAD_HOSTS
        and parts.username is None
        and parts.password is None
        and port in (None, 443)
    )
