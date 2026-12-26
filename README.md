# JudgeBox

A self-hosted online judge for college coding clubs and labs. Students solve problems in C++, C or Python and get a verdict in seconds. Teachers add problems and run contests with a live leaderboard, all from the browser.

**Live demo:** _add your link here_ · **Demo login:** _add a guest account here_

<!-- Add a 30-second GIF here: open a problem, submit, see the verdict, open the leaderboard. -->

## The problem

Public judges don't let a college club or lab set private problems, run its own contests, or see how one class is doing. JudgeBox is a judge you host yourself, so you control the problems, the tests and who takes part.

## Features

**For students**
- 21 problems ready on day one (arrays, binary search, stacks, prefix sums, graphs, dynamic programming), each with sample tests (shown) and hidden tests (secret)
- An always-open **Practice Arena** contest, so there's always a live leaderboard to climb
- C++17, C17 and Python 3, in a code editor that keeps your draft
- Verdicts in seconds: Accepted, Wrong Answer, Time / Memory / Output Limit Exceeded, Runtime Error, Compile Error, plus CPU time and peak memory
- **Run** button: try your code on your own input before submitting
- Submission history; click one to load that code back into the editor
- A tick next to every problem you've solved

**For contests**
- Start and end times with a live countdown
- Problems stay secret until the start
- ICPC-style live leaderboard: problems solved, then penalty time (minutes to each solve plus 20 per wrong try)

**For admins (teachers, club leads)**
- Create and edit problems, upload test files, set time and memory limits
- Decimal-answer checker (accepts answers within 0.000001)
- Rejudge every submission after fixing a test
- Plagiarism check: finds copied solutions even when variables are renamed (winnowing, the idea behind MOSS)

**For running it in public**
- Every run happens in a locked-down Docker container
- Rate limit per user, optional invite code for sign-up, automatic HTTPS

## How it works

```mermaid
flowchart LR
    B[Browser] -- "POST /api/submissions" --> A[FastAPI server]
    A -- "202 + id" --> B
    B -- "poll for the verdict" --> A
    A -- "save code" --> D[(PostgreSQL)]
    A -- "enqueue id" --> Q[(Redis queue)]
    Q -- "pull job" --> W[Workers]
    W -- "compile + run each test" --> S[Docker sandbox<br/>no network · CPU, memory,<br/>process and output limits]
    W -- "save verdict" --> D
    C[Caddy HTTPS] --> A
```

The API never runs untrusted code. It saves the submission, puts its id on a queue and replies straight away with `202 Accepted`. A worker picks the job up, runs every compile and test in a fresh container, and saves the verdict. The browser checks back until the verdict is ready. The Run button goes through the same queue and sandbox.

## Tech stack

| Part | Choice | Why |
| --- | --- | --- |
| API | FastAPI (Python) | Typed request validation and automatic docs at `/docs` |
| Database | PostgreSQL + SQLAlchemy 2 | Users, problems, tests, contests and submissions are relational data |
| Queue | Redis + RQ | The API stays fast while workers judge in the background; add workers to scale |
| Sandbox | Docker, one container per run | No network, read-only filesystem, no capabilities, non-root user, process and memory limits |
| Limits | `setrlimit` + `wait4` in a small harness | Exact CPU time and peak memory for each run, measured the same way locally and in Docker |
| HTTPS | Caddy | Free Let's Encrypt certificates, renewed automatically |
| Frontend | Plain HTML, CSS and JavaScript + Monaco editor | No build step; the backend is the point |
| Quality | pytest (134 tests), GitHub Actions, headless-browser walkthrough | Every verdict, rule and page is tested on every push |

## Run it on your laptop (5 minutes)

Needs Linux: on Windows, use WSL (Ubuntu). Code runs as a normal process, so only submit code you trust.

1. Install Python and the compilers:
   ```bash
   sudo apt update && sudo apt install -y python3 python3-venv python3-pip gcc g++
   ```
2. Install the packages:
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-dev.txt
   ```
3. Start the server, making yourself an admin:
   ```bash
   ADMIN_USERNAMES=yourname uvicorn app.main:app --reload
   ```
4. Open http://localhost:8000 and sign up as `yourname`.

## Put it online

[DEPLOY.md](DEPLOY.md) is a step-by-step guide for a free Oracle Cloud or Azure for Students server, with a free web address and HTTPS.

## Tests

```bash
cd backend
pytest -q
```

134 tests cover:
- every verdict (infinite loops, sleeping programs, segfaults, memory hogs, endless output)
- a correct C++ and Python solution for all 21 starter problems, slow solutions timing out, and deep recursion crashing on a huge input
- accounts, admin rights, hidden problems, rate limits and invite codes
- contest visibility, which submissions count, and the leaderboard maths
- the Run button, C, decimal answers, and plagiarism detection
- the Redis queue path and safe retries

CI also builds the sandbox image and checks inside it that C++, C and Python run with the network blocked.

## Performance

Measure your server with the included load tester:

```bash
python ../loadtest/load_test.py --url https://your-domain --users 20 --per-user 5
```

_Fill in your real numbers:_ **[N]** submissions, median verdict **[X] s**, p95 **[Y] s**, **[Z]** submissions per minute with **[W]** workers.

## API

Interactive docs are at `/docs` when the server is running.

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/auth/register`, `/api/auth/login` | Sign up (with invite code if required), log in |
| GET | `/api/problems`, `/api/problems/{slug}` | Problem list with your solved ticks; one problem with samples |
| POST | `/api/submissions` | Submit code (optionally inside a contest); returns `202` with an id |
| GET | `/api/submissions/{id}`, `/api/submissions` | One submission with its code; your history |
| POST, GET | `/api/runs`, `/api/runs/{id}` | The Run button |
| GET | `/api/contests`, `/api/contests/{slug}`, `.../leaderboard` | Contests, one contest, live leaderboard |
| * | `/api/admin/...` | Problems, tests, rejudge, contests, plagiarism, stats (admins only) |

## Security model

Each run gets a fresh container with:

- `--network none`
- `--read-only`, with only the submission folder and a small `/tmp` writable
- `--cap-drop ALL` and `no-new-privileges`
- `--user 65534` ("nobody")
- `--pids-limit 64`, which stops fork bombs
- a cgroup memory limit, plus CPU, memory and output limits from `setrlimit`

Passwords are hashed with salted PBKDF2. Hidden problems and other people's submissions return 404, not 403, so nobody can probe what exists.

**Known trade-off:** the worker mounts the Docker socket so it can start sandbox containers, which gives it root-level access to the host. Run JudgeBox on its own server, or move to rootless Docker or gVisor.

## What's next

- WebSockets instead of polling for the live leaderboard
- Database migrations with Alembic
- More languages (Java needs its own memory handling)
- Special judges for problems with many correct answers

## Project layout

```
backend/
  app/
    main.py          starts the app and connects the routes
    routes/          accounts, problems, submissions + runs, contests, admin
    models.py        database tables
    schemas.py       request and response shapes
    auth.py          passwords, login tokens, admin rights
    contests.py      who sees what, and the leaderboard maths
    plagiarism.py    winnowing fingerprints
    jobs.py          sends work to the queue
    worker.py        the jobs a worker runs
    seed.py          loads the starter problems and the Practice Arena on first start
    problem_pack.py  fifteen classic problems with generated tests
    judge/
      harness.py     compiles/runs one program and measures it (runs inside the sandbox)
      runner.py      LocalRunner and DockerRunner
      grader.py      turns run results into a verdict or an output
      verdicts.py    verdict names and output checkers
    static/          the web app (index.html, style.css, app.js)
  tests/             134 tests
sandbox/Dockerfile   image every submission runs in
loadtest/            load tester
docker-compose.yml   database, queue, API, workers, Caddy
Caddyfile            HTTPS setup
DEPLOY.md            step-by-step deployment guide
```
