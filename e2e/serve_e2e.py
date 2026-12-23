"""Starts RepoGuardian for browser end-to-end tests on a throw-away data directory.

With --ai it also starts the test-only StubOllama (NOT a real model) so the AI screens can be exercised.
Without --ai, Ollama is pointed at a closed port and Bandit is treated as not installed, to exercise both messages.
Usage: python e2e/serve_e2e.py --port 8801 --workdir <dir> [--ai]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))

from helpers import FIXTURE_REPO, make_zip  # noqa: E402
from stub_ollama import StubOllama  # noqa: E402

FIXED_APP = FIXTURE_REPO["app.py"].replace("undefined_name + x", "x")


def reply(body: dict) -> str:
    props = body["format"].get("properties", {}) if isinstance(body.get("format"), dict) else {}
    if "potential_impact" in props:
        time.sleep(4)  # long enough to see the progress text
        return json.dumps({"explanation": "The name is never defined, so calling f raises NameError.", "potential_impact": "Runtime crash when f is called.", "suggested_remediation": "Define the name or remove the reference.", "confidence_limitations": "Stub model output for testing."})
    if "replacement_code" in props:
        return json.dumps({"replacement_code": FIXED_APP, "explanation": "Remove the undefined reference.", "assumptions": ["x is the intended return value"], "risks": ["Behaviour changes"], "suggested_validation": ["Run the test suite"]})
    if "test_code" in props:
        return json.dumps({"test_code": "def test_f_returns_x():\n    from app import f\n    assert f(2) == 2\n", "categories": ["normal"], "edge_cases": ["x is None"], "assumptions": ["app is importable"]})
    return json.dumps({"answer": "Stub answer: undefined names raise NameError at runtime.", "confidence_limitations": "Stub model output for testing."})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--ai", action="store_true")
    args = ap.parse_args()
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    repo = dict(FIXTURE_REPO)
    # Hostile text inside a comment: the UI must show it as text and never run it.
    repo["xss.py"] = 'import json  # <img src=x onerror="window.__xss=1"><script>window.__xss=1</script>\n'
    repo["shell.py"] = "import subprocess\n\n\ndef run(command, a, b, c, d, e, f, g):\n    return subprocess.call(command, shell=True)\n"  # for Bandit and the built-in checks
    make_zip(work / "fixture.zip", repo)
    os.environ["REPOGUARDIAN_DATA_DIR"] = str(work / "data")

    stub = StubOllama(models=("qwen2.5-coder:1.5b", "other-model:latest"), reply=reply).__enter__() if args.ai else None
    os.environ["REPOGUARDIAN_OLLAMA_URL"] = stub.url if stub else "http://127.0.0.1:9"
    if not args.ai:
        from repoguardian.scanner.bandit_analyzer import BanditAnalyzer

        BanditAnalyzer._resolve = staticmethod(lambda command: None)
    try:
        import uvicorn

        uvicorn.run("repoguardian.api.main:create_app", factory=True, host="127.0.0.1", port=args.port, log_level="warning")
    finally:
        if stub:
            stub.__exit__(None, None, None)


if __name__ == "__main__":
    main()
