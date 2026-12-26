"""Check a running JudgeBox from the outside: sign up, then submit C++, C and Python.

    python scripts/smoke_test.py http://localhost:8000

Creates a throwaway account (smoke_xxxxxx). Exits non-zero if anything is wrong.
"""

import json
import sys
import time
import urllib.error
import urllib.request
import uuid

SOLUTIONS = {
    "cpp": "#include <bits/stdc++.h>\nusing namespace std;\nint main(){ long long a,b; cin>>a>>b; cout<<a+b<<\"\\n\"; }\n",
    "c": "#include <stdio.h>\nint main(void){ long long a,b; if(scanf(\"%lld %lld\",&a,&b)!=2) return 1; printf(\"%lld\\n\",a+b); return 0; }\n",
    "python": "a, b = map(int, input().split())\nprint(a + b)\n",
}


def call(base, method, path, body=None, token=None, timeout=60):
    request = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body else None)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read() or b"null")


def main() -> None:
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"
    for _ in range(120):  # a sleeping free server can take a minute to wake up
        try:
            call(base, "GET", "/healthz", timeout=10)
            break
        except (urllib.error.URLError, OSError):
            time.sleep(2)
    else:
        sys.exit("the server never answered /healthz")
    config = call(base, "GET", "/api/config")
    print("sandbox:", config["sandbox"])
    creds = {"username": f"smoke_{uuid.uuid4().hex[:6]}", "password": "smoke-test-password"}
    if config["signup_code_required"]:
        sys.exit("this server needs an invite code; run the smoke test where SIGNUP_CODE is empty")
    call(base, "POST", "/api/auth/register", creds)
    token = call(base, "POST", "/api/auth/login", creds)["access_token"]
    failed = False
    for language, source in SOLUTIONS.items():
        started = time.monotonic()
        submission = call(base, "POST", "/api/submissions", {"problem_slug": "a-plus-b", "language": language, "source": source}, token)
        while True:
            time.sleep(1)
            result = call(base, "GET", f"/api/submissions/{submission['id']}", token=token)
            if result["status"] == "done":
                break
            if time.monotonic() - started > 300:
                sys.exit(f"{language}: still judging after 5 minutes")
        took = time.monotonic() - started
        print(f"{language:7s} {result['verdict']:20s} {result['time_ms']} ms  (judged in {took:.1f} s)")
        failed |= result["verdict"] != "Accepted"
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
