# WarehousePilot

WarehousePilot is a full-stack simulator for warehouse fulfillment. Create a synthetic warehouse, run the same order queue against different robot fleets and allocation policies, and compare completion times and traffic waits. Saved warehouses belong to an account or team.

[Live application](https://warehousepilot.fastapicloud.dev/) · [API reference](https://warehousepilot.fastapicloud.dev/docs) · [Architecture](docs/architecture.md) · [Demo and interview guide](docs/portfolio.md)

## Try it in three minutes

1. Sign in and generate a **Normal shift** warehouse. It starts with five robots, 30 products and 30 reserved orders.
2. Open **Digital twin**, select **Load twin**, then choose **Optimize scenarios**. Compare the recommended configuration with the starting shift. Load a result and select **Compare shifts** to replay both timelines.
3. Open **AI assistant** from workspace navigation. Try **Optimize my fleet for the fastest shift** or **What should I restock this week?** Gemini is optional.

Saved operations opens after sign-in. The **Three-robot demo** in navigation is a separate, unsaved sample shift.

## What the system demonstrates

| Area | Implementation |
|---|---|
| Full stack | React and TypeScript, FastAPI REST APIs, PostgreSQL, Alembic and warehouse-scoped role-based access |
| Simulation | Cooperative space-time A*, Dijkstra and A* comparisons, priority allocation, Hungarian matching and OR-Tools min-cost flow |
| Scenario analysis | Snapshot-based what-if comparisons and bounded search over fleet size and allocation policy |
| AI and analytics | LangGraph routes questions to server-side tools. Gemini can classify the request. NumPy models forecast synthetic demand and estimate simulated maintenance risk |
| Distributed services | Redis-backed playback over WebSockets, RabbitMQ and Celery background jobs, optional Neo4j navigation graph |
| Delivery | Docker Compose, GitHub Actions integration tests and automated FastAPI Cloud releases. Prometheus metrics, Grafana and structured request logs |

In a verified Normal sample run, the optimizer completed the same 30 orders in **128 simulated seconds with six robots and Hungarian allocation**, versus **158 seconds with five robots and priority allocation**. Waits increased from 8 to 18. The result measures one synthetic scenario and combines a fleet change with an allocation change.

## Run locally

From the repository root with Python 3.11 or 3.12, create and activate a virtual environment before installing dependencies.

    python -m venv .venv

Activate it with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

    python -m pip install -r requirements.txt
    python main.py

Open [localhost](http://127.0.0.1:8020/). A fresh checkout uses SQLite and can run the simulator and the local assistant without external credentials.

For PostgreSQL, Redis, RabbitMQ and Celery together, use Docker with Linux containers and Compose:

    python init_stack.py
    docker compose --env-file .env.compose build api
    docker compose --env-file .env.compose up -d --wait --wait-timeout 180

Open [the Compose deployment](http://127.0.0.1:8021/). Add the Neo4j overlay with `-f compose.yaml -f compose.graph.yaml`. See [engineering notes](docs/engineering-notes.md#step-21--docker-compose) for startup and shutdown instructions.

## Verify and explore

| Resource | Purpose |
|---|---|
| [Architecture and data model](docs/architecture.md) | Runtime topology, job and assistant flows, database ER diagram |
| [API walkthrough](docs/api.md) | Authenticated requests and endpoints to show in a demo |
| [Portfolio guide](docs/portfolio.md) | Demo script, résumé bullets and interview prompts |
| [Engineering notes](docs/engineering-notes.md) | Configuration, tests, monitoring and implementation details |
| [GitHub Actions](https://github.com/Krishdluffy/WarehousePilot/actions) | Build, integration and deployment evidence |

Run `python -m unittest discover` for the backend suite and `python load_check.py` for the isolated ASGI read benchmark. The live app uses Neon PostgreSQL. Availability of Redis, Neo4j and background workers depends on deployment configuration. Forecasts use synthetic history and the app simulates robots.
