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
