"""Trusted application configuration.

Nothing in this module is ever read from an imported repository. Limits are
deliberately conservative so the app stays usable on an 8 GB machine.
"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field


class ImportLimits(BaseModel):
    """Bounds applied to every archive before and during extraction."""

    max_archive_bytes: int = 50 * 1024 * 1024  # compressed upload size
    max_expanded_bytes: int = 200 * 1024 * 1024  # total bytes actually written
    max_file_bytes: int = 5 * 1024 * 1024  # larger single files are skipped
    max_entries: int = 50_000  # all archive entries, including skipped ones
    max_files: int = 10_000  # files actually extracted
    max_depth: int = 20
    max_name_length: int = 1024
    # Per-entry expanded/compressed ratio, only enforced above the floor so tiny
    # files (which compress oddly) are not flagged.
    max_ratio: float = 100.0
    ratio_floor_bytes: int = 1024 * 1024


class ScanLimits(BaseModel):
    tool_timeout_s: float = 120.0
    max_tool_output_bytes: int = 32 * 1024 * 1024
    max_findings: int = 5000
    max_ast_file_bytes: int = 1024 * 1024
    max_concurrent_scans: int = 1
    # Imported code can silence scanners with inline suppression comments
    # (noqa for Ruff, nosec for Bandit). For a review tool that is
    # repository-controlled suppression, so it is ignored by default.
    ignore_inline_suppressions: bool = True


class AISettings(BaseModel):
    """Optional local AI (Ollama). Nothing is loaded at startup; the model is only
    contacted when a user asks for an AI action, and scanning never depends on it."""

    enabled: bool = True
    base_url: str = "http://127.0.0.1:11434"
    model: str = Field(default="qwen2.5-coder:1.5b", pattern=r"^[A-Za-z0-9._:/-]{1,100}$")
    # A 4.7 GB model needed 218 s for one answer on a 12 GB laptop without a GPU, plus time to load.
    timeout_s: float = Field(default=600.0, gt=0, le=1800)
    num_ctx: int = Field(default=4096, ge=512, le=32768)
    max_context_chars: int = Field(default=6000, ge=500, le=50_000)
    max_response_bytes: int = 1024 * 1024
    # Source code only goes to loopback, and never to an Ollama cloud model, unless this is set deliberately.
    allow_remote: bool = False


class UserSettings(BaseModel):
    """The settings a person may change at runtime. Limits, hosts and paths are deliberately NOT here:
    the Ollama address in particular is only settable by environment variable, so a web request can
    never redirect source code to another host."""

    ai_enabled: bool = True
    ai_model: str = Field(default="qwen2.5-coder:1.5b", pattern=r"^[A-Za-z0-9._:/-]{1,100}$")
    ai_timeout_s: float = Field(default=600.0, gt=0, le=1800)
    ai_num_ctx: int = Field(default=4096, ge=512, le=32768)
    ai_max_context_chars: int = Field(default=6000, ge=500, le=50_000)
    scan_tool_timeout_s: float = Field(default=120.0, ge=5, le=1800)
    default_repository_id: str | None = Field(default=None, max_length=64)


class Settings(BaseModel):
    data_dir: Path
    frontend_origin: str | None = None  # extra origin allowed by CORS; the bundled UI needs none
    import_limits: ImportLimits = Field(default_factory=ImportLimits)
    scan_limits: ScanLimits = Field(default_factory=ScanLimits)
    ai: AISettings = Field(default_factory=AISettings)
    frontend_dir: Path | None = None  # static UI served by the backend; None disables it

    @property
    def db_path(self) -> Path:
        return self.data_dir / "repoguardian.sqlite3"

    @property
    def repos_dir(self) -> Path:
        return self.data_dir / "repos"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @classmethod
    def from_env(cls) -> Settings:
        data_dir = Path(os.environ.get("REPOGUARDIAN_DATA_DIR", "data")).expanduser().resolve()
        origin = os.environ.get("REPOGUARDIAN_FRONTEND_ORIGIN") or None
        ai = AISettings(
            enabled=os.environ.get("REPOGUARDIAN_AI_ENABLED", "1").lower() not in ("0", "false", "no", "off"),
            base_url=os.environ.get("REPOGUARDIAN_OLLAMA_URL", AISettings().base_url),
            model=os.environ.get("REPOGUARDIAN_OLLAMA_MODEL", AISettings().model),
        )
        default_ui = Path(__file__).resolve().parents[3] / "frontend"  # <project>/frontend
        ui = Path(os.environ.get("REPOGUARDIAN_FRONTEND_DIR", default_ui)).expanduser()
        return cls(
            data_dir=data_dir, frontend_origin=origin, ai=ai, frontend_dir=ui if ui.is_dir() else None
        )

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.repos_dir, self.tmp_dir):
            path.mkdir(parents=True, exist_ok=True)
