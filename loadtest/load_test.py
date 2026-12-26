"""Measure how fast JudgeBox judges when many people submit at once.

Creates throwaway users, has them all submit a correct A + B solution at the same time,
waits for every verdict, and prints the numbers to put in your README and resume.

Usage (from the backend folder, with the virtual environment active):
    python ../loadtest/load_test.py --url http://localhost:8000 --users 20 --per-user 5
    python ../loadtest/load_test.py --url https://your-domain --users 40 --per-user 5 --invite-code CLUB2027

Keep --per-user at or below SUBMIT_RATE_PER_MINUTE (10 by default), or the rate limit kicks in.
"""

import argparse
import statistics
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

SOURCE = "a, b = map(int, input().split())\nprint(a + b)\n"
lock = threading.Lock()


def one_user(base: str, per_user: int, invite_code: str, results: list, failures: list) -> None:
    creds = {"username": f"load_{uuid.uuid4().hex[:10]}", "password": "load-test-password"}
    with httpx.Client(base_url=base, timeout=60) as client:
        client.post("/api/auth/register", json=creds | {"invite_code": invite_code}).raise_for_status()
        token = client.post("/api/auth/login", json=creds).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        for _ in range(per_user):
            started = time.perf_counter()
            response = client.post(
                "/api/submissions",
                json={"problem_slug": "a-plus-b", "language": "python", "source": SOURCE},
                headers=headers,
            )
            if response.status_code != 202:
                with lock:
                    failures.append(f"{response.status_code}: {response.text[:80]}")
                continue
            submission_id = response.json()["id"]
            while True:
                result = client.get(f"/api/submissions/{submission_id}", headers=headers).json()
                if result["status"] == "done":
                    break
                time.sleep(0.2)
            with lock:
                results.append((time.perf_counter() - started, result["verdict"]))


def main() -> None:
    parser = argparse.ArgumentParser(description="JudgeBox load test")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--per-user", type=int, default=5)
    parser.add_argument("--invite-code", default="")
    args = parser.parse_args()

    results: list[tuple[float, str]] = []
    failures: list[str] = []
    print(f"{args.users} users x {args.per_user} submissions against {args.url} ...")
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.users) as pool:
        jobs = [
            pool.submit(one_user, args.url.rstrip("/"), args.per_user, args.invite_code, results, failures)
            for _ in range(args.users)
        ]
        for job in jobs:
            job.result()  # re-raise any error, e.g. a wrong invite code
    elapsed = time.perf_counter() - started

    if len(results) < 2:
        print("Not enough results. Failures:", failures)
        return
    times = sorted(t for t, _ in results)
    accepted = sum(v == "Accepted" for _, v in results)
    p95 = statistics.quantiles(times, n=100)[94]
    print()
    print(f"Submissions judged : {len(results)}  ({accepted} accepted, {len(failures)} refused)")
    print(f"Verdict time       : median {statistics.median(times):.2f} s, p95 {p95:.2f} s, max {times[-1]:.2f} s")
    print(f"Throughput         : {len(results) / elapsed * 60:.0f} submissions per minute")
    print(f"Total time         : {elapsed:.1f} s")
    if failures:
        print("First refusals     :", failures[:3])


if __name__ == "__main__":
    main()
