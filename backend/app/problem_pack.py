"""Fifteen classic problems, loaded automatically the first time the server starts.

Every big test is generated from a fixed random seed and solved by the reference solution
here, so the expected outputs are always correct and identical on every machine.
tests/test_problems.py checks each problem against separate C++ and Python solutions.
"""

from __future__ import annotations

import heapq
import random
from bisect import bisect_left
from collections import deque
from itertools import accumulate

MOD = 1_000_000_007


def _case(test_input: str, expected: str, sample: bool = False) -> dict:
    return {"input": test_input, "expected": expected, "sample": sample}


def _join(values) -> str:
    return " ".join(map(str, values))


# ---------- easy ----------

def average() -> dict:
    rng = random.Random(101)

    def case(values, sample=False):
        return _case(f"{len(values)}\n{_join(values)}\n", f"{sum(values) / len(values):.10f}\n", sample)

    return {
        "slug": "average",
        "title": "Average",
        "time_limit_ms": 1000,
        "checker": "float",
        "statement": (
            "Print the average of n integers.\n\n"
            "Input: n (1 ≤ n ≤ 2·10^5), then n integers a_i (|a_i| ≤ 10^9).\n"
            "Output: their average. Answers within 0.000001 of the correct one are accepted."
        ),
        "tests": [
            case([1, 2, 4], sample=True),
            case([-5, 5], sample=True),
            case([7]),
            case([10**9] * 3),
            case([rng.randint(-10**9, 10**9) for _ in range(200_000)]),
        ],
    }


def range_sums() -> dict:
    rng = random.Random(102)

    def case(values, queries, sample=False):
        prefix = [0, *accumulate(values)]
        text = f"{len(values)} {len(queries)}\n{_join(values)}\n" + "\n".join(f"{l} {r}" for l, r in queries) + "\n"
        return _case(text, "\n".join(str(prefix[r] - prefix[l - 1]) for l, r in queries) + "\n", sample)

    n = 200_000
    values = [rng.randint(-10**9, 10**9) for _ in range(n)]
    queries = []
    for _ in range(200_000):
        left = rng.randint(1, n)
        queries.append((left, rng.randint(left, n)))
    return {
        "slug": "range-sums",
        "title": "Range sums",
        "time_limit_ms": 2000,
        "statement": (
            "Answer many questions of the form: what is the sum of a_l to a_r?\n\n"
            "Input: n and q (1 ≤ n, q ≤ 2·10^5), then n integers a_i (|a_i| ≤ 10^9), "
            "then q lines with l and r (1 ≤ l ≤ r ≤ n).\n"
            "Output: q lines, the sum for each question.\n\n"
            "Hint: adding up the range for every question is too slow. Prefix sums."
        ),
        "tests": [
            case([1, 2, 3, 4, 5], [(1, 5), (2, 4), (3, 3)], sample=True),
            case([-1, -2, -3], [(1, 2), (1, 3)], sample=True),
            case([10**9] * n, [(1, n)]),
            case(values, queries),
        ],
    }


def find_position() -> dict:
    rng = random.Random(103)

    def case(values, queries, sample=False):
        position = {v: i + 1 for i, v in enumerate(values)}
        text = f"{len(values)} {len(queries)}\n{_join(values)}\n{_join(queries)}\n"
        return _case(text, "\n".join(str(position.get(x, -1)) for x in queries) + "\n", sample)

    values = sorted(rng.sample(range(-10**9, 10**9), 200_000))
    queries = [rng.choice(values) if rng.random() < 0.5 else rng.randint(-10**9, 10**9) for _ in range(200_000)]
    return {
        "slug": "find-position",
        "title": "Find the position",
        "time_limit_ms": 2000,
        "statement": (
            "Given a sorted list, find where each number is.\n\n"
            "Input: n and q (1 ≤ n, q ≤ 2·10^5), then n distinct integers in increasing order "
            "(|a_i| ≤ 10^9), then q integers to look for.\n"
            "Output: for each, its position (1 = first) or -1 if it isn't in the list.\n\n"
            "Hint: scanning the whole list for every question is too slow. Binary search."
        ),
        "tests": [
            case([1, 3, 5, 7, 9], [7, 4, 1], sample=True),
            case([-10, 0, 10], [10, -10, 5], sample=True),
            case([42], [42, 41, 43]),
            case(values, queries),
        ],
    }


def climbing_stairs() -> dict:
    def ways(n: int) -> int:
        a, b = 1, 1
        for _ in range(n):
            a, b = b, (a + b) % MOD
        return a

    return {
        "slug": "climbing-stairs",
        "title": "Climbing stairs",
        "time_limit_ms": 1000,
        "statement": (
            "You climb a staircase of n steps, taking 1 or 2 steps at a time. "
            "In how many different ways can you reach the top?\n\n"
            "Input: n (1 ≤ n ≤ 10^6).\n"
            "Output: the number of ways, modulo 1 000 000 007."
        ),
        "tests": [_case(f"{n}\n", f"{ways(n)}\n", sample=n in (2, 4)) for n in (2, 4, 1, 10, 45, 1_000_000)],
    }


# ---------- medium ----------

def pair_sum() -> dict:
    rng = random.Random(105)

    def count(values, target):
        i, j, found = 0, len(values) - 1, 0
        while i < j:
            s = values[i] + values[j]
            if s == target:
                found, i, j = found + 1, i + 1, j - 1
            elif s < target:
                i += 1
            else:
                j -= 1
        return found

    def case(values, target, sample=False):
        return _case(f"{len(values)} {target}\n{_join(values)}\n", f"{count(values, target)}\n", sample)

    big = sorted(rng.sample(range(-10**9, 10**9), 200_000))
    counting = list(range(1, 200_001))
    return {
        "slug": "pair-sum",
        "title": "Pairs with a target sum",
        "time_limit_ms": 2000,
        "statement": (
            "Count the pairs of numbers that add up to a target.\n\n"
            "Input: n and t (2 ≤ n ≤ 2·10^5, |t| ≤ 2·10^9), then n distinct integers in increasing "
            "order (|a_i| ≤ 10^9).\n"
            "Output: how many pairs i < j have a_i + a_j = t.\n\n"
            "Hint: two pointers, one from each end."
        ),
        "tests": [
            case([1, 3, 5, 7, 9], 10, sample=True),
            case([1, 2, 3, 4], 100, sample=True),
            case(counting, 200_001),
            case(big, big[-1] + big[-2]),  # sums near 2·10^9 overflow a 32-bit int
            case(big, big[1000] + big[150_000]),
        ],
    }


def next_greater() -> dict:
    rng = random.Random(106)

    def solve(values):
        result, stack = [-1] * len(values), []
        for i in range(len(values) - 1, -1, -1):
            while stack and stack[-1] <= values[i]:
                stack.pop()
            if stack:
                result[i] = stack[-1]
            stack.append(values[i])
        return result

    def case(values, sample=False):
        return _case(f"{len(values)}\n{_join(values)}\n", _join(solve(values)) + "\n", sample)

    n = 200_000
    return {
        "slug": "next-greater",
        "title": "Next greater element",
        "time_limit_ms": 2000,
        "statement": (
            "For each number, find the first number to its right that is bigger.\n\n"
            "Input: n (1 ≤ n ≤ 2·10^5), then n integers (1 ≤ a_i ≤ 10^9).\n"
            "Output: n numbers on one line: the next greater element for each, or -1 if there is none.\n\n"
            "Hint: a stack, walking from right to left."
        ),
        "tests": [
            case([2, 1, 4, 3, 5], sample=True),
            case([3, 2, 1], sample=True),
            case([5]),
            case(list(range(n, 0, -1))),  # worst case for checking every later element
            case([rng.randint(1, 10**9) for _ in range(n)]),
        ],
    }


def window_max() -> dict:
    rng = random.Random(107)

    def solve(values, k):
        window, result = deque(), []
        for i, x in enumerate(values):
            while window and values[window[-1]] <= x:
                window.pop()
            window.append(i)
            if window[0] <= i - k:
                window.popleft()
            if i >= k - 1:
                result.append(values[window[0]])
        return result

    def case(values, k, sample=False):
        return _case(f"{len(values)} {k}\n{_join(values)}\n", _join(solve(values, k)) + "\n", sample)

    big = [rng.randint(-10**9, 10**9) for _ in range(200_000)]
    return {
        "slug": "window-max",
        "title": "Sliding window maximum",
        "time_limit_ms": 2000,
        "statement": (
            "Slide a window of k numbers along the list and report the biggest number each time.\n\n"
            "Input: n and k (1 ≤ k ≤ n ≤ 2·10^5), then n integers (|a_i| ≤ 10^9).\n"
            "Output: n - k + 1 numbers on one line: the maximum of each window, left to right.\n\n"
            "Hint: a deque of positions keeps this O(n)."
        ),
        "tests": [
            case([1, 3, -1, -3, 5, 3, 6, 7], 3, sample=True),
            case([5, 1, 2], 3, sample=True),
            case([42], 1),
            case(big, 100_000),
            case(big, 1),
        ],
    }


def subarray_sum() -> dict:
    rng = random.Random(108)

    def count(values, k):
        seen, total, running = {0: 1}, 0, 0
        for x in values:
            running += x
            total += seen.get(running - k, 0)
            seen[running] = seen.get(running, 0) + 1
        return total

    def case(values, k, sample=False):
        return _case(f"{len(values)} {k}\n{_join(values)}\n", f"{count(values, k)}\n", sample)

    return {
        "slug": "subarray-sum",
        "title": "Subarrays with sum K",
        "time_limit_ms": 2000,
        "statement": (
            "Count the blocks of consecutive numbers whose sum is exactly K.\n\n"
            "Input: n and K (1 ≤ n ≤ 2·10^5, |K| ≤ 10^9), then n integers (|a_i| ≤ 10^4).\n"
            "Output: how many blocks sum to K.\n\n"
            "Hint: prefix sums and a hash map."
        ),
        "tests": [
            case([1, 2, 1, 2, 1], 3, sample=True),
            case([0, 0, 0], 0, sample=True),
            case([5], 4),
            case([rng.randint(-3, 3) for _ in range(200_000)], 5),
            case([0] * 200_000, 0),  # about 2·10^10 blocks: needs a 64-bit counter
        ],
    }


def count_islands() -> dict:
    rng = random.Random(109)

    def solve(rows):
        r, c = len(rows), len(rows[0])
        land = [ch == "#" for row in rows for ch in row]
        seen = bytearray(r * c)
        islands = 0
        for start in range(r * c):
            if not land[start] or seen[start]:
                continue
            islands += 1
            seen[start] = 1
            stack = [start]
            while stack:
                v = stack.pop()
                x, y = divmod(v, c)
                for nxt, ok in ((v - c, x > 0), (v + c, x < r - 1), (v - 1, y > 0), (v + 1, y < c - 1)):
                    if ok and land[nxt] and not seen[nxt]:
                        seen[nxt] = 1
                        stack.append(nxt)
        return islands

    def case(rows, sample=False):
        return _case(f"{len(rows)} {len(rows[0])}\n" + "\n".join(rows) + "\n", f"{solve(rows)}\n", sample)

    random_grid = ["".join("#" if rng.random() < 0.45 else "." for _ in range(500)) for _ in range(500)]
    return {
        "slug": "count-islands",
        "title": "Count the islands",
        "time_limit_ms": 2000,
        "statement": (
            "Count the islands on a map. Land cells that touch up, down, left or right belong to the same island.\n\n"
            "Input: R and C (1 ≤ R, C ≤ 1000), then R lines of C characters: '#' is land, '.' is water.\n"
            "Output: the number of islands.\n\n"
            "Hint: one huge island makes a recursive search run out of stack. Use your own stack or a queue."
        ),
        "tests": [
            case(["##..#", "#...#", "..#..", "....#"], sample=True),
            case(["..", ".."], sample=True),
            case(["#"]),
            case(random_grid),
            case(["#" * 600] * 600),  # one island 360,000 cells deep
        ],
    }


def min_path_sum() -> dict:
    rng = random.Random(110)

    def solve(grid):
        dp = [float("inf")] * len(grid[0])
        dp[0] = 0
        for row in grid:
            dp[0] += row[0]
            for j in range(1, len(row)):
                dp[j] = min(dp[j], dp[j - 1]) + row[j]
        return dp[-1]

    def case(grid, sample=False):
        text = f"{len(grid)} {len(grid[0])}\n" + "\n".join(_join(row) for row in grid) + "\n"
        return _case(text, f"{solve(grid)}\n", sample)

    return {
        "slug": "min-path-sum",
        "title": "Cheapest path",
        "time_limit_ms": 2000,
        "statement": (
            "Walk from the top-left cell to the bottom-right cell, moving only right or down. "
            "Every cell you step on costs its number. Find the cheapest total.\n\n"
            "Input: R and C (1 ≤ R, C ≤ 500), then R lines of C integers (0 ≤ cost ≤ 1000).\n"
            "Output: the cheapest total, including the first and last cells.\n\n"
            "Hint: dynamic programming, one row at a time."
        ),
        "tests": [
            case([[1, 3, 1], [1, 5, 1], [4, 2, 1]], sample=True),
            case([[5, 1, 2, 3]], sample=True),
            case([[7]]),
            case([[rng.randint(0, 1000) for _ in range(500)] for _ in range(500)]),
        ],
    }


def coin_change() -> dict:
    rng = random.Random(111)

    def solve(coins, amount):
        dp = [0] + [amount + 1] * amount
        for coin in coins:
            for x in range(coin, amount + 1):
                if dp[x - coin] + 1 < dp[x]:
                    dp[x] = dp[x - coin] + 1
        return dp[amount] if dp[amount] <= amount else -1

    def case(coins, amount, sample=False):
        return _case(f"{len(coins)} {amount}\n{_join(coins)}\n", f"{solve(coins, amount)}\n", sample)

    return {
        "slug": "coin-change",
        "title": "Fewest coins",
        "time_limit_ms": 2000,
        "statement": (
            "Make an exact amount with as few coins as possible. You have unlimited coins of each value.\n\n"
            "Input: k and A (1 ≤ k ≤ 50, 0 ≤ A ≤ 10^4), then k coin values (1 ≤ c ≤ 10^4).\n"
            "Output: the fewest coins that add up to A, or -1 if it can't be done.\n\n"
            "Hint: always taking the biggest coin doesn't work (try coins 1, 3, 4 and amount 6)."
        ),
        "tests": [
            case([1, 3, 4], 6, sample=True),
            case([2], 3, sample=True),
            case([5, 7], 0),
            case([rng.randint(1, 10**4) for _ in range(49)] + [rng.randint(2, 30)], 10**4),
            case([2 * rng.randint(1, 5000) for _ in range(50)], 9_999),  # all even, odd amount: -1
        ],
    }


def longest_increasing() -> dict:
    rng = random.Random(112)

    def solve(values):
        tails = []
        for x in values:
            i = bisect_left(tails, x)
            if i == len(tails):
                tails.append(x)
            else:
                tails[i] = x
        return len(tails)

    def case(values, sample=False):
        return _case(f"{len(values)}\n{_join(values)}\n", f"{solve(values)}\n", sample)

    return {
        "slug": "longest-increasing",
        "title": "Longest increasing subsequence",
        "time_limit_ms": 2000,
        "statement": (
            "Pick numbers from the list, keeping their order, so that each is bigger than the one before. "
            "How many can you pick at most?\n\n"
            "Input: n (1 ≤ n ≤ 2·10^5), then n integers (|a_i| ≤ 10^9).\n"
            "Output: the length of the longest strictly increasing subsequence.\n\n"
            "Hint: O(n²) is too slow. Keep the smallest possible ending for each length and binary search."
        ),
        "tests": [
            case([10, 9, 2, 5, 3, 7, 101, 18], sample=True),
            case([3, 3, 3, 3, 3], sample=True),
            case([1]),
            case(list(range(200_000))),
            case([rng.randint(-10**9, 10**9) for _ in range(200_000)]),
        ],
    }


def knapsack() -> dict:
    rng = random.Random(113)

    def solve(items, capacity):
        dp = [0] * (capacity + 1)
        for weight, value in items:
            if weight <= capacity:
                dp = dp[:weight] + [a if a > b + value else b + value for a, b in zip(dp[weight:], dp)]
        return dp[capacity]

    def case(items, capacity, sample=False):
        text = f"{len(items)} {capacity}\n" + "\n".join(f"{w} {v}" for w, v in items) + "\n"
        return _case(text, f"{solve(items, capacity)}\n", sample)

    return {
        "slug": "knapsack",
        "title": "Knapsack",
        "time_limit_ms": 2000,
        "statement": (
            "Pack items into a bag that holds at most W kilograms. Each item can be taken once. "
            "Get the highest total value.\n\n"
            "Input: n and W (1 ≤ n ≤ 100, 1 ≤ W ≤ 10^4), then n lines with a weight (1 ≤ w ≤ 10^4) "
            "and a value (1 ≤ v ≤ 10^9).\n"
            "Output: the highest total value that fits.\n\n"
            "Hint: dynamic programming over the capacity. Totals can pass 2^31."
        ),
        "tests": [
            case([(10, 60), (20, 100), (30, 120)], 50, sample=True),
            case([(6, 100), (7, 200)], 5, sample=True),
            case([(1, 10**9)] * 100, 100),
            case([(rng.randint(1, 2000), rng.randint(1, 10**9)) for _ in range(100)], 10**4),
        ],
    }


def shortest_route() -> dict:
    rng = random.Random(114)

    def solve(n, edges):
        graph = [[] for _ in range(n + 1)]
        for u, v, w in edges:
            graph[u].append((v, w))
        dist = [None] * (n + 1)
        dist[1] = 0
        queue = [(0, 1)]
        while queue:
            d, u = heapq.heappop(queue)
            if d != dist[u]:
                continue
            for v, w in graph[u]:
                if dist[v] is None or d + w < dist[v]:
                    dist[v] = d + w
                    heapq.heappush(queue, (d + w, v))
        return -1 if dist[n] is None else dist[n]

    def case(n, edges, sample=False):
        text = f"{n} {len(edges)}\n" + "\n".join(f"{u} {v} {w}" for u, v, w in edges) + "\n"
        return _case(text, f"{solve(n, edges)}\n", sample)

    n = 50_000
    route = [1, *rng.sample(range(2, n), 30), n]
    random_edges = [(rng.randint(1, n), rng.randint(1, n), rng.randint(1, 10**9)) for _ in range(100_000)]
    random_edges += [(a, b, rng.randint(1, 10**9)) for a, b in zip(route, route[1:])]
    chain = [(i, i + 1, 10**9) for i in range(1, n)]
    return {
        "slug": "shortest-route",
        "title": "Shortest route",
        "time_limit_ms": 2000,
        "statement": (
            "Find the length of the shortest route from city 1 to city n along one-way roads.\n\n"
            "Input: n and m (1 ≤ n ≤ 10^5, 0 ≤ m ≤ 2·10^5), then m lines u v w: a road from u to v "
            "of length w (1 ≤ w ≤ 10^9).\n"
            "Output: the shortest distance, or -1 if city n can't be reached.\n\n"
            "Hint: Dijkstra's algorithm with a priority queue. Distances can pass 2^31."
        ),
        "tests": [
            case(4, [(1, 2, 1), (2, 4, 10), (1, 3, 5), (3, 4, 2)], sample=True),
            case(3, [(1, 2, 5)], sample=True),
            case(1, []),
            case(n, chain),
            case(n, random_edges),
        ],
    }


def course_order() -> dict:
    rng = random.Random(115)

    def solve(n, pairs):
        graph = [[] for _ in range(n + 1)]
        indegree = [0] * (n + 1)
        for a, b in pairs:
            graph[a].append(b)
            indegree[b] += 1
        ready = [i for i in range(1, n + 1) if indegree[i] == 0]
        heapq.heapify(ready)
        order = []
        while ready:
            u = heapq.heappop(ready)
            order.append(u)
            for v in graph[u]:
                indegree[v] -= 1
                if indegree[v] == 0:
                    heapq.heappush(ready, v)
        return _join(order) if len(order) == n else "IMPOSSIBLE"

    def case(n, pairs, sample=False):
        text = f"{n} {len(pairs)}\n" + "\n".join(f"{a} {b}" for a, b in pairs) + "\n"
        return _case(text, solve(n, pairs) + "\n", sample)

    n = 100_000
    rank = list(range(1, n + 1))
    rng.shuffle(rank)
    dag = []
    for _ in range(200_000):
        i, j = sorted(rng.sample(range(n), 2))
        dag.append((rank[i], rank[j]))
    return {
        "slug": "course-order",
        "title": "Course order",
        "time_limit_ms": 2000,
        "statement": (
            "Some courses must be taken before others. Find an order to take all of them. "
            "Whenever several courses are available, take the lowest-numbered one first.\n\n"
            "Input: n and m (1 ≤ n ≤ 10^5, 0 ≤ m ≤ 2·10^5), then m lines a b: course a must come before b.\n"
            "Output: the order on one line, or IMPOSSIBLE if the rules go in a circle.\n\n"
            "Hint: topological sort (Kahn's algorithm) with a min-heap."
        ),
        "tests": [
            case(4, [(3, 1), (4, 2)], sample=True),
            case(3, [(1, 2), (2, 3), (3, 1)], sample=True),
            case(1, []),
            case(n, dag),
            case(n, dag + [(rank[-1], rank[0])]),  # one rule closes a circle
        ],
    }


PACK = {
    "average": average,
    "range-sums": range_sums,
    "find-position": find_position,
    "climbing-stairs": climbing_stairs,
    "pair-sum": pair_sum,
    "next-greater": next_greater,
    "window-max": window_max,
    "subarray-sum": subarray_sum,
    "count-islands": count_islands,
    "min-path-sum": min_path_sum,
    "coin-change": coin_change,
    "longest-increasing": longest_increasing,
    "knapsack": knapsack,
    "shortest-route": shortest_route,
    "course-order": course_order,
}

PRACTICE_CONTEST = {
    "slug": "practice-arena",
    "title": "Practice Arena",
    "description": (
        "Always open. Solve these problems from this page to appear on the leaderboard. "
        "It ranks like a real contest: most problems solved first, then whoever solved them sooner."
    ),
    "problems": [
        ("A", "range-sums"),
        ("B", "find-position"),
        ("C", "next-greater"),
        ("D", "count-islands"),
        ("E", "coin-change"),
    ],
}
