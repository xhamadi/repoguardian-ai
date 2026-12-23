from __future__ import annotations

import json

from repoguardian.cli import build_doctor_report, main
from repoguardian.core.config import Settings


def test_doctor_report_shape(tmp_path):
    report = build_doctor_report(Settings(data_dir=tmp_path))
    assert report["data_dir"] == str(tmp_path)
    assert {t["name"] for t in report["tools"]} == {"ruff", "bandit", "rg-ast"}
    assert all("available" in t for t in report["tools"])


def test_migrate_command_creates_database_and_is_repeatable(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("REPOGUARDIAN_DATA_DIR", str(tmp_path / "data"))
    assert main(["migrate"]) == 0
    assert "[1, 2, 3]" in capsys.readouterr().out
    assert (tmp_path / "data" / "repoguardian.sqlite3").is_file()
    assert main(["migrate"]) == 0
    assert "already up to date" in capsys.readouterr().out


def test_doctor_command_prints_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("REPOGUARDIAN_DATA_DIR", str(tmp_path / "data"))
    assert main(["doctor"]) == 0
    assert json.loads(capsys.readouterr().out)["version"]
