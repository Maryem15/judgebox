"""The fifteen starter-pack problems: a correct C++ and Python solution for each must be
Accepted, slow solutions must time out, and deep recursion must crash on the huge island."""

from functools import cache

import pytest

from app.judge.grader import grade
from app.judge.runner import LocalRunner
from app.judge.verdicts import Verdict
from app.problem_pack import PACK, PRACTICE_CONTEST

RUNNER = LocalRunner()

CPP_HEADER = "#include <bits/stdc++.h>\nusing namespace std;\n"
FAST_IO = "ios::sync_with_stdio(false); cin.tie(nullptr);"

SOLUTIONS = {
    "average": {
        "cpp": CPP_HEADER + """
int main(){ int n; scanf("%d",&n); long long s=0; for(int i=0;i<n;i++){ long long x; scanf("%lld",&x); s+=x; }
  printf("%.10f\\n",(double)s/n); }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
n = int(d[0])
print(f"{sum(map(int, d[1:n+1])) / n:.10f}")
""",
    },
    "range-sums": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n,q; cin>>n>>q; vector<long long> p(n+1,0);
  for(int i=1;i<=n;i++){ long long x; cin>>x; p[i]=p[i-1]+x; }
  string out; while(q--){ int l,r; cin>>l>>r; out+=to_string(p[r]-p[l-1]); out+='\\n'; } cout<<out; }
""",
        "python": """
import sys
from itertools import accumulate
d = sys.stdin.buffer.read().split()
n, q = int(d[0]), int(d[1])
p = [0, *accumulate(map(int, d[2:2+n]))]
it = iter(map(int, d[2+n:2+n+2*q]))
print("\\n".join(str(p[r] - p[l-1]) for l, r in zip(it, it)))
""",
    },
    "find-position": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n,q; cin>>n>>q; vector<long long> a(n); for(auto&x:a)cin>>x; string out;
  while(q--){ long long x; cin>>x; auto it=lower_bound(a.begin(),a.end(),x);
    out += (it!=a.end() && *it==x) ? to_string(it-a.begin()+1) : string("-1"); out+='\\n'; }
  cout<<out; }
""",
        "python": """
import sys
from bisect import bisect_left
d = sys.stdin.buffer.read().split()
n, q = int(d[0]), int(d[1])
a = list(map(int, d[2:2+n]))
out = []
for x in map(int, d[2+n:2+n+q]):
    i = bisect_left(a, x)
    out.append(str(i + 1) if i < n and a[i] == x else "-1")
print("\\n".join(out))
""",
    },
    "climbing-stairs": {
        "cpp": """
#include <cstdio>
int main(){ long long n; scanf("%lld",&n); const long long M=1000000007; long long a=1,b=1;
  for(long long i=0;i<n;i++){ long long c=(a+b)%M; a=b; b=c; } printf("%lld\\n",a); }
""",
        "python": """
n = int(input())
M = 10**9 + 7
a, b = 1, 1
for _ in range(n):
    a, b = b, (a + b) % M
print(a)
""",
    },
    "pair-sum": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n; long long t; cin>>n>>t; vector<long long> a(n); for(auto&x:a)cin>>x;
  long long cnt=0; int i=0,j=n-1;
  while(i<j){ long long s=a[i]+a[j]; if(s==t){cnt++;i++;j--;} else if(s<t) i++; else j--; }
  cout<<cnt<<"\\n"; }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
n, t = int(d[0]), int(d[1])
a = list(map(int, d[2:2+n]))
i, j, cnt = 0, n - 1, 0
while i < j:
    s = a[i] + a[j]
    if s == t:
        cnt += 1; i += 1; j -= 1
    elif s < t:
        i += 1
    else:
        j -= 1
print(cnt)
""",
    },
    "next-greater": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n; cin>>n; vector<long long> a(n), res(n,-1), st; for(auto&x:a)cin>>x;
  for(int i=n-1;i>=0;i--){ while(!st.empty() && st.back()<=a[i]) st.pop_back(); if(!st.empty()) res[i]=st.back(); st.push_back(a[i]); }
  string out; for(int i=0;i<n;i++){ out+=to_string(res[i]); out+=(i+1<n?' ':'\\n'); } cout<<out; }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
n = int(d[0]); a = list(map(int, d[1:n+1]))
res = [-1] * n; st = []
for i in range(n - 1, -1, -1):
    x = a[i]
    while st and st[-1] <= x:
        st.pop()
    if st:
        res[i] = st[-1]
    st.append(x)
print(" ".join(map(str, res)))
""",
    },
    "window-max": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n,k; cin>>n>>k; vector<long long> a(n); for(auto&x:a)cin>>x; deque<int> dq; string out;
  for(int i=0;i<n;i++){ while(!dq.empty() && a[dq.back()]<=a[i]) dq.pop_back(); dq.push_back(i);
    if(dq.front()<=i-k) dq.pop_front();
    if(i>=k-1){ out+=to_string(a[dq.front()]); out+=(i+1<n?' ':'\\n'); } }
  cout<<out; }
""",
        "python": """
import sys
from collections import deque
d = sys.stdin.buffer.read().split()
n, k = int(d[0]), int(d[1]); a = list(map(int, d[2:2+n]))
dq = deque(); out = []
for i, x in enumerate(a):
    while dq and a[dq[-1]] <= x:
        dq.pop()
    dq.append(i)
    if dq[0] <= i - k:
        dq.popleft()
    if i >= k - 1:
        out.append(a[dq[0]])
print(" ".join(map(str, out)))
""",
    },
    "subarray-sum": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n; long long k; cin>>n>>k; unordered_map<long long,long long> cnt; cnt.reserve(2*n+10); cnt[0]=1;
  long long s=0,total=0;
  for(int i=0;i<n;i++){ long long x; cin>>x; s+=x; auto it=cnt.find(s-k); if(it!=cnt.end()) total+=it->second; cnt[s]++; }
  cout<<total<<"\\n"; }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
n, k = int(d[0]), int(d[1])
counts = {0: 1}; s = total = 0
for x in map(int, d[2:2+n]):
    s += x
    total += counts.get(s - k, 0)
    counts[s] = counts.get(s, 0) + 1
print(total)
""",
    },
    "count-islands": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int r,c; cin>>r>>c; vector<string> g(r); for(auto&row:g)cin>>row;
  vector<char> seen(r*c,0); vector<int> st; int islands=0; const int dx[]={1,-1,0,0}, dy[]={0,0,1,-1};
  for(int i=0;i<r;i++) for(int j=0;j<c;j++){
    if(g[i][j]!='#'||seen[i*c+j]) continue;
    islands++; seen[i*c+j]=1; st.push_back(i*c+j);
    while(!st.empty()){ int v=st.back(); st.pop_back(); int x=v/c,y=v%c;
      for(int d=0;d<4;d++){ int nx=x+dx[d], ny=y+dy[d];
        if(nx<0||ny<0||nx>=r||ny>=c||g[nx][ny]!='#'||seen[nx*c+ny]) continue;
        seen[nx*c+ny]=1; st.push_back(nx*c+ny); } } }
  cout<<islands<<"\\n"; }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
r, c = int(d[0]), int(d[1])
g = b"".join(d[2:2+r]); land = ord("#")
seen = bytearray(r * c); islands = 0
for start in range(r * c):
    if g[start] != land or seen[start]:
        continue
    islands += 1; seen[start] = 1; stack = [start]
    while stack:
        v = stack.pop(); x, y = divmod(v, c)
        if x > 0 and g[v-c] == land and not seen[v-c]: seen[v-c] = 1; stack.append(v-c)
        if x < r-1 and g[v+c] == land and not seen[v+c]: seen[v+c] = 1; stack.append(v+c)
        if y > 0 and g[v-1] == land and not seen[v-1]: seen[v-1] = 1; stack.append(v-1)
        if y < c-1 and g[v+1] == land and not seen[v+1]: seen[v+1] = 1; stack.append(v+1)
print(islands)
""",
    },
    "min-path-sum": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int r,c; cin>>r>>c; vector<long long> dp(c, LLONG_MAX/2);
  for(int i=0;i<r;i++) for(int j=0;j<c;j++){ long long x; cin>>x;
    if(i==0&&j==0) dp[j]=x; else { long long best=dp[j]; if(j>0) best=min(best,dp[j-1]); dp[j]=best+x; } }
  cout<<dp[c-1]<<"\\n"; }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
r, c = int(d[0]), int(d[1]); vals = list(map(int, d[2:2 + r*c]))
INF = float("inf"); dp = [INF] * c; dp[0] = 0
for i in range(r):
    row = vals[i*c:(i+1)*c]
    dp[0] += row[0]
    for j in range(1, c):
        left, up = dp[j-1], dp[j]
        dp[j] = (left if left < up else up) + row[j]
print(dp[-1])
""",
    },
    "coin-change": {
        "cpp": CPP_HEADER + """
int main(){ int k,A; scanf("%d %d",&k,&A); vector<int> c(k); for(auto&x:c)scanf("%d",&x);
  const int INF=INT_MAX/2; vector<int> dp(A+1,INF); dp[0]=0;
  for(int coin:c) for(int x=coin;x<=A;x++) if(dp[x-coin]+1<dp[x]) dp[x]=dp[x-coin]+1;
  printf("%d\\n", dp[A]>=INF ? -1 : dp[A]); }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
k, A = int(d[0]), int(d[1]); coins = list(map(int, d[2:2+k]))
dp = [0] + [A + 1] * A
for coin in coins:
    for x in range(coin, A + 1):
        v = dp[x - coin] + 1
        if v < dp[x]:
            dp[x] = v
print(dp[A] if dp[A] <= A else -1)
""",
    },
    "longest-increasing": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """ int n; cin>>n; vector<long long> t;
  for(int i=0;i<n;i++){ long long x; cin>>x; auto it=lower_bound(t.begin(),t.end(),x); if(it==t.end()) t.push_back(x); else *it=x; }
  cout<<t.size()<<"\\n"; }
""",
        "python": """
import sys
from bisect import bisect_left
d = sys.stdin.buffer.read().split()
n = int(d[0]); tails = []
for x in map(int, d[1:n+1]):
    i = bisect_left(tails, x)
    if i == len(tails):
        tails.append(x)
    else:
        tails[i] = x
print(len(tails))
""",
    },
    "knapsack": {
        "cpp": CPP_HEADER + """
int main(){ int n,W; scanf("%d %d",&n,&W); vector<long long> dp(W+1,0);
  for(int i=0;i<n;i++){ int w; long long v; scanf("%d %lld",&w,&v); for(int c=W;c>=w;c--) dp[c]=max(dp[c],dp[c-w]+v); }
  printf("%lld\\n",dp[W]); }
""",
        "python": """
import sys
d = sys.stdin.buffer.read().split()
n, W = int(d[0]), int(d[1]); dp = [0] * (W + 1)
for i in range(n):
    w, v = int(d[2 + 2*i]), int(d[3 + 2*i])
    if w <= W:
        dp = dp[:w] + [a if a > b + v else b + v for a, b in zip(dp[w:], dp)]
print(dp[W])
""",
    },
    "shortest-route": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n,m; cin>>n>>m; vector<vector<pair<int,long long>>> g(n+1);
  for(int i=0;i<m;i++){ int u,v; long long w; cin>>u>>v>>w; g[u].push_back({v,w}); }
  vector<long long> dist(n+1, LLONG_MAX); dist[1]=0;
  priority_queue<pair<long long,int>, vector<pair<long long,int>>, greater<>> pq; pq.push({0,1});
  while(!pq.empty()){ auto [d,u]=pq.top(); pq.pop(); if(d!=dist[u]) continue;
    for(auto [v,w]:g[u]) if(d+w<dist[v]){ dist[v]=d+w; pq.push({dist[v],v}); } }
  cout<<(dist[n]==LLONG_MAX ? -1LL : dist[n])<<"\\n"; }
""",
        "python": """
import sys, heapq
d = sys.stdin.buffer.read().split()
n, m = int(d[0]), int(d[1])
g = [[] for _ in range(n + 1)]
for i in range(m):
    g[int(d[2+3*i])].append((int(d[3+3*i]), int(d[4+3*i])))
INF = float("inf"); dist = [INF] * (n + 1); dist[1] = 0; pq = [(0, 1)]
while pq:
    du, u = heapq.heappop(pq)
    if du != dist[u]:
        continue
    for v, w in g[u]:
        nd = du + w
        if nd < dist[v]:
            dist[v] = nd; heapq.heappush(pq, (nd, v))
print(dist[n] if dist[n] != INF else -1)
""",
    },
    "course-order": {
        "cpp": CPP_HEADER + """
int main(){ """ + FAST_IO + """
  int n,m; cin>>n>>m; vector<vector<int>> g(n+1); vector<int> indeg(n+1,0);
  for(int i=0;i<m;i++){ int a,b; cin>>a>>b; g[a].push_back(b); indeg[b]++; }
  priority_queue<int, vector<int>, greater<int>> pq; for(int i=1;i<=n;i++) if(!indeg[i]) pq.push(i);
  vector<int> order;
  while(!pq.empty()){ int u=pq.top(); pq.pop(); order.push_back(u); for(int v:g[u]) if(--indeg[v]==0) pq.push(v); }
  if((int)order.size()<n){ cout<<"IMPOSSIBLE\\n"; return 0; }
  string out; for(int i=0;i<n;i++){ out+=to_string(order[i]); out+=(i+1<n?' ':'\\n'); } cout<<out; }
""",
        "python": """
import sys, heapq
d = sys.stdin.buffer.read().split()
n, m = int(d[0]), int(d[1])
g = [[] for _ in range(n + 1)]; indeg = [0] * (n + 1)
for i in range(m):
    a, b = int(d[2+2*i]), int(d[3+2*i])
    g[a].append(b); indeg[b] += 1
pq = [i for i in range(1, n + 1) if indeg[i] == 0]; heapq.heapify(pq); order = []
while pq:
    u = heapq.heappop(pq); order.append(u)
    for v in g[u]:
        indeg[v] -= 1
        if indeg[v] == 0:
            heapq.heappush(pq, v)
print(" ".join(map(str, order)) if len(order) == n else "IMPOSSIBLE")
""",
    },
}

# Correct but too slow: these must get Time Limit Exceeded on the big tests.
SLOW = {
    "range-sums": CPP_HEADER + """
int main(){ int n,q; scanf("%d %d",&n,&q); vector<long long> a(n+1); for(int i=1;i<=n;i++) scanf("%lld",&a[i]);
  while(q--){ int l,r; scanf("%d %d",&l,&r); long long s=0; for(int i=l;i<=r;i++) s+=a[i]; printf("%lld\\n",s); } }
""",
    "find-position": CPP_HEADER + """
int main(){ int n,q; scanf("%d %d",&n,&q); vector<long long> a(n); for(auto&x:a) scanf("%lld",&x);
  while(q--){ long long x; scanf("%lld",&x); int ans=-1; for(int i=0;i<n;i++) if(a[i]==x){ ans=i+1; break; } printf("%d\\n",ans); } }
""",
    "next-greater": CPP_HEADER + """
int main(){ int n; scanf("%d",&n); vector<long long> a(n); for(auto&x:a) scanf("%lld",&x);
  for(int i=0;i<n;i++){ long long r=-1; for(int j=i+1;j<n;j++) if(a[j]>a[i]){ r=a[j]; break; } printf("%lld ",r); } printf("\\n"); }
""",
    "window-max": CPP_HEADER + """
int main(){ int n,k; scanf("%d %d",&n,&k); vector<long long> a(n); for(auto&x:a) scanf("%lld",&x);
  for(int i=0;i+k<=n;i++){ long long m=LLONG_MIN; for(int j=i;j<i+k;j++) m=max(m,a[j]); printf("%lld ",m); } printf("\\n"); }
""",
    "longest-increasing": CPP_HEADER + """
int main(){ int n; scanf("%d",&n); vector<long long> a(n); for(auto&x:a) scanf("%lld",&x); vector<int> dp(n,1); int best=0;
  for(int i=0;i<n;i++){ for(int j=0;j<i;j++) if(a[j]<a[i]) dp[i]=max(dp[i],dp[j]+1); best=max(best,dp[i]); } printf("%d\\n",best); }
""",
}

RECURSIVE_ISLANDS = CPP_HEADER + """
int r,c; vector<string> g;
void dfs(int x,int y){ if(x<0||y<0||x>=r||y>=c||g[x][y]!='#') return; g[x][y]='.'; dfs(x+1,y); dfs(x-1,y); dfs(x,y+1); dfs(x,y-1); }
int main(){ cin>>r>>c; g.resize(r); for(auto&row:g) cin>>row; int n=0;
  for(int i=0;i<r;i++) for(int j=0;j<c;j++) if(g[i][j]=='#'){ n++; dfs(i,j); } cout<<n<<"\\n"; }
"""


@cache
def problem(slug):
    return PACK[slug]()


def judge(slug, language, source, tmp_path):
    p = problem(slug)
    tests = [(t["input"], t["expected"]) for t in p["tests"]]
    return grade(RUNNER, language, source, tests, p["time_limit_ms"], 256, str(tmp_path), p.get("checker", "exact"))


def test_every_pack_problem_has_solutions():
    assert set(SOLUTIONS) == set(PACK)


@pytest.mark.parametrize("slug", list(PACK))
@pytest.mark.parametrize("language", ["cpp", "python"])
def test_reference_solution_is_accepted(slug, language, tmp_path):
    result = judge(slug, language, SOLUTIONS[slug][language], tmp_path)
    assert result.verdict is Verdict.ACCEPTED, (result.verdict, result.failed_test, result.message)


@pytest.mark.parametrize("slug", list(SLOW))
def test_slow_solution_gets_time_limit(slug, tmp_path):
    result = judge(slug, "cpp", SLOW[slug], tmp_path)
    assert result.verdict is Verdict.TIME_LIMIT
    assert result.failed_test > 2  # the samples pass first


def test_deep_recursion_crashes_on_the_huge_island(tmp_path):
    result = judge("count-islands", "cpp", RECURSIVE_ISLANDS, tmp_path)
    assert result.verdict is Verdict.RUNTIME_ERROR
    assert result.failed_test == 5  # passes the four smaller maps, then runs out of stack


def test_practice_arena_uses_pack_problems():
    assert {slug for _, slug in PRACTICE_CONTEST["problems"]} <= set(PACK)


def test_practice_arena_is_open_on_a_fresh_server(client):
    arena = client.get("/api/contests/practice-arena").json()
    assert arena["state"] == "running"
    assert [p["label"] for p in arena["problems"]] == ["A", "B", "C", "D", "E"]


def test_all_21_problems_are_listed(client):
    slugs = [p["slug"] for p in client.get("/api/problems").json()]
    assert set(PACK) <= set(slugs) and len(set(slugs)) >= 21
