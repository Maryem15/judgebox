import math
from enum import Enum


class Verdict(str, Enum):
    ACCEPTED = "Accepted"
    WRONG_ANSWER = "Wrong Answer"
    TIME_LIMIT = "Time Limit Exceeded"
    MEMORY_LIMIT = "Memory Limit Exceeded"
    OUTPUT_LIMIT = "Output Limit Exceeded"
    RUNTIME_ERROR = "Runtime Error"
    COMPILE_ERROR = "Compile Error"
    INTERNAL_ERROR = "Internal Error"


FLOAT_TOLERANCE = 1e-6


def normalize(text: str) -> list[str]:
    """Ignore Windows line endings, trailing spaces on each line, and trailing blank lines."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def exact_match(actual: str, expected: str) -> bool:
    return normalize(actual) == normalize(expected)


def float_match(actual: str, expected: str) -> bool:
    """Compare word by word. Numbers may differ by 1e-6 (absolute, or relative for big numbers);
    anything that isn't a number must match exactly."""
    got, want = actual.split(), expected.split()
    if len(got) != len(want):
        return False
    for g, w in zip(got, want):
        if g == w:
            continue
        try:
            gf, wf = float(g), float(w)
        except ValueError:
            return False
        if math.isnan(gf) or math.isnan(wf) or abs(gf - wf) > FLOAT_TOLERANCE * max(1.0, abs(wf)):
            return False
    return True


CHECKERS = {"exact": exact_match, "float": float_match}


def outputs_match(actual: str, expected: str, checker: str = "exact") -> bool:
    return CHECKERS[checker](actual, expected)
