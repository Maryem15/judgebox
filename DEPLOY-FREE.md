# Deploying JudgeBox for free (no card, no server)

At the end of this guide, JudgeBox runs at `https://judgebox-xxxx.onrender.com`, online all the time, for ₹0. It takes about 30 minutes, most of it waiting for the first build.

**How:** the website and the judge run on Render's free plan, and the database on Neon's free plan. Neither needs a credit card. Submissions run in JudgeBox's **WebAssembly sandbox** (`backend/app/judge/wasm.py`) instead of Docker, because free plans don't allow Docker.

**What's different from your own server (DEPLOY.md):**

| | Free plan (this guide) | Own server (DEPLOY.md) |
| --- | --- | --- |
| Cost | ₹0, no card | Free, but needs a card (Oracle) or student approval (Azure) |
| Sandbox | WebAssembly | Docker |
| Judging time | About 5–20 seconds per submission (the free plan has a tenth of a CPU) | 1–2 seconds |
| After 15 quiet minutes | Goes to sleep; the next visit takes about a minute | Always awake |
| Memory limit | At most 192 MB per program | As set per problem |
| C++ | No exceptions or threads | Everything |

Verdicts stay fair on the slow free machine: the WebAssembly sandbox counts instructions instead of seconds, so the same code always gets the same time.

---

## Part 1: Put the new version on GitHub

In Ubuntu, in your `judgebox` folder:

```bash
git add .
git commit -m "WebAssembly sandbox and free deployment"
git push
```

On GitHub, open the **Actions** tab and wait for all four jobs to turn green. The new ones, **wasm-sandbox** and **free-image**, build the exact image Render will run and judge C++, C and Python through it.

## Part 2: A free database on Neon

1. Go to **neon.tech** and click **Sign up**. Choose **Continue with GitHub** (use the same GitHub account).
2. Create a project:
   - **Project name:** `judgebox`
   - **Region:** **AWS Asia Pacific 1 (Singapore)** (close to India, and to the Render region below)
   - Click **Create project**.
3. On the project page, click **Connect**. In the box that opens:
   - Turn **Connection pooling** **off**.
   - Copy the connection string. It looks like `postgresql://neondb_owner:...@ep-...ap-southeast-1.aws.neon.tech/neondb?sslmode=require`.
4. Keep it somewhere safe for Part 3. It contains the database password: don't post it anywhere or put it on GitHub.

## Part 3: The website on Render

1. Go to **render.com** and click **Get Started**. Choose **GitHub** and sign in as **Maryem15**.
2. When Render asks to install on GitHub, choose **Only select repositories → judgebox**.
3. In the Render dashboard, click **New → Blueprint**.
4. Pick the **judgebox** repository. Render reads `render.yaml` from it and shows one service, `judgebox`, on the **Free** plan.
5. It asks for three values:
   - **DATABASE_URL:** paste the Neon connection string from Part 2.
   - **ADMIN_USERNAMES:** the username you'll sign up with, e.g. `maryam`.
   - **SIGNUP_CODE:** leave empty so anyone can try it (recruiters too), or set a code for your class.
6. Click **Apply** (or **Deploy Blueprint**).
7. The first build takes about 10–15 minutes: it downloads the compiler and Python for WebAssembly and prepares them. Click the service, then **Logs**, to watch. It's ready when the logs show `Application startup complete`.
8. Your address is at the top of the service page: `https://judgebox-xxxx.onrender.com`.

If Render asks for card details, that's Render's occasional fraud check, not a charge. If you'd rather not, stop here and tell me: the same image can go on another free host.

## Part 4: First-time setup

1. Open your address. If it shows a loading page, wait about a minute: the free plan wakes up.
2. **Sign up** with the username from `ADMIN_USERNAMES`. The **Admin** tab appears.
3. Open **A + B**. Under the editor it says *Runs in a WebAssembly sandbox*.
4. **Check the sandbox** with three C++ submissions to A + B. Each takes about 5–20 seconds on the free plan:
   - `int main(){ while(true); }` → **Time Limit Exceeded**
   - `#include <vector>` + `int main(){ std::vector<long long> v; for(;;) v.push_back(1); }` → **Memory Limit Exceeded**
   - a correct solution → **Accepted**
5. Open **Contests**: the **Practice Arena** is already running.

You can also check everything from Ubuntu in one go (it creates a throwaway `smoke_...` account, and only works while `SIGNUP_CODE` is empty):

```bash
python3 backend/scripts/smoke_test.py https://judgebox-xxxx.onrender.com
```

## Part 5: Show it off

1. On GitHub, open the repo, click the ⚙️ next to **About**, paste your address into **Website**, and save.
2. In `README.md`, replace `_add your link here_` with your address, then commit and push.
3. Put the link on your resume and LinkedIn, with one line: *"Runs on a free plan, so the first visit may take a minute to wake up."*

---

## Day to day

| To... | Do this |
| --- | --- |
| Update the site | `git push`. Render rebuilds and redeploys by itself (5–10 minutes). |
| See what's happening | Render → your service → **Logs** |
| Restart it | Render → your service → **Manual Deploy → Restart service** |
| Change a setting (invite code, admins) | Render → your service → **Environment**, edit, **Save changes** |
| Look at the database | Neon → your project → **Tables** |

## If something goes wrong

| Problem | Fix |
| --- | --- |
| Build fails in Render | Open **Logs** for the failed deploy and send me the last 30 lines. Check the GitHub **Actions** tab too: **free-image** builds the same image. |
| `Application startup complete` never appears | Usually a wrong `DATABASE_URL`. Copy it again from Neon (pooling off) and paste it under **Environment**. |
| Page loads forever | It's waking up. Wait a minute and refresh. |
| Every verdict says Internal Error | Send me the **Logs** lines from around a submission. |
| A submission was stuck on "judging" when the site restarted | Nothing to do: after a restart, JudgeBox finishes unfinished submissions by itself. Refresh the page after a minute. |
| Logs show `WebAssembly sandbox ready in ... s` | Good: that's the start-up check. Each restart compiles and runs one tiny program per language before taking real submissions. |
| "That invite code is wrong" | Check `SIGNUP_CODE` under **Environment**. |

## Limits of the free plans

- **Render:** 750 free hours a month, enough for one service all month. Sleeps after 15 minutes without visitors.
- **Neon:** a small database that pauses when idle and wakes in under a second. JudgeBox's 21 problems use about 60 MB. JudgeBox also keeps each problem's tests in memory between submissions, so judging doesn't use up Neon's monthly transfer.

When Azure (through the GitHub Student Pack) or an Oracle server comes through, DEPLOY.md moves JudgeBox to its own machine with the Docker sandbox: faster judging, no sleeping, and no C++ limits.
