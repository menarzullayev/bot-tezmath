# Deploy notes: standard 0007 observability

What changes on a server when these services are deployed.

## Loopback probe ports (one port per service, 0008.22)

| Service | Before | Now |
|---|---|---|
| ai-solver | 8081 | 9121 |
| notification | 8080 | 9122 |
| renderer | 9001 | 9123 |
| payment | 9002 | 9124 |
| admin-panel | 9003 | 9125 |
| bot-gateway (probes) | 8081 | 9120 |

The probes listen on `127.0.0.1` only. Public API ports (renderer 8001, payment 8002, admin-panel 8003) and the gateway webhook port (8080) are unchanged. `docker-compose.yml`, `infrastructure/nginx/nginx.conf` and `infrastructure/prometheus/prometheus.yml` reference only the public ports, so they need no change. A dashboard or a local scraper that reads a probe port must move to the new value.

## Renamed metric

- `renderer_up` is now `renderer_store_up`: 1 when the last object store answer was below 500.

## Healthchecks.io

- Set `HC_PING_KEY` only. The check names are fixed per process: `bot-tezmath-<service>` (for example `bot-tezmath-renderer`, `bot-tezmath-bot-gateway`). `HC_SLUG` is an optional override.
- Each process sends `/start` at startup, then one check per minute: `ok` while ready, `/fail` when not. Without a key nothing is sent.
- Readiness: the database answers `SELECT 1` within 2 s (ai-solver, notification, payment, admin-panel, bot-gateway). The renderer has no database; it is ready when the object store answers below 500 (a 403 means the store is up).
- The bot-gateway also needs a successful `getMe` within the last 5 minutes to be ready.

## Minimum SHA and not deployed

- Not deployed by this change. Minimum SHA for the first deploy: the merge commit of the observability PR.
