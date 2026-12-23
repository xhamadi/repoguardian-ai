from __future__ import annotations

from repoguardian.scanner.ast_analyzer import AstAnalyzer
from repoguardian.scanner.bandit_analyzer import BanditAnalyzer
from repoguardian.scanner.base import Analyzer
from repoguardian.scanner.ruff_analyzer import RuffAnalyzer


def default_analyzers() -> list[Analyzer]:
    """Python is the only supported language. Add other languages here once
    their analyzers exist and are tested."""
    return [RuffAnalyzer(), BanditAnalyzer(), AstAnalyzer()]
