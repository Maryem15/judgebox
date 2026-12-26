"""Every verdict path, using real C++ and Python programs."""

import pytest

from app.judge.grader import grade
from app.judge.runner import LocalRunner
from app.judge.verdicts import Verdict, outputs_match

RUNNER = LocalRunner()
SUM_TESTS = [("1 2\n", "3\n"), ("2000000000 2000000000\n", "4000000000\n")]

CPP_SUM_OK = """
#include <iostream>
int main() { long long a, b; std::cin >> a >> b; std::cout << a + b << "\\n"; }
"""
CPP_SUM_OVERFLOW = """
#include <iostream>
int main() { int a, b; std::cin >> a >> b; std::cout << a + b << "\\n"; }
"""
PY_SUM_OK = "a, b = map(int, input().split())\nprint(a + b)\n"


def judge(language, source, tests=SUM_TESTS, time_limit_ms=1000, memory_limit_mb=256, tmp_path=None):
    return grade(RUNNER, language, source, tests, time_limit_ms, memory_limit_mb, str(tmp_path))


def test_cpp_accepted(tmp_path):
    result = judge("cpp", CPP_SUM_OK, tmp_path=tmp_path)
    assert result.verdict is Verdict.ACCEPTED
    assert result.failed_test is None


def test_cpp_int_overflow_is_wrong_answer_on_test_2(tmp_path):
    result = judge("cpp", CPP_SUM_OVERFLOW, tmp_path=tmp_path)
    assert result.verdict is Verdict.WRONG_ANSWER
    assert result.failed_test == 2


def test_python_accepted(tmp_path):
    assert judge("python", PY_SUM_OK, tmp_path=tmp_path).verdict is Verdict.ACCEPTED


def test_trailing_whitespace_is_ignored(tmp_path):
    source = "a, b = map(int, input().split())\nprint(a + b, '   ')\nprint()\n"
    assert judge("python", source, tmp_path=tmp_path).verdict is Verdict.ACCEPTED


def test_cpp_compile_error(tmp_path):
    result = judge("cpp", "int main( { return 0 }", tmp_path=tmp_path)
    assert result.verdict is Verdict.COMPILE_ERROR
    assert "error" in result.message


def test_python_syntax_error_is_compile_error(tmp_path):
    assert judge("python", "print('hi'\n", tmp_path=tmp_path).verdict is Verdict.COMPILE_ERROR


def test_infinite_loop_is_time_limit(tmp_path):
    result = judge("cpp", "int main() { volatile long x = 0; while (true) x++; }", tmp_path=tmp_path)
    assert result.verdict is Verdict.TIME_LIMIT
    assert result.failed_test == 1


def test_sleeping_forever_is_time_limit(tmp_path):
    # Uses no CPU at all, so only the wall-clock timer can catch it.
    result = judge("python", "import time\ntime.sleep(60)\n", time_limit_ms=500, tmp_path=tmp_path)
    assert result.verdict is Verdict.TIME_LIMIT


def test_crash_is_runtime_error(tmp_path):
    result = judge("python", "x = [1]\nprint(x[5])\n", tmp_path=tmp_path)
    assert result.verdict is Verdict.RUNTIME_ERROR
    assert "IndexError" in result.message


def test_segfault_is_runtime_error(tmp_path):
    source = "int main() { int *p = nullptr; *p = 1; return 0; }"
    assert judge("cpp", source, tmp_path=tmp_path).verdict is Verdict.RUNTIME_ERROR


def test_python_memory_hog_is_memory_limit(tmp_path):
    result = judge("python", "x = bytearray(1 << 30)\n", memory_limit_mb=64, tmp_path=tmp_path)
    assert result.verdict is Verdict.MEMORY_LIMIT


def test_cpp_memory_hog_is_memory_limit(tmp_path):
    # The size depends on the input and the pointer is volatile, so the compiler can't
    # optimise the allocation away (g++ 15 removes a 1 GB vector it can prove is unused).
    source = """
#include <cstring>
#include <iostream>
int main() {
    long long a, b; std::cin >> a >> b;
    size_t n = (size_t(1) << 30) + size_t(a & 1);
    char* volatile p = new char[n];
    std::memset(p, 1, n);
    std::cout << int(p[n - 1]) + a + b << "\\n";
}
"""
    result = judge("cpp", source, memory_limit_mb=64, tmp_path=tmp_path)
    assert result.verdict is Verdict.MEMORY_LIMIT


def test_endless_printing_is_output_limit(tmp_path):
    result = judge("python", "while True:\n    print('x' * 1000)\n", tmp_path=tmp_path)
    assert result.verdict is Verdict.OUTPUT_LIMIT


def test_time_and_memory_are_measured(tmp_path):
    result = judge("cpp", CPP_SUM_OK, tmp_path=tmp_path)
    assert 0 <= result.time_ms < 1000
    assert result.memory_kb > 0


def test_memory_is_not_inflated_by_a_big_judge_process(tmp_path):
    """Regression: peak memory used to include the memory of the process that started
    the program, so a large API or worker turned correct answers into Memory Limit Exceeded."""
    ballast = bytearray(200 * 1024 * 1024)  # make this test process big
    ballast[::4096] = b"x" * len(ballast[::4096])  # touch the pages so they count as used
    result = judge("python", PY_SUM_OK, memory_limit_mb=64, tmp_path=tmp_path)
    del ballast
    assert result.verdict is Verdict.ACCEPTED
    assert result.memory_kb < 40 * 1024


def test_box_folder_is_cleaned_up(tmp_path):
    judge("python", PY_SUM_OK, tmp_path=tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("actual", "expected", "same"),
    [
        ("3\n", "3", True),
        ("3  \r\n\n\n", "3\n", True),
        ("1 2\n3\n", "1 2\n3", True),
        ("1  2\n", "1 2\n", False),  # spaces inside a line still matter
        ("", "0\n", False),
    ],
)
def test_outputs_match(actual, expected, same):
    assert outputs_match(actual, expected) is same
