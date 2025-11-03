# Firmo Stream — Millisecond JSON Updater

This mini‑app continuously **refreshes a JSON file** at random millisecond intervals with synthetic **firmographic** data:
- ISO timestamp
- Company name & website
- Industry, business line
- Employee count, revenue range
- HQ city, region, tech stack
- Pain points (derived from industry)
- Intent score

It writes to:
- `data/current.json` — latest snapshot (atomically replaced each update)
- `data/stream.ndjson` — append‑only history of all records

It also serves an HTTP API via **FastAPI**:
- `GET /healthz` — health check
- `GET /current` — latest JSON (same as file)
- `GET /stream?tail=100` — last N records as JSON
- `GET /download/current.json` and `/download/stream.ndjson` — download files

## Run Locally (no Docker)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATA_DIR=./data MIN_MS=5 MAX_MS=50
uvicorn app.app:app --reload --port 8080
```
The files will persist under `./data` and update every **5–50 ms** (randomized).

## Run with Docker
```bash
docker build -t firmo-stream:local .
docker run -it --rm -p 8080:8080 -e MIN_MS=5 -e MAX_MS=50 -v $(pwd)/data:/data firmo-stream:local
```
- Data persists in the bind‑mounted `./data` directory.

Or use **docker compose**:
```bash
docker compose up -d --build
```

## GitHub Actions (CI/CD → GHCR)
A workflow is included at `.github/workflows/ci-cd.yml` that builds and pushes:
- `ghcr.io/<owner>/firmo-stream:latest`
- `ghcr.io/<owner>/firmo-stream:<git-sha>`

### Setup
1. Create a GitHub repo and push this folder.
2. Ensure **GHCR** is enabled on your account/organization.
3. Pushing uses the built‑in `${{ secrets.GITHUB_TOKEN }}` permissions.
4. Edit `docker-compose.yml` image line to your owner name:
   ```yaml
   image: ghcr.io/YOUR_OWNER/firmo-stream:latest
   ```

### Deploy on a server
On your host with Docker:
```bash
docker login ghcr.io -u <your-username> -p <PAT or token>
docker pull ghcr.io/<owner>/firmo-stream:latest
docker run -d --name firmo -p 8080:8080 -v /opt/firmo-data:/data ghcr.io/<owner>/firmo-stream:latest
```
This keeps JSON files **permanently** under `/opt/firmo-data` (or any host path you mount).

## Customization
- Update industries & pain points in `app/painpoints.py`.
- Change update rate with env vars: `MIN_MS` and `MAX_MS`.
- Add fields in the `FirmoRecord` model in `app/app.py`.

## Endpoints quick test
```bash
curl http://localhost:8080/healthz
curl http://localhost:8080/current | jq .
curl 'http://localhost:8080/stream?tail=5' | jq .
```

## Reliability
- Uses **atomic replace** to avoid partial JSON while refreshing.
- A permanent **bind mount** (e.g., `/opt/firmo-data`) ensures files live beyond container restarts.


## Public one-line JSON link
- Endpoint: `/one-line` (text/plain) returns the **entire record on a single line**.
- Examples after deploy:
  - `https://<your-domain-or-render-url>/one-line` → single-line JSON (good for curl/ingest)
  - `https://<your-domain-or-render-url>/download/current.json` → same data as a file

### Fast public deploy options
**Render (simple)**
1. Push this repo to GitHub.
2. In Render, create a **Web Service** from the repo (Docker), set `PORT=8080`.
3. Add a **Persistent Disk** and mount to `/data` so files persist.
4. Once it deploys, use `https://<your-app-onrender>.onrender.com/one-line` as your public URL.

**Fly.io**
```bash
fly launch --no-deploy
# set internal port 8080 in fly.toml, add a volume mounted to /data
fly deploy
```
Public URL: `https://<app>.fly.dev/one-line`

**Docker + Cloudflare Tunnel (no public IP)**
- Run the container on any machine, bind-mount `/data`.
- Point a Cloudflare Tunnel to `http://localhost:8080`.
