# Operations and verification

## Hosting configuration

[compose.deploy.yaml](../compose.deploy.yaml) is an optional override for a separate installation with fresh volumes, restart policies, secure cookies and a required database password. Store a random hex password in a secret manager as `FACET_DB_PASSWORD` before first boot. Changing it later requires a coordinated database password rotation. Validate without starting services using `docker compose -f docker-compose.yml -f compose.deploy.yaml config --quiet`.

The web port stays on loopback. [ops/Caddyfile](../ops/Caddyfile) is a host-side reverse proxy template using `FACET_DOMAIN` and the same `FACET_PORT` as Compose. Secure cookies require HTTPS. Before public access, configure DNS, TLS, request limits, backup and restore, and access controls for guest analytics and debug endpoints. The local checks cover Compose startup and proxy configuration syntax. Public hosting and real-user testing are pending.


Set `SEARCH_EXPERIMENT=true` when starting Compose to enable a signed-in hybrid versus adaptive comparison. The gateway assigns each account to one group. It records the product IDs shown and the first result opened within an hour. The admin analytics view reports search-level click rates over 30 days. Guest searches are excluded. No real-user lift has been measured.

To add local monitoring, use the following command from the repository root.

```sh
docker compose -f docker-compose.yml -f compose.monitor.yaml up --build -d --wait
```

[Grafana](http://localhost:3001/d/facet) displays request rates, p95, failures and service availability from [Prometheus](http://localhost:9090). [Jaeger](http://localhost:16686) connects gateway requests with FastAPI spans. The monitoring ports are loopback-only. Use the same pair of Compose files with `down` to stop them.

## Verification

With a fresh demo running, execute `python3 scripts/smoke.py` from the repository root. It checks pagination, budget filtering, cache reuse, model inference, comparison, recommendations, analytics, security headers and direct navigation without replacing catalog data. Run `node scripts/ui_check.mjs` (Node 22 or later and Chrome) to drive search, comparison and the decision lab in a real browser. It fails on console errors and Content-Security-Policy violations.

[GitHub Actions](../.github/workflows/ci.yml) runs the following checks on pushes and pull requests.

| Area | Command from the indicated directory |
| --- | --- |
| React client · Node 24 | `cd client && npm ci && npm test && npm run lint && npm run build` |
| Express gateway · Node 24 | `cd server && npm ci && npm test` (set `TEST_ACCOUNTS_URL` to a disposable PostgreSQL database for the account tests) |
| Search service · Python 3.12 and `requirements-test.txt` | `cd ai-service && pip install ruff==0.17.8 && ruff check . && python -m pytest -q` |
| Compose application | `docker compose up --build -d --wait && python3 scripts/smoke.py` |

The database integration tests require a disposable PostgreSQL database in `TEST_CATALOG_DATABASE_URL` and a local Qdrant port in `TEST_QDRANT_PORT`. Tests that need those resources skip when they are absent. CI supplies both.


Run `python3 scripts/recovery.py` to create a separate disposable stack, interrupt publication and verify recovery, rollback, role restrictions, wishlist persistence and click deduplication. It removes its own containers and volumes on exit. The [recorded drill](../benchmarks/recovery.json) completed publication on attempt two, then checked 40 searches with eight concurrent clients against the demo. This is a correctness test.
