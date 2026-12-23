"""Runs the real scan and "Explain with AI" path on the evaluation cases with a local Ollama model.

Usage: python evaluation/run_ai_eval.py --model llama3:latest
Writes evaluation/results/<model>.json after every case, so an interrupted run can be continued. Grading is manual.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "backend"), str(HERE)]

from cases import CASES  # noqa: E402
from repoguardian.core.config import AISettings, Settings  # noqa: E402
from repoguardian.core.errors import RepoGuardianError  # noqa: E402
from repoguardian.services import RepoGuardianService  # noqa: E402
from repoguardian.storage.store import Store  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--check", action="store_true", help="only check that the scanners report every expected finding")
    args = ap.parse_args()
    out = HERE / "results" / (re.sub(r"[^A-Za-z0-9.-]", "-", args.model) + ".json")
    done = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        settings = Settings(data_dir=Path(tmp) / "data", ai=AISettings(model=args.model))
        settings.ensure_dirs()
        store = Store(settings.db_path)
        store.migrate()
        service = RepoGuardianService(settings, store)
        archive = Path(tmp) / "cases.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for case in CASES:
                zf.writestr(f"{case['id'].replace('-', '_')}.py", case["code"])
        scan = service.run_scan(service.import_zip(archive)["id"])
        findings = {}
        for page in range(1, 10):
            for f in service.list_findings(scan["id"], page=page)["items"]:
                findings.setdefault((f["file_path"], f["rule_id"]), f["id"])
        ids = {c["id"]: findings.get((c["id"].replace("-", "_") + ".py", c["rule"])) for c in CASES}
        print("not reported by the scanners:", [k for k, v in ids.items() if v is None])
        if args.check:
            return
        for case in CASES:
            if case["id"] in done:
                continue
            began = time.monotonic()
            try:
                answer = {"ok": True, **service.review.explain(ids[case["id"]])["explanation"]}
            except RepoGuardianError as exc:
                answer = {"ok": False, "error": exc.code}
            done[case["id"]] = {"seconds": round(time.monotonic() - began), "answer": answer}
            out.write_text(json.dumps(done, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(case["id"], done[case["id"]]["seconds"], "s", answer["ok"], flush=True)


if __name__ == "__main__":
    main()
