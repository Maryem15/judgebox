"""Find suspiciously similar submissions with winnowing, the idea behind Stanford's MOSS.

1. Turn the code into tokens and replace every variable name with "V", every number with "N"
   and every string with "S". Renaming variables or changing constants then changes nothing.
2. Hash every run of K tokens in a row (a "k-gram").
3. Winnowing: in every window of W hashes, keep only the smallest. This keeps a small,
   position-independent set of fingerprints, so reordering functions doesn't hide copying.
4. Similarity = shared fingerprints / all fingerprints (Jaccard index).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from itertools import combinations

K = 5
WINDOW = 4

TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_]\w*|\d+(?:\.\d+)?|\S')
KEYWORDS = frozenset(
    """
    auto bool break case char class const continue default define do double else endif enum extern
    false float for if ifdef ifndef include inline int long namespace new nullptr private public
    return short signed sizeof static std struct switch template true typedef typename unsigned
    using void volatile while cin cout endl printf scanf vector string map set pair main
    and as assert def del elif except finally from global import in is lambda None nonlocal not
    or pass print range len raise True False try with yield input
    """.split()
)
FAMILY = {"cpp": "c-like", "c": "c-like", "python": "python"}


def strip_comments(source: str, language: str) -> str:
    if language == "python":
        return re.sub(r"#[^\n]*", "", source)
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    return re.sub(r"//[^\n]*", "", source)


def normalized_tokens(source: str, language: str) -> list[str]:
    tokens = []
    for token in TOKEN.findall(strip_comments(source, language)):
        if token[0] in "\"'":
            tokens.append("S")
        elif token[0].isdigit():
            tokens.append("N")
        elif token[0].isalpha() or token[0] == "_":
            tokens.append(token if token in KEYWORDS else "V")
        else:
            tokens.append(token)
    return tokens


def fingerprints(source: str, language: str) -> set[int]:
    tokens = normalized_tokens(source, language)
    if len(tokens) < K:
        return {_hash(tokens)} if tokens else set()
    hashes = [_hash(tokens[i : i + K]) for i in range(len(tokens) - K + 1)]
    if len(hashes) <= WINDOW:
        return {min(hashes)}
    return {min(hashes[i : i + WINDOW]) for i in range(len(hashes) - WINDOW + 1)}


def _hash(tokens: list[str]) -> int:
    return int(hashlib.md5(" ".join(tokens).encode()).hexdigest()[:12], 16)


def similarity(a: set[int], b: set[int]) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0


@dataclass
class Entry:
    submission_id: int
    username: str
    language: str
    source: str


@dataclass
class Match:
    similarity: float
    a: Entry
    b: Entry


def find_similar(entries: list[Entry], threshold: float) -> list[Match]:
    """Compare every pair from different people in the same language family."""
    prints = {e.submission_id: fingerprints(e.source, e.language) for e in entries}
    matches = []
    for a, b in combinations(entries, 2):
        if a.username == b.username or FAMILY.get(a.language) != FAMILY.get(b.language):
            continue
        score = similarity(prints[a.submission_id], prints[b.submission_id])
        if score >= threshold:
            matches.append(Match(round(score, 3), a, b))
    return sorted(matches, key=lambda m: -m.similarity)
