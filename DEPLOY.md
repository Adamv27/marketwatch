# Deploying the backend

The backend runs with Docker Compose: one gunicorn worker plus MongoDB.

## First time on the VM

These steps are for Debian 12 (bookworm), the default GCP image.

### 1. Install Docker and the Compose plugin

Debian's own `docker-compose` package is v1 and can't read this compose file (it needs Compose 2.24+),
so install Docker from Docker's apt repository:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo docker compose version   # should print v2.x
```

### 2. Get the code

If the repo is private, give the VM a read-only deploy key:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub   # add under GitHub repo Settings -> Deploy keys (read-only)
```

```bash
git clone git@github.com:Adamv27/marketwatch.git && cd marketwatch
```

### 3. Point a domain at the VM

Caddy serves the API over HTTPS and gets the certificate from Let's Encrypt automatically, which needs a
domain name. Reserve a static external IP for the VM (see the note at the end of "Updating"), then add a DNS
`A` record such as `api.example.com` pointing at it. Without a domain of your own, `<ip-with-dashes>.sslip.io`
(e.g. `34-1-2-3.sslip.io`) resolves to that IP and works too.

In GCP, add a firewall rule allowing **TCP 80, TCP 443 and UDP 443 from `0.0.0.0/0`** to the VM.
Let's Encrypt connects to these ports to issue and renew the certificate, so they can't be limited to your IP.
Port 80 only redirects to HTTPS. Remove any old rule for TCP 5000: the backend now listens on localhost only.

### 4. Configure and start

```bash
cat > .env <<EOF
ALPHA_VANTAGE_API_KEY=key1,key2
API_DOMAIN=api.example.com
INTERNAL_API_TOKEN=$(openssl rand -hex 32)
EOF
sudo docker compose --profile backend up -d --build
curl localhost:5000/health
curl https://api.example.com/health   # may take a minute while Caddy gets the certificate
```

- `API_DOMAIN`: the domain from step 3. `deploy/deploy.sh` refuses to deploy without it.
- `INTERNAL_API_TOKEN`: lets `deploy/deploy.sh` check and restart the scraper. Keep it secret: it works like a
  login. Values shorter than 32 characters are ignored.

Every route except `/health` requires a Supabase access token (`backend/utils/auth.py`). The Supabase URL and
publishable key are in `backend/utils/supabase.py`. Any user in the Supabase project is accepted, so disable
public sign-ups in Supabase (Authentication → Sign In / Providers) before opening the ports.

## Updating

Push to the `prod` branch and GitHub Actions deploys it (`.github/workflows/deploy.yml`):

```bash
git push origin main:prod
```

The workflow SSHes into the VM with a key that can only run `deploy/deploy.sh`. That script checks out
`origin/prod`, rebuilds, waits for `/health`, and restarts the scraper if it was running before.
Local changes to tracked files on the VM are discarded; `.env` is kept. To deploy by hand, run
`~/marketwatch/deploy/deploy.sh` on the VM.

### One-time setup for automatic deploys

1. **Make a key just for deploys**, on your own computer:
   ```bash
   ssh-keygen -t ed25519 -N "" -C github-actions-deploy -f ~/marketwatch_deploy_key
   ```
2. **On the VM**, get the script and allow that key to run only the script.
   Paste the contents of `~/marketwatch_deploy_key.pub` where shown:
   ```bash
   cd ~/marketwatch && git pull
   echo 'restrict,command="'"$HOME"'/marketwatch/deploy/deploy.sh" <contents of marketwatch_deploy_key.pub>' >> ~/.ssh/authorized_keys
   ```
   Then print the VM's host key line for step 3:
   ```bash
   echo "<vm-external-ip> $(cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"
   ```
3. **In GitHub**, go to Settings → Secrets and variables → Actions:
   - Secrets: `VM_SSH_KEY` = the contents of `~/marketwatch_deploy_key` (the private key);
     `VM_SSH_KNOWN_HOSTS` = the line printed in step 2
   - Variables: `VM_HOST` = the VM's external IP; `VM_USER` = your username on the VM
4. **Test from your computer.** This runs a real deploy of `prod`, so create the branch first:
   ```bash
   git push origin main:prod
   ssh -i ~/marketwatch_deploy_key <vm-user>@<vm-external-ip>
   ```

Port 22 must be reachable from GitHub's runners. GCP's `default` network allows this through the
`default-allow-ssh` rule. If the VM's external IP is ephemeral, reserve it as a static IP so it doesn't
change on a VM stop/start, which would break `VM_HOST`, `VM_SSH_KNOWN_HOSTS` and the DNS record for `API_DOMAIN`.

## Frontend

The frontend is the static site in `docs/`, published by GitHub Pages from the `prod` branch, so pushing to
`prod` deploys it along with the backend: https://marketwatch.adamvinch.com (custom domain set by `docs/CNAME`;
its DNS is a `CNAME` record pointing at `adamv27.github.io`, with the Cloudflare proxy off)

One-time setup: in the GitHub repo, Settings → Pages → Build and deployment, set Source to
"Deploy from a branch", Branch to `prod` and folder to `/docs`. GitHub Pages only publishes from `/` or `/docs`,
which is why the frontend lives there. `docs/.nojekyll` makes GitHub serve the files as they are.

`docs/app.js` calls `https://mwbackend.adamvinch.com` (`PRODUCTION_API_URL`). Opened locally, as a file or from
localhost, it calls `http://localhost:5000` instead. To point it elsewhere, set `window.MARKETWATCH_API_URL`
in a `<script>` placed before `app.js`.

## Notes

- Keep it to **one worker**. The scraper thread and the `/controls` settings live in process memory.
- Mongo is published on `127.0.0.1:27017` only. The backend reaches it at `mongodb://mongo:27017`.
- Logs: `sudo docker compose logs -f backend`
- Local dev is unchanged: `docker compose up -d` starts only Mongo, then run `python main.py`.
- Caddy: config in `deploy/Caddyfile`, logs with `sudo docker compose logs -f caddy`. Certificates are kept in
  the `caddy_data` volume, so restarts don't request new ones.
