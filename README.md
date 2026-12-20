# FreightPilot

[Live application](https://freightpilot.fastapicloud.dev) · [REST API documentation](https://freightpilot.fastapicloud.dev/docs)

FreightPilot is a shipment register for tracking routes, expected arrivals and status changes. Create an account, add a shipment and select **Manage** to change its ETA or review its history. Use sample data for the demo.

## How it works

Select **Explore demo map** on the sign-in page to replay a simulated Mumbai to Dubai voyage without creating an account. Signed-in users can open **Tracking map** or select **Map** beside an individual shipment. The map uses approximate port centers, direct distances in nautical miles and recorded status history. The illustrated connections may cross land. They are unsuitable for navigation. Leaflet and Natural Earth geography via world-atlas run in the browser without sending shipment details to a map provider.

- React, TypeScript and TanStack Query power the searchable register. Recharts groups expected arrivals by date.
- FastAPI serves the compiled dashboard and REST endpoints from the same origin. Argon2 password hashes and revocable one-hour JWT sessions protect account access.
- SQLAlchemy and Alembic manage PostgreSQL. Each shipment update and its history snapshot commit in one transaction. Archiving hides the record while preserving its history.
- Status updates are manual. ETA labels use calendar dates. The app has no live carrier feed, email verification or password recovery.

## Run locally

Use Python 3.11 and an empty Neon development database named neondb. Run from the repository root.

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    python -m unittest

These PowerShell commands run the default tests against isolated SQLite. Then set DATABASE_URL to your direct Neon connection string and JWT_SECRET to a randomly generated secret of at least 32 bytes in the process environment. Keep both out of Git. The app reads environment variables directly. Apply migrations only to your own development database.

    $env:APP_ORIGIN = "http://127.0.0.1:8010"
    python database.py
    python main.py

Open http://127.0.0.1:8010 and register a normal member account. Leave APP_ORIGIN unset on FastAPI Cloud to use the HTTPS host. Owner registration is reserved for importing legacy local shipments.

## Frontend development

The compiled index.html is included. To rebuild it with Node.js 22 and npm from PowerShell:

    cd frontend
    npm ci
    npm run build
    if ($LASTEXITCODE -eq 0) { Copy-Item dist/index.html ../index.html }

## Deployment

The live app uses FastAPI Cloud with a restricted PostgreSQL role. A separate migration account manages the schema. Keep cloud secrets in the hosting environment and deploy only application files. Never publish a local database or credential file. Pushing to GitHub does not automatically redeploy the service.

## Background ETA monitoring

On the original Windows workstation, run StartMonitor.cmd instead of Start.cmd. The launcher uses the sibling workspace work directory for portable Windows runtimes, logs and a private local key. Keep it open while testing. Closing the API stops scheduling. Redis and RabbitMQ can remain running on loopback. For other machines use Docker Compose.

Celery Beat publishes eta.schedule every 15 minutes. The worker queues one task per account via RabbitMQ. A scan selects open shipments whose ETA is before today in UTC, excluding archived and delivered rows. It never marks a carrier delay or writes shipment data. Redis stores a per-user snapshot for 35 minutes. Short-lived jobs and bounded retries limit stale work. Alerts are in-app only.

Sign in and open Overview. Choose Check now for a manual scan. Open an alert to view the shipment map. The snapshot may lag recent edits until the next check. Dashboard date cards use browser local time.

- GET /api/v1/monitor returns the authenticated user's cached snapshot or a monitor state.
- POST /api/v1/monitor/refresh returns 202 for queued work, 429 within the 30-second cooldown, or 503 if unavailable.
- Without REDIS_URL and RABBITMQ_URL the feature stays disabled and the dashboard hides its controls.

### Compose

Use a dedicated, migrated Neon development database. Set DATABASE_URL, JWT_SECRET and QUEUE_PASSWORD in the environment. Use separate random URL-safe secrets for the last two. Run docker compose up --build and visit http://127.0.0.1:8010. Only the API port is published. Run docker compose down to stop. Use one Beat scheduler per queue. Always isolate broker and cache credentials and namespaces between development, tests and production.

For separate Linux services, set REDIS_URL and RABBITMQ_URL on all three processes, DATABASE_URL on the API and worker, and JWT_SECRET on the API. Use encrypted connections for remote services. Keep the Beat schedule file writable.

    celery -A monitor:queue worker --concurrency=2 --loglevel=INFO
    celery -A monitor:queue beat --loglevel=INFO

To run the queue integration test, supply dedicated disposable RabbitMQ and Redis URLs, set TEST_QUEUE=1, and run python -m unittest test_monitor. The test runs a real solo worker with an isolated SQLite database and synthetic shipments. Do not point the test at a live queue.
