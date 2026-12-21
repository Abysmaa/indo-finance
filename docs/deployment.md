# Deployment candidate configuration

No external hosting account was used, no public URL was published and no cost was incurred. The Dockerfile is a proposed reproducible configuration; container execution requires Docker and is reported separately from local Python validation.

```sh
docker build -t indoinvest-sentinel .
docker run --rm -p 8000:8000 indoinvest-sentinel
```

Defaults are controlled synthetic demo, network off, public refresh off, non-root user, one Uvicorn worker, max 32 concurrent connections and healthcheck. The public demo is intentionally read-only with fixed synthetic data. Bind behind a TLS reverse proxy with request/body/rate limits and per-IP quotas before hosting publicly. SQLite/analytics requests are synchronous bounded work; this is a portfolio server, not a multi-tenant high-throughput service.

For a private market installation, mount a writable persistent volume at `/data` and explicitly set `INDOINVEST_DEMO=0 INDOINVEST_NETWORK=1`. Run **one process / one worker / one replica**: ingestion has an in-process coordinator; multi-worker scaling would duplicate jobs and is unsupported. Back up the volume before migrations. Archive cache has four fixed dataset keys, each download limited to 80MB/60 seconds, replaced atomically, TTL six hours except IDX/index archives after the weekday close, when TTL is 30 minutes and pre-close cache is invalidated; SQLite news history is not automatically pruned. Owner should set retention/backups for long-lived hosting.

Keep `INDOINVEST_ALLOW_REFRESH=0` on a public host. If a private authenticated refresh is needed, enable it and supply `INDOINVEST_REFRESH_TOKEN` via a secret manager; POST requires Bearer token and is limited to once/minute per process. The UI does not ask for or store tokens. Never expose a private database or unlicensed source archive in the image, Git or public download directory. Source failures preserve cache and are displayed; demo is never a market fallback.

Deployment steps remaining: owner selects an account and approves any costs, reviews provider/software rights, builds/runs the container, configures TLS/rate limits and persistent storage if needed, verifies restart persistence and health, then performs hosted desktop/mobile smoke tests. The current local preview and Docker configuration are not a deployment claim.
