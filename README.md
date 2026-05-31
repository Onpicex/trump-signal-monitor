# Trump Signal Monitor

MVP monitoring system for Trump-related company mentions.

Rules:

- Formal alerts require Trump himself to directly mention a company, brand, CEO, or ticker.
- Crypto alerts require Trump himself to directly mention a monitored crypto asset, symbol, or crypto topic.
- White House releases, SEC filings, and market data are auxiliary signals only.
- Telegram is the alert destination.
- Dashboard POST actions use CSRF protection, and stored error messages are redacted.

Run locally with Docker:

```bash
cp .env.example .env
docker compose up --build
```

Dashboard:

```text
http://127.0.0.1:8080
```

Port note:

```text
DASHBOARD_PORT=8080 is the container-internal FastAPI port.
DASHBOARD_HOST_PORT=18080 is the server host / public access port when mapped by Docker.
```

On a remote server, access through an SSH tunnel:

```bash
ssh -L 8080:127.0.0.1:8080 user@your-server
```

If port `8080` is already used on the server, set `DASHBOARD_HOST_PORT=18080`
in `.env` and tunnel that port instead:

```bash
ssh -L 8080:127.0.0.1:18080 user@your-server
```

To expose the dashboard publicly, set these in the server `.env`:

```env
DASHBOARD_BIND_HOST=0.0.0.0
DASHBOARD_HOST_PORT=18080
DASHBOARD_BASIC_AUTH_USER=admin
DASHBOARD_BASIC_AUTH_PASSWORD=<strong-password>
```

Then restart Docker Compose. Also open the host port in the cloud security group.
For public access, prefer HTTPS through Caddy, Nginx, Cloudflare Tunnel, or an SSH tunnel. Plain HTTP exposes Basic Auth credentials on the network.

Current public dashboard URL:

```text
http://your-server-ip:18080
```

Maintenance defaults:

```text
SQLite backups: /app/runtime/backups
Backup retention: 14 days
Collector run retention: 30 days
Discovery log retention: 30 days
```

Crypto asset layer:

```text
Default seed file: /app/data/crypto_assets.yaml
Dashboard page: /crypto-assets
Formal Telegram alerts require Trump-personal source + context validation.
Auxiliary sources do not create crypto alerts by themselves.
```
