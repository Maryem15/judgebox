# Deploying JudgeBox

At the end of this guide, JudgeBox runs at `https://your-name.duckdns.org` with HTTPS, a sandbox for every submission, and automatic restarts. It takes about an hour the first time.

**What you need:** the project on GitHub, a free server (Part 2A or 2B), and a free web address (Part 3).

**No card and no server yet?** [DEPLOY-FREE.md](DEPLOY-FREE.md) puts JudgeBox online for free on Render and Neon, with the WebAssembly sandbox. Come back here when you have a server.

Every command goes in the **Ubuntu (WSL) window** on your laptop, unless it says "on the server".

---

## Part 1: Put the code on GitHub

Skip this if the repo is already on GitHub.

1. Set up Git and log in:
   ```bash
   git config --global user.name "Your Name"
   git config --global user.email "your-github-email"
   sudo apt install -y gh
   gh auth login
   ```
   Choose **GitHub.com → HTTPS → Login with a web browser**.
2. Create the repo and push:
   ```bash
   cd ~/judgebox
   git init -b main
   git add .
   git commit -m "JudgeBox: online judge with sandbox, contests and admin"
   gh repo create judgebox --public --source=. --push
   ```
3. Open the repo's **Actions** tab on GitHub. Both jobs should turn green.

## Part 2: Make an SSH key (once)

This lets you log in to the server without a password.

```bash
ssh-keygen -t ed25519 -C judgebox
```
Press **Enter** three times. Then show the public key, which you'll paste into the cloud website:
```bash
cat ~/.ssh/id_ed25519.pub
```

Now pick **one** server option.

## Part 2A: Oracle Cloud (free forever, needs a credit card)

1. Sign up at **cloud.oracle.com/free**. It asks for a credit card to check your identity; there's a temporary hold, not a charge. Pick a home region near you (for example India South or India West). You can't change it later.
2. Go to **Menu → Compute → Instances → Create instance**.
   - **Image:** Canonical Ubuntu 24.04
   - **Shape:** Ampere → `VM.Standard.A1.Flex`, **2 OCPUs, 12 GB memory** (inside the free limit)
   - **Networking:** keep the defaults, with **Assign a public IPv4 address** on
   - **Add SSH keys:** paste the key from Part 2
   - Click **Create**. If it says "Out of capacity", try another availability domain or try again later.
3. Copy the instance's **Public IP address**.
4. Open the web ports in Oracle's network:
   - On the instance page, click the **subnet**, then the **Default Security List**, then **Add Ingress Rules**
   - Source CIDR `0.0.0.0/0`, IP protocol TCP, destination port `80`. Save.
   - Do the same again for port `443`.
5. Log in to the server:
   ```bash
   ssh ubuntu@YOUR_PUBLIC_IP
   ```
   Type `yes` the first time.
6. **On the server**, open the same ports in the server's own firewall. Oracle's Ubuntu image blocks them by default.
   ```bash
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save
   ```

## Part 2B: Azure for Students (no card, needs your college email)

1. Sign up at **azure.microsoft.com/free/students** with your college email. You get $100 of credit.
2. In the Azure portal, go to **Virtual machines → Create → Azure virtual machine**.
   - **Image:** Ubuntu Server 24.04 LTS
   - **Size:** at least 2 GB of memory; 4 GB is more comfortable. If a size isn't available, try another region.
   - **Authentication:** SSH public key, username `azureuser`, **Use existing public key**, and paste the key from Part 2
   - **Inbound ports:** tick **SSH (22), HTTP (80), HTTPS (443)**
   - Click **Review + create**, then **Create**.
3. Copy the VM's **Public IP address**.
4. Log in:
   ```bash
   ssh azureuser@YOUR_PUBLIC_IP
   ```
The VM uses your credit while it runs. Check **Cost Management** in the portal now and then.

## Part 3: A free web address

1. Go to **duckdns.org** and sign in with GitHub or Google.
2. Type a name, e.g. `judgebox-maryam`, and click **add domain**.
3. Put your server's **public IP** in the **current ip** box and click **update ip**.

Your address is now `judgebox-maryam.duckdns.org`.

## Part 4: Install and start JudgeBox (on the server)

1. Install Docker:
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER
   exit
   ```
   Then log back in with the same `ssh` command as before. The `exit` lets the new Docker permission take effect.
2. Download the project. Replace `YOUR-GITHUB-NAME`:
   ```bash
   git clone https://github.com/YOUR-GITHUB-NAME/judgebox.git
   cd judgebox
   ```
3. Build the sandbox image (a few minutes):
   ```bash
   docker build -t judgebox-sandbox -f sandbox/Dockerfile .
   ```
4. Create the settings file:
   ```bash
   cp .env.example .env
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   nano .env
   ```
   The two `python3` lines print two random strings. In the editor that opens:
   - `SECRET_KEY=` paste the first random string
   - `POSTGRES_PASSWORD=` paste the second
   - `DOMAIN=` your address, e.g. `judgebox-maryam.duckdns.org`
   - `ADMIN_USERNAMES=` the username you'll sign up with, e.g. `maryam`
   - `SIGNUP_CODE=` a code to share with your class, e.g. `CIT2027` (or leave empty)

   Save with **Ctrl + O**, then **Enter**, then exit with **Ctrl + X**.
5. Start everything:
   ```bash
   docker compose --profile prod up -d --build
   docker compose ps
   ```
   All five services (db, redis, api, worker, caddy) should say **running** or **Up**.
6. Open `https://judgebox-maryam.duckdns.org`. The first visit can take up to a minute while Caddy gets the HTTPS certificate.

## Part 5: First-time setup (in the browser)

1. **Sign up** with the username from `ADMIN_USERNAMES` (plus the invite code, if you set one). The **Admin** tab appears.
2. **Check the sandbox.** Submit these to **A + B** in C++:
   - `int main(){ while(true); }` → **Time Limit Exceeded**
   - `#include <cstring>` + `int main(){ size_t n = size_t(1) << 30; char* volatile p = new char[n]; std::memset(p, 1, n); }` → **Memory Limit Exceeded**
   - a correct solution → **Accepted**
3. **Add your own problem:** Admin → **New problem** → save → add tests (tick **Sample** for the ones students should see).
4. **Run a contest:** Admin → Contests → **New contest**. Untick "Show in the problem list" on its problems, so they stay secret until the start.

## Day-to-day

| To... | Run this on the server, inside `judgebox` |
| --- | --- |
| See what the worker is doing | `docker compose logs -f worker` |
| Handle more submissions at once | `docker compose --profile prod up -d --scale worker=3` |
| Apply changes to `.env` | `docker compose --profile prod up -d` |
| Update to the newest code on GitHub | `git pull && docker build -t judgebox-sandbox -f sandbox/Dockerfile . && docker compose --profile prod up -d --build` |
| Back up the database | `docker compose exec db pg_dump -U judgebox judgebox > backup-$(date +%F).sql` |
| Stop everything | `docker compose --profile prod down` (your data stays) |

**Measure performance for your resume** (from your laptop, in `~/judgebox/backend` with the virtual environment active):
```bash
python ../loadtest/load_test.py --url https://judgebox-maryam.duckdns.org --users 20 --per-user 5 --invite-code CIT2027
```

## If something goes wrong

| Problem | Fix |
| --- | --- |
| The site doesn't load at all | Check ports 80 and 443 are open (on Oracle: **both** the security list and the `iptables` step). Check DuckDNS has the right IP: `ping judgebox-maryam.duckdns.org`. |
| Browser warns the connection isn't secure | Wait a minute, then reload. Still failing? `docker compose logs caddy`. |
| Every submission says Internal Error or Compile Error | The sandbox image is missing. Do Part 4, step 3, then `docker compose restart worker`. |
| `permission denied` running docker | You skipped the `exit` and log back in from Part 4, step 1. |
| Forgot to make yourself admin | Fix `ADMIN_USERNAMES` in `.env`, then `docker compose --profile prod up -d`. |

## Security notes

- Keep `SIGNUP_CODE` set when you only want your class or club on it.
- The worker can start Docker containers, which is powerful. Use this server only for JudgeBox.
- Never share `.env` or put it on GitHub.
