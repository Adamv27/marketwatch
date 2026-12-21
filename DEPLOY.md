# Deploying the backend

The backend runs with Docker Compose: one gunicorn worker plus MongoDB.

## First time on the VM

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
git clone <repo-url> marketwatch && cd marketwatch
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
