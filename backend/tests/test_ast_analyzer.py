from __future__ import annotations

from repoguardian.core.config import ScanLimits
from repoguardian.scanner.ast_analyzer import AstAnalyzer
from repoguardian.scanner.base import ScanContext
from repoguardian.scanner.files import iter_python_files
from tests.helpers import write_repo

LONG_FUNCTION = "def long_one():\n" + "    x = 1\n" * 110

MANY_ARGS = "class C:\n    def method(self, a, b, c, d, e, f, g, h):\n        return a\n"

DEEP = (
    "def deep(a):\n"
    "    if a:\n"
    "        for i in a:\n"
    "            while i:\n"
    "                try:\n"
    "                    with open(i) as f:\n"
    "                        pass\n"
    "                except Exception:\n"
    "                    pass\n"
)

ELIF_CHAIN = "def chain(x):\n    if x == 0:\n        return 0\n" + "".join(
    f"    elif x == {i}:\n        return {i}\n" for i in range(1, 9)
)

ASYNC_MANY = "async def go(a, b, c, d, e, f, g, h, *rest, **kw):\n    return a\n"

OK = "def add(a, b):\n    return a + b\n"


def run(tmp_path, files, **kwargs):
    root = write_repo(tmp_path / "repo", files)
    ctx = ScanContext(root=root, limits=ScanLimits(), python_files=iter_python_files(root))
    return AstAnalyzer(**kwargs).run(ctx)


def rules(out):
    return {(f.file_path, f.rule_id) for f in out.findings}


def test_flags_each_structural_issue(tmp_path):
    out = run(tmp_path, {"long.py": LONG_FUNCTION, "args.py": MANY_ARGS, "deep.py": DEEP, "ok.py": OK})
    assert rules(out) == {("long.py", "RG001"), ("args.py", "RG002"), ("deep.py", "RG003")}


def test_measurements_and_labelling(tmp_path):
    out = run(tmp_path, {"long.py": LONG_FUNCTION})
    f = out.findings[0]
    assert f.native == {"measured": 111, "threshold": 100}
    assert f.line == 1 and f.severity == "info"
    assert "heuristic" in f.severity_basis and "not a defect" in f.severity_basis


def test_self_and_cls_do_not_count_as_parameters(tmp_path):
    # 8 declared parameters including self -> 7 counted -> exactly at the threshold, not over it.
    src = "class C:\n    def m(self, a, b, c, d, e, f, g):\n        return a\n"
    assert run(tmp_path, {"c.py": src}).findings == []


def test_async_functions_and_variadics_count(tmp_path):
    out = run(tmp_path, {"a.py": ASYNC_MANY})
    assert rules(out) == {("a.py", "RG002")}
    assert out.findings[0].native["measured"] == 10


def test_elif_chain_is_not_deep_nesting(tmp_path):
    assert run(tmp_path, {"chain.py": ELIF_CHAIN}).findings == []


def test_nested_function_is_measured_on_its_own(tmp_path):
    src = "def outer():\n    def inner(a):\n" + "        if a:\n" * 0 + "        return a\n    return inner\n"
    assert run(tmp_path, {"n.py": src}).findings == []


def test_thresholds_are_configurable(tmp_path):
    out = run(tmp_path, {"ok.py": OK}, max_args=1)
    assert rules(out) == {("ok.py", "RG002")}


def test_syntax_errors_are_skipped_and_reported_in_detail(tmp_path):
    out = run(tmp_path, {"broken.py": "def (:\n", "ok.py": OK})
    assert out.result.status == "ok"
    assert out.findings == []
    assert "1 file(s) skipped" in out.result.detail


def test_always_available():
    info = AstAnalyzer().probe()
    assert info.available and info.version == "1"


def test_very_long_elif_chain_does_not_disable_the_analyzer(tmp_path):
    chain = "def f(x):\n    if x == 0:\n        return 0\n" + "".join(
        f"    elif x == {i}:\n        return {i}\n" for i in range(1, 3000)
    )
    out = run(tmp_path, {"a_chain.py": chain, "deep.py": DEEP, "args.py": MANY_ARGS})
    assert out.result.status == "ok"
    assert {("deep.py", "RG003"), ("args.py", "RG002")} <= rules(out)  # other files keep their findings


def test_nesting_depth_is_measured_exactly(tmp_path):
    out = run(tmp_path, {"deep.py": DEEP})
    assert out.findings[0].native["measured"] == 5


def test_reports_which_files_it_missed(tmp_path):
    out = run(tmp_path, {"broken.py": "def (:\n", "ok.py": OK})
    assert (out.result.files_analyzed, out.result.files_missed, out.result.missed_examples) == (1, 1, ["broken.py"])
