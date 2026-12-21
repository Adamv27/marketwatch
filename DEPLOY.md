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

### 3. Configure and start

```bash
echo "ALPHA_VANTAGE_API_KEY=key1,key2" > .env
sudo docker compose --profile backend up -d --build
curl localhost:5000/health
```

Then add a GCP firewall rule allowing TCP 5000 to the VM, **limited to your own IP**.
Every route except `/health` requires a Supabase access token (`backend/utils/auth.py`). The Supabase URL and
publishable key are in `backend/utils/supabase.py`, so `.env` needs nothing for auth. Any user in the
Supabase project is accepted, so disable public sign-ups in Supabase before opening the port more widely.
The API serves plain HTTP, so put HTTPS in front of it before logging in over the internet.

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
change on a VM stop/start, which would break `VM_HOST`, `VM_SSH_KNOWN_HOSTS` and the port 5000 firewall rule.

## Notes

- Keep it to **one worker**. The scraper thread and the `/controls` settings live in process memory.
- Mongo is published on `127.0.0.1:27017` only. The backend reaches it at `mongodb://mongo:27017`.
- Logs: `sudo docker compose logs -f backend`
- Local dev is unchanged: `docker compose up -d` starts only Mongo, then run `python main.py`.
- Frontend: `app.js` calls port 5000 on whatever host served the page. To point it elsewhere, set
  `window.MARKETWATCH_API_URL` in a `<script>` placed before `app.js`.
