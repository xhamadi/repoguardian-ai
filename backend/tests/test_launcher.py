import socket

from repoguardian import launcher


def test_source_runs_leave_the_environment_alone(tmp_path):
    env = {"PATH": "/usr/bin"}
    launcher.configure_environment(frozen=False, bundle=tmp_path, environ=env)
    assert env == {"PATH": "/usr/bin"}


def test_frozen_runs_use_bundled_ui_tools_and_a_per_user_data_dir(tmp_path):
    (tmp_path / "bin").mkdir()
    env = {"PATH": "/usr/bin", "LOCALAPPDATA": str(tmp_path / "local")}
    launcher.configure_environment(frozen=True, bundle=tmp_path, environ=env)
    assert env["REPOGUARDIAN_FRONTEND_DIR"] == str(tmp_path / "frontend")
    assert env["PATH"].startswith(str(tmp_path / "bin"))
    assert env["REPOGUARDIAN_DATA_DIR"] == str(tmp_path / "local" / "RepoGuardianAI" / "data")


def test_frozen_runs_respect_user_overrides(tmp_path):
    env = {"REPOGUARDIAN_DATA_DIR": "D:/mine", "REPOGUARDIAN_FRONTEND_DIR": "X:/ui"}
    launcher.configure_environment(frozen=True, bundle=tmp_path, environ=env)
    assert env["REPOGUARDIAN_DATA_DIR"] == "D:/mine"
    assert env["REPOGUARDIAN_FRONTEND_DIR"] == "X:/ui"


def test_choose_port_skips_a_busy_port():
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        kind, port = launcher.choose_port(taken)
    assert kind == "new"
    assert port != taken


def test_probe_is_false_when_nothing_listens():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    assert launcher.probe(free, timeout=0.2) is False
