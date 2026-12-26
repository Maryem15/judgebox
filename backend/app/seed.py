"""Starter problems. Big tests are generated from a fixed random seed and solved by a
reference solution, so expected outputs are always correct and identical on every machine.

Add a problem: write one function that returns a dict like the ones below, then add it
to PROBLEMS. Run `python -m app.seed` to load new problems into an existing database.
(Admins can also add problems from the browser, on the Admin page.)
"""

from __future__ import annotations

import random
from collections import deque
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Contest, ContestProblem, Problem, TestCase, utcnow
from .problem_pack import PACK, PRACTICE_CONTEST


def _case(test_input: str, expected: str, sample: bool = False) -> dict:
    return {"input": test_input, "expected": expected, "sample": sample}


# ---------- reference solutions (used only to build expected outputs) ----------

def _max_subarray(values: list[int]) -> int:
    best = current = values[0]
    for v in values[1:]:
        current = max(v, current + v)
        best = max(best, current)
    return best


def _balanced(s: str) -> bool:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    for ch in s:
        if ch in "([{":
            stack.append(ch)
        elif not stack or stack.pop() != pairs[ch]:
            return False
    return not stack


def _grid_steps(grid: list[str]) -> int:
    rows, cols = len(grid), len(grid[0])
    start = next((r, c) for r in range(rows) for c in range(cols) if grid[r][c] == "S")
    dist = {start: 0}
    q = deque([start])
    while q:
        r, c = q.popleft()
        if grid[r][c] == "E":
            return dist[(r, c)]
        for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] != "#" and (nr, nc) not in dist:
                dist[(nr, nc)] = dist[(r, c)] + 1
                q.append((nr, nc))
    return -1


# ---------- problems ----------

def a_plus_b() -> dict:
    return {
        "slug": "a-plus-b",
        "title": "A + B",
        "time_limit_ms": 1000,
        "statement": (
            "Read two integers a and b and print a + b.\n\n"
            "Input: one line with a and b (-2·10^9 ≤ a, b ≤ 2·10^9).\n"
            "Output: one line with their sum."
        ),
        "tests": [
            _case("1 2\n", "3\n", sample=True),
            _case("-5 5\n", "0\n", sample=True),
            _case("0 0\n", "0\n"),
            _case("123456789 987654321\n", "1111111110\n"),
            _case("2000000000 2000000000\n", "4000000000\n"),
            _case("-2000000000 -2000000000\n", "-4000000000\n"),
        ],
    }


def reverse_words() -> dict:
    rng = random.Random(2)
    words = ["".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(rng.randint(1, 8)))
             for _ in range(100_000)]
    return {
        "slug": "reverse-words",
        "title": "Reverse the words",
        "time_limit_ms": 1000,
        "statement": (
            "Print the words of a sentence in reverse order.\n\n"
            "Input: one line with 1 to 10^5 lowercase words separated by single spaces.\n"
            "Output: the same words in reverse order, separated by single spaces."
        ),
        "tests": [
            _case("hello world\n", "world hello\n", sample=True),
            _case("one two three\n", "three two one\n", sample=True),
            _case("a\n", "a\n"),
            _case(" ".join(words) + "\n", " ".join(reversed(words)) + "\n"),
        ],
    }


def max_subarray() -> dict:
    rng = random.Random(3)
    n = 200_000
    mixed = [rng.randint(-10**9, 10**9) for _ in range(n)]
    big = [10**9] * n

    def as_input(values: list[int]) -> str:
        return f"{len(values)}\n{' '.join(map(str, values))}\n"

    return {
        "slug": "max-subarray",
        "title": "Best stretch",
        "time_limit_ms": 1000,
        "statement": (
            "Find the largest possible sum of a non-empty block of consecutive numbers.\n\n"
            "Input: n (1 ≤ n ≤ 2·10^5), then n integers a_i (|a_i| ≤ 10^9).\n"
            "Output: the largest sum.\n\n"
            "Hint: an O(n²) solution is too slow for the biggest tests."
        ),
        "tests": [
            _case("9\n-2 1 -3 4 -1 2 1 -5 4\n", "6\n", sample=True),
            _case("3\n-5 -2 -9\n", "-2\n", sample=True),
            _case("1\n7\n", "7\n"),
            _case(as_input(mixed), f"{_max_subarray(mixed)}\n"),
            _case(as_input(big), f"{_max_subarray(big)}\n"),
        ],
    }


def count_primes() -> dict:
    return {
        "slug": "count-primes",
        "title": "Count the primes",
        "time_limit_ms": 2000,
        "statement": (
            "Count the prime numbers less than or equal to N.\n\n"
            "Input: one integer N (1 ≤ N ≤ 10^7).\n"
            "Output: how many primes are ≤ N.\n\n"
            "Hint: checking every number one by one is too slow for N = 10^7."
        ),
        "tests": [
            _case("10\n", "4\n", sample=True),
            _case("1\n", "0\n", sample=True),
            _case("2\n", "1\n"),
            _case("100\n", "25\n"),
            _case("1000000\n", "78498\n"),
            _case("10000000\n", "664579\n"),
        ],
    }


def balanced_brackets() -> dict:
    rng = random.Random(5)
    lines = []
    for _ in range(2000):
        if rng.random() < 0.5:  # build a balanced string, then maybe break it
            s: list[str] = []
            stack: list[str] = []
            for _ in range(rng.randint(1, 200)):
                if stack and rng.random() < 0.5:
                    s.append({"(": ")", "[": "]", "{": "}"}[stack.pop()])
                else:
                    ch = rng.choice("([{")
                    stack.append(ch)
                    s.append(ch)
            s.extend({"(": ")", "[": "]", "{": "}"}[c] for c in reversed(stack))
            if rng.random() < 0.3:
                i = rng.randrange(len(s))
                s[i] = rng.choice("()[]{}")
            lines.append("".join(s))
        else:
            lines.append("".join(rng.choice("()[]{}") for _ in range(rng.randint(1, 200))))
    big_input = f"{len(lines)}\n" + "\n".join(lines) + "\n"
    big_output = "\n".join("YES" if _balanced(s) else "NO" for s in lines) + "\n"
    return {
        "slug": "balanced-brackets",
        "title": "Balanced brackets",
        "time_limit_ms": 1000,
        "statement": (
            "For each string of brackets, say whether it is balanced.\n\n"
            "Input: T (1 ≤ T ≤ 10^4), then T lines, each a string of the characters ()[]{} "
            "of length 1 to 10^4.\n"
            "Output: for each string, YES if it is balanced, otherwise NO."
        ),
        "tests": [
            _case("3\n()[]{}\n([)]\n{[()]}\n", "YES\nNO\nYES\n", sample=True),
            _case("1\n(\n", "NO\n"),
            _case("2\n)(\n]\n", "NO\nNO\n"),
            _case(big_input, big_output),
        ],
    }


def grid_path() -> dict:
    rng = random.Random(6)

    def random_grid(rows: int, cols: int, wall_chance: float) -> list[str]:
        cells = [["#" if rng.random() < wall_chance else "." for _ in range(cols)] for _ in range(rows)]
        cells[0][0], cells[rows - 1][cols - 1] = "S", "E"
        return ["".join(row) for row in cells]

    def as_input(grid: list[str]) -> str:
        return f"{len(grid)} {len(grid[0])}\n" + "\n".join(grid) + "\n"

    big_open = random_grid(500, 500, 0.25)
    big_walls = random_grid(500, 500, 0.4)
    return {
        "slug": "grid-path",
        "title": "Shortest path in a grid",
        "time_limit_ms": 2000,
        "statement": (
            "Find the fewest steps from S to E, moving up, down, left or right.\n\n"
            "Input: R and C (1 ≤ R, C ≤ 1000), then R lines of C characters: "
            "'.' is open, '#' is a wall, 'S' is the start, 'E' is the end (exactly one of each).\n"
            "Output: the fewest steps, or -1 if E can't be reached."
        ),
        "tests": [
            _case("3 3\nS..\n.#.\n..E\n", "4\n", sample=True),
            _case("2 3\nS#E\n.#.\n", "-1\n", sample=True),
            _case("1 2\nSE\n", "1\n"),
            _case(as_input(big_open), f"{_grid_steps(big_open)}\n"),
            _case(as_input(big_walls), f"{_grid_steps(big_walls)}\n"),
        ],
    }


PROBLEMS = {
    "a-plus-b": a_plus_b,
    "reverse-words": reverse_words,
    "max-subarray": max_subarray,
    "count-primes": count_primes,
    "balanced-brackets": balanced_brackets,
    "grid-path": grid_path,
    **PACK,  # fifteen more classics from problem_pack.py
}


def seed(db: Session) -> int:
    """Add any starter problem that isn't in the database yet, then the Practice Arena.
    Returns how many problems were added. Safe to run on every start."""
    existing = set(db.scalars(select(Problem.slug)))
    added = 0
    for slug, build in PROBLEMS.items():
        if slug in existing:
            continue  # checked before building, so restarts stay fast
        data = build()
        problem = Problem(
            slug=data["slug"],
            title=data["title"],
            statement=data["statement"],
            time_limit_ms=data["time_limit_ms"],
            memory_limit_mb=data.get("memory_limit_mb", 256),
            checker=data.get("checker", "exact"),
        )
        problem.tests = [
            TestCase(position=i, input=t["input"], expected_output=t["expected"], is_sample=t["sample"])
            for i, t in enumerate(data["tests"], start=1)
        ]
        db.add(problem)
        added += 1
    db.commit()
    if settings.seed_practice_contest:
        seed_practice_contest(db)
    return added


def seed_practice_contest(db: Session) -> None:
    """An always-open contest, so the Contests page is never empty. Created once; an admin can
    edit it afterwards (for example, set an end time to close it)."""
    if db.scalar(select(Contest.id).where(Contest.slug == PRACTICE_CONTEST["slug"])):
        return
    ids = dict(db.execute(select(Problem.slug, Problem.id)).all())
    start = utcnow()
    contest = Contest(
        slug=PRACTICE_CONTEST["slug"],
        title=PRACTICE_CONTEST["title"],
        description=PRACTICE_CONTEST["description"],
        starts_at=start,
        ends_at=start + timedelta(days=3650),
    )
    contest.problems = [
        ContestProblem(problem_id=ids[slug], label=label, position=i)
        for i, (label, slug) in enumerate(PRACTICE_CONTEST["problems"], start=1)
        if slug in ids
    ]
    db.add(contest)
    db.commit()


if __name__ == "__main__":
    from .db import Base, SessionLocal, engine

    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        print(f"Added {seed(session)} problem(s).")
