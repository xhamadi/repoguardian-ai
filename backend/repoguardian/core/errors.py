"""Domain errors. Each carries a stable machine-readable code and an HTTP status."""

from __future__ import annotations

from typing import Any


class RepoGuardianError(Exception):
    status_code = 400

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


class ArchiveRejected(RepoGuardianError):
    """The uploaded archive failed validation. Nothing was extracted."""

    status_code = 422


class InvalidRepositoryUrl(RepoGuardianError):
    status_code = 422


class NotFound(RepoGuardianError):
    status_code = 404


class ScanBusy(RepoGuardianError):
    status_code = 409


class Conflict(RepoGuardianError):
    status_code = 409


class InvalidRequest(RepoGuardianError):
    """The request was well-formed but its values are not acceptable."""

    status_code = 422


class PatchInvalid(RepoGuardianError):
    """A proposed change failed backend validation and was not stored."""

    status_code = 422


class UnsupportedMedia(RepoGuardianError):
    status_code = 415


class DownloadFailed(RepoGuardianError):
    """Fetching a remote archive failed or was refused. Nothing was imported."""

    status_code = 502


class FeatureNotImplemented(RepoGuardianError):
    status_code = 501


class AIUnavailable(RepoGuardianError):
    """The optional local AI is disabled, unreachable or misconfigured. Scanning is unaffected."""

    status_code = 503


class AIOutputInvalid(RepoGuardianError):
    """The model answered, but not in the required structure. Nothing was stored."""

    status_code = 502
