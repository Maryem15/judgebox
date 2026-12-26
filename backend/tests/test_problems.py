"""Every starter problem accepts a correct C++ and Python solution, and slow
solutions really do get Time Limit Exceeded on the big tests."""

import pytest

from app.judge.grader import grade
from app.judge.runner import LocalRunner
from app.judge.verdicts import Verdict
from app.seed import PROBLEMS

RUNNER = LocalRunner()
BY_SLUG = PROBLEMS

SOLUTIONS = {
    "a-plus-b": {
        "cpp": '#include <iostream>\nint main(){long long a,b;std::cin>>a>>b;std::cout<<a+b<<"\\n";}',
        "python": "a, b = map(int, input().split())\nprint(a + b)\n",
    },
    "reverse-words": {
        "cpp": """
#include <bits/stdc++.h>
using namespace std;
int main(){ ios::sync_with_stdio(false); cin.tie(nullptr);
  vector<string> w; string s; while (cin >> s) w.push_back(s);
  for (size_t i = w.size(); i-- > 0;) { cout << w[i] << (i ? " " : "\\n"); } }
""",
        "python": "print(' '.join(input().split()[::-1]))\n",
    },
    "max-subarray": {
        "cpp": """
#include <bits/stdc++.h>
using namespace std;
int main(){ ios::sync_with_stdio(false); cin.tie(nullptr);
  int n; cin >> n; long long best = LLONG_MIN, cur = 0;
  for (int i = 0; i < n; i++) { long long x; cin >> x; cur = max(x, cur + x); best = max(best, cur); }
  cout << best << "\\n"; }
""",
        "python": """
import sys
data = sys.stdin.buffer.read().split()
n = int(data[0]); best = cur = int(data[1])
for x in map(int, data[2:n + 1]):
    cur = x if x > cur + x else cur + x
    if cur > best: best = cur
print(best)
""",
    },
    "count-primes": {
        "cpp": """
#include <bits/stdc++.h>
using namespace std;
int main(){ int n; cin >> n; if (n < 2) { cout << 0 << "\\n"; return 0; }
  vector<char> p(n + 1, 1); p[0] = p[1] = 0;
  for (long long i = 2; i * i <= n; i++) if (p[i]) for (long long j = i * i; j <= n; j += i) p[j] = 0;
  cout << count(p.begin(), p.end(), 1) << "\\n"; }
""",
        "python": """
n = int(input())
if n < 2:
    print(0)
else:
    s = bytearray([1]) * (n + 1)
    s[0] = s[1] = 0
    for i in range(2, int(n ** 0.5) + 1):
        if s[i]:
            s[i * i::i] = bytes(len(range(i * i, n + 1, i)))
    print(sum(s))
""",
    },
    "balanced-brackets": {
        "cpp": """
#include <bits/stdc++.h>
using namespace std;
int main(){ ios::sync_with_stdio(false); cin.tie(nullptr);
  int t; cin >> t; string s, out;
  while (t--) { cin >> s; string st; bool ok = true;
    for (char c : s) { if (c=='('||c=='['||c=='{') st.push_back(c);
      else { char want = c==')' ? '(' : c==']' ? '[' : '{';
        if (st.empty() || st.back() != want) { ok = false; break; } st.pop_back(); } }
    out += (ok && st.empty()) ? "YES\\n" : "NO\\n"; }
  cout << out; }
""",
        "python": """
import sys
lines = sys.stdin.read().split()
pairs = {')': '(', ']': '[', '}': '{'}
out = []
for s in lines[1:int(lines[0]) + 1]:
    stack, ok = [], True
    for ch in s:
        if ch in '([{':
            stack.append(ch)
        elif not stack or stack.pop() != pairs[ch]:
            ok = False
            break
    out.append('YES' if ok and not stack else 'NO')
print('\\n'.join(out))
""",
    },
    "grid-path": {
        "cpp": """
#include <bits/stdc++.h>
using namespace std;
int main(){ ios::sync_with_stdio(false); cin.tie(nullptr);
  int r, c; cin >> r >> c; vector<string> g(r); for (auto &row : g) cin >> row;
  vector<int> d(r * c, -1); deque<int> q;
  for (int i = 0; i < r; i++) for (int j = 0; j < c; j++) if (g[i][j] == 'S') { d[i * c + j] = 0; q.push_back(i * c + j); }
  int dr[] = {1, -1, 0, 0}, dc[] = {0, 0, 1, -1};
  while (!q.empty()) { int v = q.front(); q.pop_front(); int i = v / c, j = v % c;
    if (g[i][j] == 'E') { cout << d[v] << "\\n"; return 0; }
    for (int k = 0; k < 4; k++) { int ni = i + dr[k], nj = j + dc[k];
      if (ni < 0 || nj < 0 || ni >= r || nj >= c || g[ni][nj] == '#' || d[ni * c + nj] != -1) continue;
      d[ni * c + nj] = d[v] + 1; q.push_back(ni * c + nj); } }
  cout << -1 << "\\n"; }
""",
        "python": """
import sys
from collections import deque
data = sys.stdin.read().split()
r, c = int(data[0]), int(data[1]); g = data[2:2 + r]
start = next((i, row.index('S')) for i, row in enumerate(g) if 'S' in row)
dist = [[-1] * c for _ in range(r)]
dist[start[0]][start[1]] = 0
q = deque([start]); answer = -1
while q:
    i, j = q.popleft()
    if g[i][j] == 'E':
        answer = dist[i][j]; break
    for ni, nj in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
        if 0 <= ni < r and 0 <= nj < c and g[ni][nj] != '#' and dist[ni][nj] == -1:
            dist[ni][nj] = dist[i][j] + 1
            q.append((ni, nj))
print(answer)
""",
    },
}

SLOW_SOLUTIONS = {
    "max-subarray": """
#include <bits/stdc++.h>
using namespace std;
int main(){ int n; cin >> n; vector<long long> a(n); for (auto &x : a) cin >> x;
  long long best = LLONG_MIN;
  for (int i = 0; i < n; i++) { long long s = 0; for (int j = i; j < n; j++) { s += a[j]; best = max(best, s); } }
  cout << best << "\\n"; }
""",
    "count-primes": """
#include <bits/stdc++.h>
using namespace std;
int main(){ int n; cin >> n; int count = 0;
  for (int x = 2; x <= n; x++) { bool prime = true;
    for (int d = 2; (long long)d * d <= x; d++) if (x % d == 0) { prime = false; break; }
    count += prime; }
  cout << count << "\\n"; }
""",
}


def judge(slug, language, source, tmp_path):
    problem = BY_SLUG[slug]()
    tests = [(t["input"], t["expected"]) for t in problem["tests"]]
    return grade(RUNNER, language, source, tests, problem["time_limit_ms"], 256, str(tmp_path))


@pytest.mark.parametrize("slug", list(SOLUTIONS))
@pytest.mark.parametrize("language", ["cpp", "python"])
def test_reference_solution_is_accepted(slug, language, tmp_path):
    result = judge(slug, language, SOLUTIONS[slug][language], tmp_path)
    assert result.verdict is Verdict.ACCEPTED, (result.verdict, result.failed_test, result.message)


@pytest.mark.parametrize("slug", list(SLOW_SOLUTIONS))
def test_slow_solution_gets_time_limit(slug, tmp_path):
    result = judge(slug, "cpp", SLOW_SOLUTIONS[slug], tmp_path)
    assert result.verdict is Verdict.TIME_LIMIT
    assert result.failed_test is not None and result.failed_test > 2  # passes the small tests first


def test_every_problem_has_samples_and_hidden_tests():
    for build in PROBLEMS.values():
        tests = build()["tests"]
        assert any(t["sample"] for t in tests)
        assert any(not t["sample"] for t in tests)
