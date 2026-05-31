# Trump Signal Monitor Plan

## Document Maintenance

This English plan has a Chinese counterpart:

```text
trump_signal_monitor_plan_zh.md
```

Whenever the monitoring strategy, source list, architecture, dashboard, deployment, or alerting rules change, update both documents in the same change.

## 1. Goal

Build a Linux server-based monitoring system that automatically collects Trump-related market signals and sends Telegram alerts.

The system must not rely on manual app watching, manual social media browsing, or manual video review.

Core rule:

```text
Formal alert = Trump himself + direct mention of company / brand / CEO / ticker + verifiable source
Auxiliary signal = White House release / fact sheet / presidential action / SEC filing / market movement
```

Auxiliary signals can add a company to the watchlist or strengthen context, but they must not trigger a formal trading-level alert by themselves.

## 2. Signal Rules

### 2.1 Formal Signals

Formal alerts are allowed only when one of the following is true:

```text
1. Trump personally posts on Truth Social and mentions a company, brand, CEO, or ticker.
2. Trump personally speaks in an official transcript and mentions a company, brand, CEO, or ticker.
3. GovInfo / WhiteHouse.gov / another verifiable transcript confirms Trump personally said it.
```

Examples:

```text
"Go out and buy a Dell"
"Michael Dell is here"
"Apple is investing..."
"Nvidia is doing a great job"
```

### 2.2 Auxiliary Signals

Auxiliary signals include:

```text
White House release mentions a company
White House fact sheet mentions a company or industry
Presidential action affects a company or industry
SEC filing shows relevant disclosure
Market data shows abnormal movement
```

These signals should be stored and may add entities to the watchlist, but they do not trigger formal alerts without Trump personally naming the entity.

### 2.3 Signal Levels

```text
S level:
Trump directly names a company, brand, or ticker.

A level:
Trump names a CEO or product that maps to a public company.

B level:
White House official material names a company, CEO, or industry.

C level:
Market movement or external filing appears relevant, but Trump has not personally named the entity.
```

Default notification behavior:

```text
S level: send Telegram alert immediately.
A level: send Telegram alert with "mapping/context needs confirmation".
B level: store in watchlist; optional daily summary.
C level: store only; optional daily summary.
```

## 3. Source Strategy

Use official APIs and official pages as much as possible. Avoid second-by-second monitoring and avoid live transcription by default.

Priority:

```text
1. Official APIs
2. Official sitemap / RSS / official page polling
3. Official video metadata
4. Transcription only when necessary
5. Third-party APIs only as adapters or accelerators
```

## 4. Main Signal Sources

### 4.1 Truth Social

Truth Social should use two channels:

```text
Official public API polling + official page polling
Third-party APIs remain optional backup channels
```

Purpose:

```text
Capture Trump personal posts from @realDonaldTrump.
```

Rules:

```text
Official public API hit = formal source.
Official page hit alone = formal source.
Third-party API hit + official page or official public API confirmation = formal source.
Third-party API hit without official page confirmation = pending signal.
Third-party API conflict with the official page / official public API = no formal alert.
```

Recommended adapter structure:

```text
truthsocial_public_api_adapter
truthsocial_official_page_adapter
truthsocial_third_party_adapter_a
truthsocial_third_party_adapter_b
```

Unified output:

```json
{
  "source": "truthsocial",
  "channel": "official_page",
  "author": "realDonaldTrump",
  "post_id": "...",
  "url": "...",
  "published_at": "...",
  "text": "...",
  "raw_html_path": "..."
}
```

Polling frequency:

```text
Third-party API: every 1 minute
Official page: every 2-3 minutes
```

### 4.2 WhiteHouse.gov Remarks

Purpose:

```text
Find official transcript-style material where Trump personally speaks.
```

Collection method:

```text
White House sitemap polling + page parsing
```

Relevant URL pattern:

```text
/remarks/
```

Speaker verification:

```text
The speaker must be "THE PRESIDENT", "President Donald J. Trump", or equivalent.
```

### 4.3 GovInfo CPD

Purpose:

```text
Official confirmation of presidential remarks, statements, and documents.
```

Collection method:

```text
GovInfo API
```

Reference:

```text
https://www.govinfo.gov/features/api
https://www.govinfo.gov/app/collection/cpd
```

Polling frequency:

```text
Every 15-30 minutes
```

### 4.4 White House YouTube

Purpose:

```text
Detect new Trump videos and official events.
```

Collection methods:

```text
YouTube RSS
YouTube Data API
```

RSS:

```text
https://www.youtube.com/feeds/videos.xml?channel_id=UCYxRlFDqcWM4y7FfpiAN3KQ
```

Default rule:

```text
YouTube videos do not trigger formal alerts unless official transcript text or verified Trump speech text is available.
```

Transcription should be deferred and used only when:

```text
1. The video likely contains Trump speaking.
2. A relevant company or CEO is already on the watchlist.
3. No official transcript appears after 30-60 minutes.
```

## 5. Auxiliary Sources

### 5.1 WhiteHouse.gov Sitemap

Official sitemap entry points:

```text
https://www.whitehouse.gov/sitemap.xml
https://www.whitehouse.gov/post-sitemap.xml
https://www.whitehouse.gov/past_event-sitemap.xml
https://www.whitehouse.gov/gallery-sitemap.xml
https://www.whitehouse.gov/page-sitemap.xml
```

Important URL patterns:

```text
/releases/
/briefings-statements/
/fact-sheets/
/presidential-actions/
/gallery/
/videos/
/news/
```

Purpose:

```text
Find company, CEO, ticker, industry, and policy mentions.
Add matching entities to watchlist.
Provide context for future formal alerts.
```

Polling frequency:

```text
Every 3-5 minutes
```

### 5.2 Federal Register

Purpose:

```text
Collect presidential documents, executive orders, proclamations, and notices.
```

Collection method:

```text
Federal Register API
```

Reference:

```text
https://www.federalregister.gov/developers/documentation/api/v1
https://www.federalregister.gov/presidential-documents
```

Polling frequency:

```text
Every 15-30 minutes
```

### 5.3 SEC EDGAR

Purpose:

```text
Collect company filings such as 8-K, Form 4, 13D, and 13G.
```

Collection method:

```text
SEC official API
```

References:

```text
https://www.sec.gov/edgar/sec-api-documentation
https://www.sec.gov/files/company_tickers.json
```

Target selection:

```text
SEC EDGAR is a targeted auxiliary collector.
It reads active tickers from managed entities and the active watchlist.
Ticker -> CIK resolution uses the official SEC company_tickers.json dictionary.
If there are no active entity/watchlist tickers, SEC collection stays empty instead of falling back to hardcoded tickers.
Changing SEC to dynamic targets does not limit Truth Social, White House, or GovInfo collection.
```

SEC requests must include a clear User-Agent:

```text
User-Agent: trump-signal-monitor contact@example.com
```

Polling frequency:

```text
Every 1-5 minutes for watched companies
```

### 5.4 Market Data

Purpose:

```text
Confirm whether the market is reacting to a signal.
```

Possible providers:

```text
Stooq free CSV quotes (default)
Polygon
IEX Cloud
Nasdaq Data Link
Alpha Vantage
Broker API
```

MVP uses Stooq free CSV quotes as the default no-key data source. If Polygon, IEX, or broker APIs are added later, they can replace it through a provider adapter.

Collection rules:

```text
Target tickers come from active managed entities and the active watchlist.
Default polling interval is 5 minutes.
Each collection stores a market_snapshots row.
By default, intraday absolute move >= 3% and volume >= 5,000,000 creates a B-level market auxiliary signal.
Market data cannot trigger a formal alert by itself and does not send Trump-personal formal Telegram alerts.
```

## 6. Entity Matching

Start with deterministic matching:

```text
Company names
Brand names
CEO names
Ticker symbols
Known aliases
```

The system uses two layers:

```text
1. Managed entity matcher
   Uses active dashboard-managed entities, aliases, CEO names, and tickers.
   This is the high-confidence layer for normal signal generation.
   Disabled managed entities are excluded from matching, SEC monitoring, and market-data monitoring.
   The YAML seed file is only bootstrap data; it must not override a dashboard disable action.

2. Discovery matcher
   Uses the official SEC company_tickers.json dictionary.
   Runs only on Trump-personal sources.
   It does not run on auxiliary sources such as SEC filings or White House releases.
   Newly discovered listed companies are marked as needing confirmation and added to the watchlist.
   It must be conservative for company-name discovery: plain company-name matches require a multi-word term after legal suffix cleanup.
   Single-word company-name matches are ignored by default because ordinary words such as "Hello" can be public company names.
   Strong ticker evidence remains allowed, including cashtags and explicit exchange formats such as "$DELL" or "NASDAQ: DELL".

3. Crypto asset matcher
   Uses a separate crypto asset universe, not SEC listed-company discovery.
   Runs only on Trump-personal sources.
   Monitored assets include names, symbols, stablecoin terms, and broad crypto policy topics.
   Default seed file: data/crypto_assets.yaml.
   Active crypto assets are managed from the Crypto Assets dashboard page.
   Auxiliary sources do not create crypto alerts by themselves.
```

Entity blacklist:

```text
The managed entities page includes an Entity Blacklist section.
Operators can manually add entity, ticker, aliases, reason, and enable or disable each item.
Active blacklist items block both deterministic managed-entity matching and SEC dictionary discovery.
Blacklisted entities do not create candidates, watchlist rows, signals, or Telegram alerts.
Discovery-layer "ignore" is not a permanent blacklist; only manually added blacklist items permanently block matches.
```

Example entity config:

```yaml
entities:
  - company: Dell Technologies Inc.
    ticker: DELL
    aliases:
      - Dell
      - Dell computer
      - Dell Technologies
    ceos:
      - Michael Dell
    sector: Technology Hardware

  - company: NVIDIA Corporation
    ticker: NVDA
    aliases:
      - Nvidia
      - NVIDIA
      - Blackwell
    ceos:
      - Jensen Huang
    sector: Semiconductors
```

The formal signal engine uses a wide candidate collection and validation flow:

```text
1. Deterministic matching creates entity candidates.
2. High-confidence candidates pass locally:
   explicit ticker / cashtag / exchange ticker
   full company name
   multi-word brand or product phrase
3. Context-sensitive candidates go to DeepSeek validation:
   short company names such as Dell, Apple, United, Shell, Oracle
   CEO / founder names
   discovery-layer company candidates
4. Only context-confirmed candidates can create a formal Trump-personal signal.
5. Rejected and needs_review candidates are stored for audit but do not send Telegram alerts.
```

DeepSeek receives only a short context window around the matched text, plus entity metadata. It must decide whether the concrete passage refers to the candidate company, brand, ticker, CEO, or founder in a business/company context. It does not replace deterministic entity matching; it validates the context of a candidate.

For crypto candidates, DeepSeek or the local high-confidence guard must confirm that the passage refers to a monitored crypto asset, crypto symbol, stablecoin term, or crypto policy topic. Context-confirmed crypto signals use the same Telegram delivery pipeline as S/A Trump-personal company signals.

Validation cache and cost controls:

```text
Cache key: entity + ticker + match_text + match_type + prompt_version + context_hash.
Default context window: about 420 characters around the match.
Default daily validation cap: 3000 model calls.
Local high-confidence pass avoids model calls for explicit ticker and full-company-name matches.
After White House / GovInfo transcripts are split into speaker segments, matching and validation use only the current speaker's body text. Page titles are metadata and source context only; they cannot trigger a "Trump personally named it" signal by themselves.
```

Short-name and surname guardrails:

```text
Short company names are valid company/brand names, but each concrete passage must be context-confirmed.
Do not treat a single-word alias as a company mention when the passage uses it as a person's surname, family name, country/place, ordinary word, or unrelated phrase.
Examples that should not trigger Dell Technologies Inc. / DELL by themselves:
Michael and Susan Dell
Susan Dell
the Dell family

Examples that can still trigger:
DELL
NASDAQ: DELL
Dell Technologies
Dell computer
Buy Dell computers
```

The dashboard includes a Candidates page that shows candidate status, validator decision, confidence, reason, evidence, source, and generated signal linkage. Signal detail pages also show the validation evidence for passed candidates.

## 7. Speaker Verification

### 7.1 Truth Social

```text
Author must be @realDonaldTrump.
```

### 7.2 White House Remarks

```text
Speaker label must identify Trump, such as:
THE PRESIDENT
President Donald J. Trump
```

### 7.3 GovInfo CPD

```text
Document title and body must indicate Trump remarks or presidential statement.
```

### 7.4 Video Sources

Default:

```text
Video metadata alone is not enough for formal alert.
```

If transcription is used:

```text
Mark output as ASR-derived and pending confirmation unless supported by official transcript or clear video evidence.
```

## 8. Transcription Policy

Do not use live transcription as the default path.

Use transcription only for high-value backfill:

```text
1. A video likely includes Trump speaking.
2. A watchlist company or CEO is relevant.
3. Official transcript is not available after 30-60 minutes.
4. The system has enough compute budget.
```

Transcription queue priority:

```text
High: White House event with watchlist company present.
Medium: C-SPAN / PBS video with Trump speech and relevant title.
Low: General videos without entity hints.
```

## 9. Alert Design

Destination:

```text
Telegram
```

Required environment variables:

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Telegram message template:

```text
[S level | Trump personally mentioned] DELL / Dell Technologies Inc.

Entity: Dell Technologies Inc.
Ticker: DELL
Source: Truth Social public API
Speaker: Donald J. Trump
Verification: official source confirmed
Reason: Trump personally mentioned a matched entity.

Content snippet:
去买一台戴尔……

Link: https://...

Note: Product mention is not the same as a direct stock recommendation.
```

Telegram alert snippets prefer the Simplified Chinese translation and do not include the original English quote when translation succeeds. If translation fails, the alert falls back to the original English quote so the message is not empty. Entity name and ticker must be shown as separate fields.

Alert payload:

```json
{
  "level": "S",
  "entity": "Dell",
  "ticker": "DELL",
  "speaker": "Donald J. Trump",
  "quote": "go out and buy a Dell...",
  "source": "whitehouse_remarks",
  "source_url": "...",
  "published_at": "...",
  "verification_status": "official_confirmed",
  "auxiliary_context": []
}
```

## 10. Linux Deployment Architecture

Recommended deployment:

```text
Docker Compose on Linux cloud server
```

Services:

```text
app:
  collectors and signal engine

worker:
  parsing, backfill, optional transcription

scheduler:
  periodic jobs using APScheduler / Celery Beat / cron

postgres:
  persistent database

redis:
  queue and deduplication cache

notifier:
  Telegram alert delivery

web:
  frontend dashboard for monitoring what the system is doing

api:
  backend API used by the dashboard
```

Simpler MVP deployment:

```text
Single Python app + SQLite + APScheduler + lightweight web dashboard
```

The MVP can later migrate to Postgres and Redis.

Runtime maintenance:

```text
SQLite backups are written under /app/runtime/backups by default.
Backups are retained for 14 days by default.
Collector run history is retained for 30 days by default.
Discovery candidate logs are retained for 30 days by default.
```

## 11. Frontend Dashboard

The system needs a web dashboard so the operator can see what the program is doing without reading server logs manually.

The dashboard is for observability and operations. It should not be a marketing page.

### 11.1 Dashboard Goals

The dashboard should answer:

```text
Is the system running?
Which collectors are healthy?
What did the system collect recently?
Which entities are on the watchlist?
Which formal signals were generated?
Which Telegram alerts were sent?
Which jobs failed?
What evidence is attached to each signal?
```

### 11.2 Recommended Frontend Stack

Recommended MVP:

```text
FastAPI backend + server-rendered HTML or React/Vite frontend
```

Preferred if building quickly:

```text
FastAPI
Jinja2 templates or React
HTMX optional
Tailwind optional
SQLite/Postgres
```

If a richer dashboard is desired:

```text
React + Vite + TypeScript
FastAPI JSON API
```

### 11.3 Dashboard Pages

#### Overview

Shows system health at a glance:

```text
Collector status
Last successful run time
Last error time
Signals generated today
Telegram alerts sent today
Watchlist entity count
Pending confirmations
```

#### Collectors

Shows one row per collector:

```text
Truth Social official public API
Truth Social third-party API
Truth Social official page
WhiteHouse sitemap
WhiteHouse remarks
GovInfo CPD
Federal Register
SEC EDGAR
YouTube RSS
Market data
```

Fields:

```text
status
last_run_at
next_run_at
last_success_at
last_error_at
last_error_message
items_collected_24h
average_duration_ms
```

#### Raw Items

Shows recently collected source items:

```text
source
title
url
published_at
collected_at
matched_entities
processing_status
```

Raw item detail page should show:

```text
source metadata
full collected text
matched mentions
related signals
raw JSON payload
source link
```

Filters:

```text
source
date range
entity
processed / unprocessed / failed
```

#### Signals

Shows formal and candidate signals:

```text
level
entity
ticker
speaker
quote
source
verification_status
published_at
created_at
telegram_status
```

Signal detail page should show:

```text
full quote
matched entity
why the rule fired
source links
auxiliary context
evidence snapshots
Telegram delivery result
```

#### Discovery

Shows newly discovered listed companies found by the SEC company dictionary on Trump-personal sources:

```text
company
ticker
status
signal_count
latest_signal
latest_quote
first_seen_at
last_seen_at
whether already managed
```

Actions:

```text
confirm into managed entities
edit company / ticker before confirmation
add aliases
add CEO names
add sector
ignore false positive
restore ignored item
run manual discovery test text
reprocess historical Trump-personal raw items
inspect candidate logs and skip reasons
```

Historical reprocessing should not send Telegram alerts automatically. It should update discovery candidates, watchlist rows, and signals for operator review.

Manual test input should write candidate logs but should not create formal signals or Telegram alerts.

Discovery false-positive guardrails:

```text
Do not accept a plain single-word company-name discovery match.
Keep multi-word company-name matches such as "Hello Group" or "Palantir Technologies".
Keep explicit ticker evidence such as "$MOMO" or "NASDAQ: MOMO".
Prefer the longest company-name match for the same ticker.
```

Implemented candidate validation layer:

```text
Entity matching now creates signal candidates first.
Trump-personal candidates are validated with DeepSeek using a short context window.
Only validation pass can create a formal Trump-personal signal.
Reject and needs_review candidates are retained for audit and are not sent to Telegram.
The dashboard includes a Candidates page for status, reason, confidence, evidence, and generated signal linkage.
Signal detail pages show the validation evidence behind generated formal signals.
Discovery-layer signals count as valid only after context validation.
Legacy discovery data created before DeepSeek validation is marked as legacy_unvalidated until backfilled.
The dashboard provides a legacy discovery validation action that replays old discovery signals through the same candidate validator.
Telegram skips unvalidated or rejected discovery-layer signals.
```

#### Watchlist

Shows companies and CEOs currently being watched:

```text
company
ticker
aliases
CEO names
reason added
source that added it
first_seen_at
last_seen_at
status
```

Actions:

```text
enable / disable / remove entity
add alias
add CEO
mark false positive
```

In the MVP, watchlist rows support enable, disable, and remove from the dashboard. The default watchlist view shows active and disabled items; ignored and removed items require an explicit status filter. Entity editing is handled in the managed entity page.

#### Entity Blacklist

The entity blacklist is a dedicated page for permanent blocking rules:

```text
entity
ticker
aliases
reason
status
updated_at
```

Actions:

```text
add blacklist item
edit blacklist item
enable / disable blacklist item
```

#### Managed Entities

Shows the matching universe used by the deterministic matcher:

```text
company
ticker
aliases
CEO names
sector
status
updated_at
```

Actions:

```text
add entity
edit company / ticker / aliases / CEO names / sector
enable / disable entity
```

#### Crypto Assets

Shows the separate crypto asset universe used by the crypto matcher:

```text
asset
symbol
aliases
category
status
updated_at
```

Actions:

```text
add crypto asset
edit asset / symbol / aliases / category
enable / disable crypto asset
```

#### Alerts

Shows Telegram delivery history:

```text
signal id
Telegram chat id
message preview
sent_at
delivery status
error message
retry count
```

Actions:

```text
resend alert
copy message
open source link
```

In the MVP, alert resend is supported from the alerts list and signal detail page.
The background worker retries S/A Trump-personal signals with telegram_status=failed every 5 minutes, with a default cap of 3 attempts per signal. Translation failure is not a delivery failure; the message falls back to the original English quote.

System notifications:

```text
Send a Telegram management alert after a collector fails 3 consecutive times.
Only one alert is sent for the same continuous failure streak; the counter resets after the collector succeeds.
Send a daily summary at 08:30 Beijing time.
The summary includes new raw items, total signals, formal signals, discovery-layer signals, candidates needing review, Telegram sent/failed counts, and current collector errors.
```

#### Jobs and Logs

Shows scheduler and worker activity:

```text
job name
status
started_at
finished_at
duration
error
```

This page should make it clear whether the system is idle, collecting, processing, or failing.

#### Settings

Editable settings can be limited in MVP. Sensitive values should not be shown in full.

Visible:

```text
polling intervals
enabled collectors
Telegram configured: yes/no
GovInfo configured: yes/no
market data configured: yes/no
```

Do not display full secrets:

```text
Telegram bot token
API keys
database URL password
server credentials
```

### 11.4 API Endpoints

Recommended dashboard API:

```text
GET /api/health
GET /api/collectors
GET /api/raw-items
GET /api/signals
GET /api/signals/{id}
GET /api/watchlist
GET /api/alerts
GET /api/jobs
GET /api/logs
POST /api/alerts/{id}/resend
POST /api/watchlist/{id}/disable
POST /api/watchlist/{id}/enable
POST /api/watchlist/{id}/aliases
```

### 11.5 Auth and Exposure

The dashboard should not be publicly exposed without authentication.

Recommended options:

```text
Option 1: Bind dashboard to localhost and access through SSH tunnel.
Option 2: Put behind Caddy / Nginx with basic auth and HTTPS.
Option 3: Use Cloudflare Tunnel with access control.
```

Recommended MVP:

```text
FastAPI listens inside the container on DASHBOARD_HOST:DASHBOARD_PORT, default 0.0.0.0:8080.
The host / public access port is controlled by the Docker mapping DASHBOARD_BIND_HOST:DASHBOARD_HOST_PORT.

Current cloud-server public access:

http://your-server-ip:18080

If using SSH tunnel instead:

ssh -L 8080:127.0.0.1:18080 deploy@server-ip

Then open locally:

http://127.0.0.1:8080
```

### 11.6 Frontend MVP Scope

Build first:

```text
Overview page
Collectors status page
Recent raw items page
Signals page
Signal detail page
Telegram alerts page
```

Defer:

```text
Editable settings UI
Manual collector run buttons
Complex charts
Role-based access control
Advanced search
```

### 11.7 Dashboard Refresh Behavior

Since this system does not require second-level trading alerts, the dashboard can refresh modestly:

```text
Overview: every 15-30 seconds
Collectors: every 30 seconds
Signals: every 30-60 seconds
Raw items: manual refresh or every 60 seconds
Logs: manual refresh
```

## 12. Suggested Project Structure

```text
trump-signal-monitor/
  app/
    api/
      routes.py
      schemas.py
    collectors/
      truthsocial.py
      whitehouse_sitemap.py
      youtube.py
      govinfo.py
      federal_register.py
      sec_edgar.py
    parsers/
      whitehouse.py
      govinfo.py
      truthsocial.py
    engine/
      entity_matcher.py
      signal_rules.py
      scoring.py
    notifiers/
      telegram.py
      email.py
    storage/
      models.py
      migrations/
    web/
      templates/
      static/
  data/
    entities.yaml
    ceos.yaml
    tickers.yaml
  frontend/
    package.json
    src/
  docker-compose.yml
  .env.example
  README.md
```

If using server-rendered HTML, the `frontend/` directory is optional.

## 13. Database Tables

Core tables:

```text
sources
raw_items
entities
entity_mentions
watchlist
signals
alerts
evidence_snapshots
collector_runs
jobs
```

Important signal fields:

```text
id
source
source_url
speaker
is_trump_personal_signal
entity
ticker
signal_level
quote
published_at
collected_at
verification_status
evidence_json
```

Collector run fields:

```text
id
collector_name
status
started_at
finished_at
duration_ms
items_found
items_created
error_message
```

Alert fields:

```text
id
signal_id
channel
recipient
message_preview
status
sent_at
error_message
retry_count
```

## 14. Polling Schedule

Recommended schedule:

```text
Truth Social official public API: every 1 minute
Truth Social third-party API: every 1 minute
Truth Social official page: every 2-3 minutes
WhiteHouse sitemap: every 3-5 minutes
WhiteHouse remarks/releases/fact-sheets: every 5 minutes
YouTube RSS: every 5 minutes
GovInfo CPD: every 15-30 minutes
Federal Register: every 15-30 minutes
SEC EDGAR watched companies: every 1-5 minutes
Telegram failed-alert retry: every 5 minutes
Collector consecutive-failure check: every 5 minutes
Daily summary: every day at 08:30 Beijing time
Market data: every 1-5 minutes
Database backup: every day at 03:30 Beijing time
Runtime retention cleanup: every day at 04:00 Beijing time
```

## 15. Environment Variables

```env
APP_ENV=production
DATABASE_URL=
REDIS_URL=

TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

GOVINFO_API_KEY=
SEC_USER_AGENT=trump-signal-monitor contact@example.com

TRUTHSOCIAL_THIRD_PARTY_API_KEY=
TRUTHSOCIAL_THIRD_PARTY_API_BASE_URL=

YOUTUBE_API_KEY=
MARKET_DATA_API_KEY=
MARKET_DATA_PROVIDER=stooq
MARKET_DATA_BASE_URL=https://stooq.com/q/l/
MARKET_DATA_MOVE_THRESHOLD_PCT=3.0
MARKET_DATA_VOLUME_THRESHOLD=5000000
BACKUP_DIR=/app/runtime/backups
BACKUP_RETENTION_DAYS=14
COLLECTOR_RUN_RETENTION_DAYS=30
DISCOVERY_LOG_RETENTION_DAYS=30

TRANSLATION_PROVIDER=deepseek
TRANSLATION_API_BASE_URL=https://api.deepseek.com
TRANSLATION_API_KEY=
DEEPSEEK_API_KEY=
TRANSLATION_MODEL=deepseek-v4-flash

DASHBOARD_HOST=0.0.0.0
DASHBOARD_PORT=8080
DASHBOARD_BIND_HOST=0.0.0.0
DASHBOARD_HOST_PORT=18080
DASHBOARD_BASIC_AUTH_USER=
DASHBOARD_BASIC_AUTH_PASSWORD=
```

Note: `DASHBOARD_PORT=8080` is the in-container application port; `DASHBOARD_HOST_PORT=18080` is the server host / public access port.

## 16. MVP Scope

Build first:

```text
1. Truth Social official page + third-party API adapter framework
2. WhiteHouse sitemap collector
3. WhiteHouse remarks / releases / fact-sheets parser
4. GovInfo CPD collector
5. SEC EDGAR collector
6. Deterministic company / CEO / ticker matching
7. Telegram notifier
8. SQLite or Postgres persistence
9. Docker Compose deployment
10. Frontend dashboard overview and status pages
11. Raw item detail page
12. Signal detail page with raw content, evidence snapshots, and delivery history
13. Managed entity add / edit / enable / disable
14. Watchlist enable / disable
15. Telegram alert resend from the dashboard
16. SEC target list from active managed entities and watchlist tickers
17. SEC company dictionary discovery layer for Trump-personal content
18. Raw item / signal evidence snapshot storage and detail-page display
19. Telegram failed-alert auto retry
20. Telegram management alerts for consecutive collector failures
21. Daily Telegram summary
22. Market data auxiliary collector, quote snapshots, and dashboard market page
23. CSRF protection for dashboard POST actions
24. Error-message redaction before storing/displaying failures
25. Daily SQLite backups and runtime retention cleanup
```

Defer:

```text
1. Real-time live transcription
2. Full video ASR pipeline
3. LLM-based context classifier
4. Options flow monitoring
5. Advanced market reaction scoring
6. Advanced dashboard charts and analytics
```

## 17. Development Plan

Phase 1: Local MVP

```text
Create project skeleton.
Implement storage.
Implement entity matching.
Implement WhiteHouse sitemap collector.
Implement Truth Social adapter interface.
Implement Telegram notifier.
Implement dashboard overview page.
Implement collectors and signals pages.
Test using historical Dell examples.
```

Phase 2: Official confirmation sources

```text
Add GovInfo API collector.
Add Federal Register API collector.
Add SEC EDGAR collector.
Filter SEC EDGAR to important filing forms first: 8-K, Forms 3/4/5, SC 13D, SC 13G.
Add evidence snapshot storage.
Add signal detail page.
Add alerts page.
Add raw item detail page.
Add dashboard resend and entity/watchlist enable-disable workflows.
```

Phase 3: Cloud deployment

```text
Create Docker Compose.
Create .env.example.
Deploy to Linux cloud server.
Run scheduler.
Enable Telegram alerts.
Add logs and health checks.
Expose dashboard through SSH tunnel or authenticated reverse proxy.
```

Phase 4: Enhancements

```text
Add YouTube RSS.
Add optional transcription queue.
Add market data provider.
Add daily summary report.
Add context classifier.
Add richer dashboard filtering and charts.
```

## 18. Security Notes

Do not share root passwords in chat.

Preferred deployment access:

```text
SSH key + temporary deploy user
```

Recommended server user:

```bash
adduser deploy
usermod -aG docker deploy
```

Store secrets only in:

```text
.env
server secret manager
CI/CD secret store
```

Never commit real API keys, Telegram tokens, or server passwords.

Dashboard security:

```text
Do not expose dashboard publicly without authentication.
Prefer localhost binding + SSH tunnel for MVP.
Use HTTPS and basic auth / access control if exposed through a domain.
Never show full API keys or Telegram tokens in the UI.
Dashboard POST actions must include CSRF tokens.
Error messages must be redacted before they are written to SQLite or shown in the dashboard.
```

## 19. Final Operating Logic

```text
Every minute:
  Check Truth Social.

Every 3-5 minutes:
  Check WhiteHouse sitemap and parse new official pages.

Every 15-30 minutes:
  Check GovInfo and Federal Register.

Every 1-5 minutes:
  Check SEC filings for watched companies.

When White House auxiliary source names a company:
  Add entity to watchlist.

When Trump personally names a company / brand / CEO / ticker:
  Create formal signal.
  Send Telegram alert.
  Store evidence.

When official confirmation appears later:
  Attach evidence to existing signal.

Continuously:
  Update dashboard tables so the operator can see collectors, raw items, signals, alerts, and errors.
```
