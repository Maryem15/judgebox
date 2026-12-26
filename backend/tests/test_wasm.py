"""The WebAssembly sandbox (RUNNER=wasm): every verdict, what programs cannot reach, and the
whole problem pack. Skipped when the toolchain isn't installed (see DEPLOY-FREE.md)."""

import os
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("wasmtime")
pytest.importorskip("ziglang")

from app.config import settings  # noqa: E402
from app.judge.grader import grade, run_once  # noqa: E402
from app.judge.verdicts import Verdict  # noqa: E402

if not (Path(settings.wasm_python_home) / "bin" / "python.wasm").exists():
    pytest.skip("CPython for WebAssembly is not installed", allow_module_level=True)

from app.judge.wasm import WasmRunner, check_source  # noqa: E402

SUM_TESTS = [("1 2\n", "3\n"), ("2000000000 2000000000\n", "4000000000\n")]


@pytest.fixture(scope="module")
def runner():
    return WasmRunner.from_settings()


@pytest.fixture(scope="module")
def work_dir():
    # The compiler runs as "nobody", so every folder on the way to the box must be enterable.
    path = tempfile.mkdtemp(prefix="judgebox-wasm-test-")
    os.chmod(path, 0o755)
    return path


def judge(runner, work_dir, language, source, tests=SUM_TESTS, time_limit_ms=1000, memory_limit_mb=256):
    return grade(runner, language, source, tests, time_limit_ms, memory_limit_mb, work_dir)


CASES = {
    "cpp accepted": ("cpp", "#include <bits/stdc++.h>\nusing namespace std;\n"
                     "int main(){ long long a,b; cin>>a>>b; cout<<a+b<<endl; }", Verdict.ACCEPTED),
    "c accepted": ("c", "#include <stdio.h>\n#include <math.h>\nint main(void){ long long a,b;\n"
                   "if(scanf(\"%lld %lld\",&a,&b)!=2) return 1; printf(\"%lld\\n\",(long long)llround((double)a+b)); return 0; }",
                   Verdict.ACCEPTED),
    "python accepted": ("python", "a, b = map(int, input().split())\nprint(a + b)\n", Verdict.ACCEPTED),
    "cpp int overflow": ("cpp", "#include <iostream>\nint main(){ int a,b; std::cin>>a>>b; std::cout<<a+b<<'\\n'; }",
                         Verdict.WRONG_ANSWER),
    "cpp endless loop": ("cpp", "int main(){ volatile unsigned x = 0; for(;;) x++; }", Verdict.TIME_LIMIT),
    "python endless loop": ("python", "while True:\n    pass\n", Verdict.TIME_LIMIT),
    "cpp huge new": ("cpp", "#include <cstring>\n#include <cstdio>\nint main(){ size_t n = size_t(1) << 30;\n"
                     "char* volatile p = new char[n]; std::memset(p, 1, n); printf(\"%d\\n\", p[7]); }", Verdict.MEMORY_LIMIT),
    "cpp growing vector": ("cpp", "#include <vector>\nint main(){ std::vector<long long> v; for(;;) v.push_back(1); }",
                           Verdict.MEMORY_LIMIT),
    "cpp huge global array": ("cpp", "#include <cstdio>\nint big[300000000];\nint main(){ big[5] = 1; printf(\"%d\\n\", big[5]); }",
                              Verdict.MEMORY_LIMIT),
    "python huge list": ("python", "x = []\nwhile True:\n    x.append(bytearray(10**6))\n", Verdict.MEMORY_LIMIT),
    "cpp division by zero": ("cpp", "#include <cstdio>\nint main(){ volatile int z = 0; printf(\"%d\\n\", 5 / z); }",
                             Verdict.RUNTIME_ERROR),
    "cpp failed assert": ("cpp", "#include <cassert>\nint main(){ assert(1 == 2); }", Verdict.RUNTIME_ERROR),
    "cpp exception": ("cpp", "#include <stdexcept>\nint main(){ throw std::runtime_error(\"boom\"); }", Verdict.RUNTIME_ERROR),
    "python exception": ("python", "print(1 / 0)\n", Verdict.RUNTIME_ERROR),
    "cpp endless printing": ("cpp", "#include <cstdio>\nint main(){ for(;;) puts(\"spam spam spam spam spam spam\"); }",
                             Verdict.OUTPUT_LIMIT),
    "python endless printing": ("python", "import sys\nwhile True:\n    sys.stdout.write('x' * 100000)\n", Verdict.OUTPUT_LIMIT),
    "cpp syntax error": ("cpp", "int main(){ return x; }", Verdict.COMPILE_ERROR),
    "python syntax error": ("python", "def f(:\n    pass\n", Verdict.COMPILE_ERROR),
}


@pytest.mark.parametrize("name", list(CASES))
def test_verdicts(runner, work_dir, name):
    language, source, expected = CASES[name]
    result = judge(runner, work_dir, language, source)
    assert result.verdict is expected, (result.verdict, result.message)


def test_exceptions_explain_themselves(runner, work_dir):
    result = judge(runner, work_dir, "cpp", CASES["cpp exception"][1])
    assert "exceptions are not supported" in result.message


def test_compile_errors_name_the_line(runner, work_dir):
    result = judge(runner, work_dir, "cpp", "int main(){ return x; }")
    assert "main.cpp:1" in result.message and "undeclared identifier" in result.message


@pytest.mark.parametrize("source", [
    '#include "/etc/passwd"\nint main(){}',
    "#include </proc/self/environ>\nint main(){}",
    "#include <../../etc/passwd>\nint main(){}",
    "#define F \"/etc/passwd\"\n#include F\nint main(){}",
    "%:include \"/etc/passwd\"\nint main(){}",
    "#inc\\\nlude \"/etc/passwd\"\nint main(){}",
    "const char d[] = {\n#embed \"/etc/passwd\"\n};\nint main(){}",
    "#if __has_include(\"/etc/shadow\")\n#endif\nint main(){}",
    'asm(".incbin \\"/etc/passwd\\"");\nint main(){}',
])
def test_sources_cannot_pull_in_files(runner, work_dir, source):
    assert check_source(source) is not None
    assert judge(runner, work_dir, "cpp", source).verdict is Verdict.COMPILE_ERROR


def test_standard_headers_are_fine():
    assert check_source("#include <bits/stdc++.h>\n#include <vector>  // note\n#include<cstdio>\nint main(){}") is None


@pytest.mark.parametrize("source, message", [
    ("print(open('/etc/passwd').read())", "No such file"),
    ("import socket\nsocket.create_connection(('example.com', 80))", "Error"),
    ("import time\ntime.sleep(100)", "Not supported"),
    ("import threading\nt = threading.Thread(target=print)\nt.start()", "can't start new thread"),
    ("import subprocess\nsubprocess.run(['ls'])", "Error"),
])
def test_python_cannot_leave_the_sandbox(runner, work_dir, source, message):
    result = judge(runner, work_dir, "python", source)
    assert result.verdict is Verdict.RUNTIME_ERROR
    assert message.lower() in result.message.lower()


def test_cpp_cannot_read_files(runner, work_dir):
    source = '#include <cstdio>\nint main(){ FILE* f = fopen("/etc/passwd", "r"); puts(f ? "opened" : "refused"); }'
    outcome = run_once(runner, "cpp", source, "", 1000, 256, work_dir)
    assert outcome.output.strip() == "refused"


def test_the_same_program_always_takes_the_same_time(runner, work_dir):
    source = "s = 0\nfor i in range(200000):\n    s += i * i\nprint(s)\n"
    first = run_once(runner, "python", source, "", 2000, 256, work_dir)
    second = run_once(runner, "python", source, "", 2000, 256, work_dir)
    assert first.verdict == second.verdict == "OK"
    assert first.time_ms == second.time_ms > 0


def test_run_button(runner, work_dir):
    outcome = run_once(runner, "cpp", "#include <iostream>\n#include <string>\nint main(){ std::string s; std::cin >> s;"
                       " std::cout << std::string(s.rbegin(), s.rend()) << '\\n'; }", "hello\n", 1000, 256, work_dir)
    assert (outcome.verdict, outcome.output) == ("OK", "olleh\n")


@pytest.mark.skipif(os.geteuid() != 0, reason="dropping privileges needs root")
def test_compiler_runs_as_nobody(runner, work_dir):
    source = "#include <cstdio>\nint main(){ puts(\"hi\"); }"
    from app.judge.grader import make_box

    with make_box(work_dir) as box:
        (box / "main.cpp").write_text(source)
        assert runner.compile(box, "cpp")["ok"]
        assert (box / "main.wasm").stat().st_uid == 65534


@pytest.mark.skipif(os.geteuid() != 0, reason="dropping privileges needs root")
def test_hosts_that_forbid_switching_users_still_compile(work_dir, monkeypatch):
    def refuse(_uid):
        raise PermissionError("not allowed here")

    monkeypatch.setattr(os, "setuid", refuse)  # also applies in the forked compiler
    fresh = WasmRunner.from_settings()
    result = judge(fresh, work_dir, "cpp", CASES["cpp accepted"][1])
    assert result.verdict is Verdict.ACCEPTED
    assert fresh._can_drop_privileges is False
    blocked = judge(fresh, work_dir, "cpp", '#include "/etc/passwd"\nint main(){}')
    assert blocked.verdict is Verdict.COMPILE_ERROR  # the source checks still apply


# ---------- the whole problem pack, same expectations as test_pack.py ----------

from tests.test_pack import RECURSIVE_ISLANDS, SLOW, SOLUTIONS, problem  # noqa: E402


def judge_pack(runner, work_dir, slug, language, source):
    p = problem(slug)
    tests = [(t["input"], t["expected"]) for t in p["tests"]]
    return grade(runner, language, source, tests, p["time_limit_ms"], 256, work_dir, p.get("checker", "exact"))


@pytest.mark.parametrize("slug", list(SOLUTIONS))
@pytest.mark.parametrize("language", ["cpp", "python"])
def test_pack_reference_solutions(runner, work_dir, slug, language):
    result = judge_pack(runner, work_dir, slug, language, SOLUTIONS[slug][language])
    assert result.verdict is Verdict.ACCEPTED, (result.verdict, result.failed_test, result.message)


@pytest.mark.parametrize("slug", list(SLOW))
def test_pack_slow_solutions_time_out(runner, work_dir, slug):
    result = judge_pack(runner, work_dir, slug, "cpp", SLOW[slug])
    assert result.verdict is Verdict.TIME_LIMIT
    assert result.failed_test > 2


def test_pack_deep_recursion_overflows_like_native(runner, work_dir):
    result = judge_pack(runner, work_dir, "count-islands", "cpp", RECURSIVE_ISLANDS)
    assert result.verdict is Verdict.RUNTIME_ERROR
    assert result.failed_test == 5
    assert "stack overflow" in result.message
