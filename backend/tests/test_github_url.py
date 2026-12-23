from __future__ import annotations

import pytest

from repoguardian.core.errors import InvalidRepositoryUrl
from repoguardian.importers.github_url import GitHubRepoRef, is_allowed_download_url, parse_github_url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/octocat/Hello-World", GitHubRepoRef("octocat", "Hello-World")),
        ("https://github.com/octocat/Hello-World/", GitHubRepoRef("octocat", "Hello-World")),
        ("https://github.com/octocat/Hello-World.git", GitHubRepoRef("octocat", "Hello-World")),
        ("https://www.github.com/octocat/Hello-World", GitHubRepoRef("octocat", "Hello-World")),
        ("HTTPS://GITHUB.COM/octocat/Hello-World", GitHubRepoRef("octocat", "Hello-World")),
        ("https://github.com/octocat/Hello-World/tree/main", GitHubRepoRef("octocat", "Hello-World", "main")),
        ("https://github.com/o/r/tree/release/v1.0", GitHubRepoRef("o", "r", "release/v1.0")),
        ("https://github.com/octocat/.github", GitHubRepoRef("octocat", ".github")),
    ],
)
def test_accepts_valid_urls(url, expected):
    assert parse_github_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "http://github.com/a/b",
        "ftp://github.com/a/b",
        "github.com/a/b",
        "https://gitlab.com/a/b",
        "https://github.com.evil.com/a/b",
        "https://evil.com/github.com/a/b",
        "https://github.com@evil.com/a/b",
        "https://user:pw@github.com/a/b",
        "https://github.com:8443/a/b",
        "https://github.com/a/b?x=1",
        "https://github.com/a/b#frag",
        "https://github.com/a",
        "https://github.com/a/b/c",
        "https://github.com/a/b/tree",
        "https://github.com/a/b/tree/../x",
        "https://github.com/-bad/repo",
        "https://github.com/bad-/repo",
        "https://github.com/" + "a" * 40 + "/repo",
        "https://github.com/a/..",
        "https://github.com/a/b%2F..%2Fc",
        "https://github.com/a/b c",
        "https://github.com/a/b\n",
        "https://github.com/а/b",  # Cyrillic 'a'
        "https://github.com/a/" + "b" * 400,
    ],
)
def test_rejects_invalid_urls(url):
    with pytest.raises(InvalidRepositoryUrl) as exc:
        parse_github_url(url)
    assert exc.value.code == "invalid_github_url"


def test_non_string_rejected():
    with pytest.raises(InvalidRepositoryUrl):
        parse_github_url(None)  # type: ignore[arg-type]


def test_archive_url_uses_codeload_host():
    assert parse_github_url("https://github.com/o/r").archive_url == "https://codeload.github.com/o/r/zip/HEAD"
    assert parse_github_url("https://github.com/o/r/tree/dev").archive_url == "https://codeload.github.com/o/r/zip/dev"


@pytest.mark.parametrize(
    "url",
    ["https://codeload.github.com/x/y/zip/HEAD", "https://github.com/x/y/archive/HEAD.zip"],
)
def test_allowed_download_urls(url):
    assert is_allowed_download_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://codeload.github.com/x/y/zip/HEAD",
        "https://evil.com/x",
        "https://codeload.github.com.evil.com/x",
        "https://user@codeload.github.com/x",
        "https://codeload.github.com:8080/x",
        "https://raw.githubusercontent.com/x/y/main/a.py",
        "not a url",
        "",
    ],
)
def test_disallowed_download_urls(url):
    assert not is_allowed_download_url(url)
