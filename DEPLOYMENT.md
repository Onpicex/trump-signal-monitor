# Deployment Notes

## Server

Current deployment target:

```text
SSH target: user@your-server
Remote path: ~/trump-signal-monitor
Container dashboard bind: 0.0.0.0:8080
Public dashboard bind: 0.0.0.0:18080 on the server
Public dashboard URL: http://your-server-ip:18080
Container name: trump-signal-monitor
```

Port note:

```text
DASHBOARD_PORT=8080 is the in-container FastAPI port.
DASHBOARD_HOST_PORT=18080 is the host / public port mapped by Docker Compose.
```

## Access Dashboard

The dashboard is not exposed publicly. Use an SSH tunnel:

```bash
ssh -L 8080:127.0.0.1:18080 user@your-server
```

Then open:

```text
http://127.0.0.1:8080
```

## Public Dashboard Access

Recommended public access is HTTPS through a reverse proxy or a tunnel. The app has
Basic Auth and CSRF protection, but plain HTTP still exposes Basic Auth credentials
on the network.

For public access, the server `.env` must explicitly set:

```env
DASHBOARD_BIND_HOST=0.0.0.0
DASHBOARD_HOST_PORT=18080
DASHBOARD_BASIC_AUTH_USER=admin
DASHBOARD_BASIC_AUTH_PASSWORD=<strong-password>
```

Then restart:

```bash
ssh user@your-server 'cd ~/trump-signal-monitor && sudo docker compose up -d'
```

Open this port in the cloud provider security group:

```text
TCP 18080
```

Public URL:

```text
http://your-server-ip:18080
```

Without a domain, this is HTTP, not HTTPS. Do not reuse this password anywhere else.

Recommended HTTPS options:

```text
1. Point a domain to the server and put Caddy or Nginx in front of 127.0.0.1:18080.
2. Use Cloudflare Tunnel / Tailscale Funnel and keep Docker bound to localhost.
3. Keep public access closed and use the SSH tunnel in the previous section.
```

## Server Commands

Check status:

```bash
ssh user@your-server 'cd ~/trump-signal-monitor && sudo docker compose ps'
```

View logs:

```bash
ssh user@your-server 'cd ~/trump-signal-monitor && sudo docker compose logs -f --tail=200'
```

Restart:

```bash
ssh user@your-server 'cd ~/trump-signal-monitor && sudo docker compose restart'
```

Stop:

```bash
ssh user@your-server 'cd ~/trump-signal-monitor && sudo docker compose down'
```

Update after local code changes:

```bash
rsync -az --delete --exclude ".env" --exclude ".venv" --exclude "__pycache__" --exclude "runtime" ./ user@your-server:~/trump-signal-monitor/
ssh user@your-server 'cd ~/trump-signal-monitor && sudo docker compose build && sudo docker compose up -d'
```

## Telegram Configuration

Edit the server environment file:

```bash
ssh user@your-server 'nano ~/trump-signal-monitor/.env'
```

Set:

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Then restart:

```bash
ssh user@your-server 'cd ~/trump-signal-monitor && sudo docker compose restart'
```

## Current MVP Status

Implemented:

```text
FastAPI dashboard
SQLite persistence
WhiteHouse sitemap collector
Truth Social official page collector
Truth Social third-party API adapter hook
YouTube RSS collector
GovInfo API collector hook
SEC EDGAR collector
Market data auxiliary collector
Entity matching
S/A/B signal rules
Telegram notifier
Docker Compose deployment
```

Not yet configured:

```text
Truth Social third-party API endpoint/key
Optional transcription queue
```

Market data uses the default no-key Stooq CSV provider unless overridden:

```env
MARKET_DATA_PROVIDER=stooq
MARKET_DATA_BASE_URL=https://stooq.com/q/l/
MARKET_DATA_MOVE_THRESHOLD_PCT=3.0
MARKET_DATA_VOLUME_THRESHOLD=5000000
```

Crypto asset monitoring uses a separate asset universe and does not depend on SEC
listed-company discovery:

```env
CRYPTO_ASSETS_PATH=/app/data/crypto_assets.yaml
```

Manage the active crypto assets from:

```text
http://your-server-ip:18080/crypto-assets
```

Formal crypto Telegram alerts require a Trump-personal source and context validation.
Auxiliary sources do not create crypto alerts by themselves.

## Maintenance

Runtime data is stored under `/app/runtime` in the container and `./runtime` on
the server.

```env
BACKUP_DIR=/app/runtime/backups
BACKUP_RETENTION_DAYS=14
COLLECTOR_RUN_RETENTION_DAYS=30
DISCOVERY_LOG_RETENTION_DAYS=30
```

The app writes a SQLite backup daily at 03:30 Beijing time and prunes runtime
history daily at 04:00 Beijing time.

## Optional Quote Translation

Telegram alerts can include a Simplified Chinese translation of the quote snippet.

Set DeepSeek translation in `.env`:

```env
TRANSLATION_PROVIDER=deepseek
TRANSLATION_API_BASE_URL=https://api.deepseek.com
TRANSLATION_API_KEY=
DEEPSEEK_API_KEY=
TRANSLATION_MODEL=deepseek-v4-flash
```

If translation is not configured, alerts still include the original quote.
