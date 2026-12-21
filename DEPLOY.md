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
The API has no authentication, so anyone who can reach it can start or stop the scraper and change settings.

## Updating

```bash
git pull && sudo docker compose --profile backend up -d --build
```

## Notes

- Keep it to **one worker**. The scraper thread and the `/controls` settings live in process memory.
- Mongo is published on `127.0.0.1:27017` only. The backend reaches it at `mongodb://mongo:27017`.
- Logs: `sudo docker compose logs -f backend`
- Local dev is unchanged: `docker compose up -d` starts only Mongo, then run `python main.py`.
- Frontend: `app.js` calls port 5000 on whatever host served the page. To point it elsewhere, set
  `window.MARKETWATCH_API_URL` in a `<script>` placed before `app.js`.
