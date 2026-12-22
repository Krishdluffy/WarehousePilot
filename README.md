# WarehousePilot

A warehouse operations simulator in development. This first milestone includes FastAPI accounts, a React floor inspector and a synthetic layout with 18 shelves, three robots and two packing stations. Step 2 adds a browser-only dashboard with 54 sample orders, shelf stock, robot assignments and throughput. Playback opens 52 seconds into a sample shift. Reset returns to the beginning. Reloading discards playback state. Robot motion follows scripted lanes and packing is a timed handoff.

## Run locally

Use Python 3.11 or 3.12 in a virtual environment. Install dependencies with `python -m pip install -r requirements.txt` and run `python main.py`. Open http://127.0.0.1:8020 and create a local account. The original Windows workspace also supports Start.cmd.

This workstation uses Neon. Fresh checkouts default to SQLite without a configured URL. The default signing key changes on restart. No Neon or Gemini credentials are needed. The API reference is at /docs.

## Development

Run `python -m unittest test_workspace test_operations` to test the API with a temporary database. In frontend run `npm ci` and `npm run build`, then copy dist/index.html into the repository root.

The prior application is preserved on backup/freightpilot. This branch replaces the shipment interface and endpoints. Autonomous routing, background jobs and AI are future milestones. Run node --experimental-strip-types shift.test.mjs in frontend with Node 22.16 to check the demo.



## Saved operations

Choose Saved operations in the dashboard. Create a warehouse, add a product and receive units before reserving a single-product order. Register robots and set each status independently. These records persist in the configured database per account. The scripted shift and its sample data remain independent.

Sign in first. The interactive API reference at /docs uses the session cookie. Start with GET or POST /api/v1/warehouses. Under /api/v1/warehouses/{warehouse_id} the following routes are available.

| Method | Path | Behavior |
| --- | --- | --- |
| GET, POST | /products | List or create a product with name, sku and shelf |
| GET | /inventory | Read available and reserved units per SKU |
| POST | /inventory/{product_id}/receive | Add a positive integer quantity |
| GET, POST | /orders | List orders or reserve product_id and quantity atomically |
| POST | /orders/{order_id}/cancel | Return reserved units to available stock |
| POST | /orders/{order_id}/fulfill | Consume reserved units |
| GET, POST | /robots | List or register by code and optional battery percentage |
| PATCH | /robots/{robot_id} | Set status to idle, charging or maintenance |

A conflict returns HTTP 409 for insufficient stock, duplicate codes or closed orders. Receipt and reservation requests create separate changes each time. Check current records before retrying after a lost connection.


## Neon

The original Windows workspace reads a Windows-user-encrypted warehouse.neon credential outside Git. Other installations can set WAREHOUSE_DATABASE_URL for the restricted runtime role. The database name must be warehousepilot. Run python migrate.py with WAREHOUSE_MIGRATION_URL set only for the migration process to apply Alembic revisions. Grant the runtime role SELECT on alembic_version, SELECT/INSERT/UPDATE on application tables and USAGE on their sequences. GET /health checks connectivity and reports postgresql or sqlite. The original warehouse.db remains a point-in-time backup. It does not receive subsequent cloud updates.

## Warehouse access

Each creator administers their own warehouse. In Saved operations, verify the other person's account ID and email directly before granting access. Email ownership is not verified. Viewers read stock, orders and robots. Operators also receive stock, process orders and change robot status. Managers also register products and robots. Only the creator can list, grant, change and revoke memberships. Changes apply on subsequent requests. Reload to refresh the dashboard.

Migration wp002 requires SELECT, INSERT, UPDATE and DELETE on memberships for the app role.

## Floor editor

Select a warehouse in Saved operations. Administrators and managers can edit a 4–40 by 4–40 grid, drag objects or tap to move them, resize, zoom, pan, undo and explicitly save. Operators and viewers can inspect it. Save before switching warehouses. Coordinates are zero-based in the API. GET and PUT /api/v1/warehouses/{warehouse_id}/floor use a version field to detect concurrent changes. Only the latest version persists. Shelf and robot labels can match existing records but do not modify inventory or robot state. The sample simulation remains separate.

Migration wp003 requires SELECT, INSERT and UPDATE on floor_plans for the runtime role.

## Synthetic data

Saved operations > Generate sample warehouse creates a new persistent warehouse for the signed-in user. POST /api/v1/warehouses/generate accepts a seed from 0 to 999999 and scenario Normal, Surge or Breakdown. Repeated seeds reproduce generated values with the pinned Faker and NumPy versions. Database IDs and warehouse names differ across runs. Each run creates 30 products, matching shelves, five robots and a reserved backlog. Normal and Breakdown have 30 orders, Surge has 90 with clustered arrival times and concentrated demand. Breakdown puts R01 into maintenance. Arrival offsets are historical sample metadata. No scheduled events or automatic robot movements run on saved floors.

Migration wp004 requires SELECT and INSERT on sample_orders for the runtime login.

## Shift simulator

Saved operations > Load shift reads the saved layout and reserved backlog. Existing warehouse members can simulate without write access. One simulated second allows a single grid move per robot. Robots pick adjacent to a shelf and pack at a packing station. High priority orders go first, with order ID as a tiebreaker. All reservations are available at the start. Robot travel costs half a battery percentage point per move. An unassigned robot at 35% or less heads to a dock and recharges ten points per second. A restored depleted robot gets a replacement battery.

POST /api/v1/warehouses/{warehouse_id}/simulate with {} returns a deterministic timeline and snapshot digest. An optional incidents list contains tick, robot and failed fields. Supply the previous snapshot digest when replaying to detect changes. A failure releases the assignment back into the queue. Rewind preserves the timeline, editing the past replaces later incidents, and reset loads current saved records without incidents. No warehouse writes occur. The browser advances playback and discards it on unmount.

Limits per run are 16 robots, 150 reserved orders, 20 incidents and 1500 seconds. Per-step shortest-path routing avoids occupied cells and may stall on constrained layouts. Twelve seconds without progress ends the run. Rates use simulated time. No packing queue duration, dispatch leg or persistent background worker is modeled.

## Navigation

In Saved operations, select A* or Dijkstra before loading a shift. The highlighted line traces the selected robot over the next 12 simulated seconds. Each traversed link costs one. A* uses minimum Manhattan distance to a free target, falling back to a zero heuristic above 16 targets. Compare mode counts settled cells across identical requests on the selected algorithm's trajectory. Repeated visits across requests count separately. This measures search effort, not runtime.

The local Windows workspace uses StartGraph.cmd and the existing local graph credential file outside Git. For other installations configure NEO4J_URI, NEO4J_USER and NEO4J_PASSWORD. Run python navigation.py once with schema and write privileges to seed the 40x40 WPGridV1 grid and WP_STEP links. The app only reads the graph. No customer data is stored in Neo4j. Cloud deployments without Neo4j use an equivalent in-memory grid. The local bundled service falls back visibly when unavailable. Explicitly configured remote Neo4j connections fail closed. Replanning respects current robot occupancy but does not guarantee deadlock-free multi-agent routing.


## Multi-agent routing

The default simulator algorithm is cooperative. A* searches (cell, second) states with a wait action and reverse grid distances. Every second the planner reserves cells and edges up to six seconds ahead. Unplanned robots initially hold their positions. Higher wait ages receive priority and ties rotate. Only the first movement is executed before replanning. Failed robots remain stationary. After repeated waits, a robot can yield into a clear neighboring cell. The dashboard reports waits, yields and moves after extended waits. Fleet paths display the actual next six simulated seconds, which may differ from tentative reservations.

This is prioritized planning, with no guarantee of completeness or global optimality. A blocked layout or repeated traffic configuration can stop the run. Dijkstra and ordinary A* remain selectable for single-agent search comparisons. Test with python -m unittest discover.

## Shared playback

Saved operations > Shared shift > Join live opens a warehouse-scoped WebSocket. Operators, managers and the administrator can load the current cooperative timeline, start, pause, set speed or reset for everyone. Viewers can watch. The backend computes the timeline once and advances a server clock even while clients disconnect. Positions, battery, assignment and metrics stream as current snapshots. Reconnect picks up the current frame. Private shift controls and failure injection remain independent.

POST /api/v1/warehouses/{id}/live accepts action, version and optional speed. Use the version from the socket at the same path, initially an empty string. A stale command returns 409. Connections use the session cookie and APP_ORIGIN. Membership is rechecked periodically. Workers must share JWT_SECRET, database and playback store.

Set WAREHOUSE_REDIS_URL on each worker to use Redis TIME, optimistic transactions and Pub/Sub. Use TLS for remote Redis. The original Windows Start.cmd starts a loopback Redis on 16381 using an ignored config outside Git. Redis sessions expire two hours after the last control command and can be lost on restart. Without Redis the app uses a shared database row, checked approximately once a second, and local server time. Keep server clocks synchronized. Database-backed shifts persist until replaced. Migration wp005 needs SELECT, INSERT and UPDATE on shared_shifts. Run python check_live.py to exercise separate workers with a temporary database and unique Redis namespace.

## Background jobs

Open Saved operations > Background jobs. Operators, managers and administrators may queue or cancel work. Viewers can read results. The last 15 entries are displayed. One active job is allowed per warehouse. A shift report, three-algorithm benchmark, first-available robot breakdown comparison and stock report are read-only. Create reserved orders writes one order per stocked SKU for up to ten products. Inputs are read at execution. Job rows and results stay in the shared database.

StartWorker.cmd starts the local loopback RabbitMQ broker on port 15675, the Celery solo worker and a dispatcher. Keep the launcher running while jobs are needed. It stops dispatching after 30 minutes without new work to limit database use. The broker can remain running. Restart the launcher if needed. The public app can accept jobs while offline. Jobs wait until a dispatcher and worker run. Polling can keep Neon compute active. For another machine install requirements.txt, set WAREHOUSE_DATABASE_URL and WAREHOUSE_AMQP_URL privately and run python start_worker.py with access to the same database. WAREHOUSE_IDLE_SECONDS=0 disables idle exit for dedicated workers.

Migration wp006 requires SELECT, INSERT and UPDATE on warehouse_jobs. The API commits a durable job before returning HTTP 202. The dispatcher leases due rows and publishes IDs to warehousepilot.jobs.v1. Workers claim via conditional update, recheck membership, and commit batch stock changes with completion. A cancelled running task may finish computing, but its results and stock changes are discarded. Stale running claims are eligible for recovery after five minutes. Up to three attempts are allowed. Progress reflects job stages, not a time estimate.

POST /api/v1/warehouses/{id}/jobs with kind simulation, benchmark, inventory, breakdown or batch. GET the same path for history, GET /jobs/{job_id} under the warehouse for detail, or POST /jobs/{job_id}/cancel to cancel.

## Task allocation

In Saved operations > Private shift simulator, choose Priority queue (default), Hungarian or OR-Tools min-cost flow. The simulate endpoint accepts allocation values priority, hungarian and ortools. Shared playback keeps priority scheduling. Select Task allocation benchmark under Background jobs to run all three with cooperative routing on one snapshot. This job requires the worker.

Each simulated second, the optimized policies match idle robots above 35% battery to pending orders. Costs combine grid steps to a shelf and packing station, two service ticks, priority penalties (0/12/24), estimated battery headroom and eight points per active picker targeting the same shelf. Candidate pairs must have an estimated route to packing and a charger with four steps of margin. Dynamic detours may consume additional charge. Priority is a soft preference. Hungarian minimizes the assignment matrix with dummy idle columns. OR-Tools adds increasing marginal costs for simultaneous picks from one shelf. These are rolling decisions, with no guarantee of a globally shortest shift.

Run python -m unittest discover for small exact solver checks and seed-42 scenario integration tests.

## Disruption and recovery

In Saved operations, load a private shift, pause or scrub to the desired time, and choose a disruption. Compare recovery replays the best of three dispatch policies from that second onward. The simulator ranks runs by most orders packed, then least elapsed time, then fewest robot waits. The original shift is a separate reference. The comparison never commits operational changes.

POST /api/v1/warehouses/{id}/simulate accepts a disruption object with kind (robot, aisle, stock, surge, packing or charging), tick, optional target and duration (5 to 300 seconds). Aisle selection uses upcoming baseline traffic. A surge adds up to 20 urgent synthetic orders for the rest of the shift. Other disruptions expire automatically. One disruption per experiment is supported. Reset before running another or using manual failures.

## Step 15 — Warehouse assistant

Open **Saved operations**, select or generate a warehouse, and find **AI assistant** above the jobs panel. Try “Robot batteries” or “What if an aisle is blocked?”

The authenticated endpoint POST /api/v1/warehouses/{warehouse_id}/assistant/ask accepts `{"question":"Warehouse overview","gemini":false}`. LangGraph routes each question to scoped stock, fleet and order queries or a recovery experiment. The experiment starts a simulated disruption at tick zero with a default duration of 60 seconds and ranks the existing recovery policies. Results describe saved data or a simulated shift. The assistant cannot modify records or control a running shift.

Local keyword routing is the default. Set GEMINI_API_KEY on the server to enable optional Gemini planning (GEMINI_MODEL defaults to gemini-3.1-flash-lite). Each opted-in request sends the question to Google with a fixed classification prompt and schema. Never include sensitive details in a prompt. The server builds the answer from its own tools and labels local fallback when Gemini is unavailable. Run `python -m unittest test_assistant` to check routing, isolation and fallback without using quota.

## Step 16 — Predictive analytics

In **Saved operations**, select a warehouse and scroll below the assistant. Switch between 7 and 14 days to see projected demand, the first day cumulative demand reaches available stock, and the extra whole units needed over the horizon. No receipts are assumed. Reserved stock is already excluded from availability.

GET /api/v1/warehouses/{warehouse_id}/predictions?days=7 accepts 1–14 days for authorized warehouse members. It never writes records or calls Gemini. Both models use NumPy and reproducible synthetic scenarios. They should not be used for real purchasing or servicing decisions.

- Demand uses SKU-seeded Poisson counts with weekday effects, trend and an intensity adjustment for current reservations. A pooled ridge regression uses lagged demand and rolling averages. The last 14 of 84 days are held out for recursive evaluation against a repeating-week baseline, then the model is refit on all days.
- Next-shift maintenance risk uses saved battery charge and simulated hours and vibration seeded by robot code. A logistic regression learns from 2,400 generated shift outcomes. Brier scores on 600 held-out shifts compare it with a constant training-set event rate. Robots already under maintenance receive no prediction.

Run `python -m unittest test_predictions` for access, reproducibility, horizon, empty warehouse and read-only checks.

## Step 17 — Decision support

In **Saved operations → AI assistant**, select **Restock & inspection plan** and press **Ask assistant**. Optional Gemini classification receives only the question and fixed instructions. Local rules also support separate restock and inspection questions. The existing authenticated assistant endpoint accepts the same payload.

LangGraph routes planning requests through the Step 16 forecast and a deterministic recommendation step. The default stock horizon is seven days. Specify a number of days from 1 to 14, or ask for two weeks. With no incoming deliveries, recommendations cover the projected shortfall in whole units. The summary totals all affected SKUs and shows the first five by earliest depletion, then largest shortage. Next-shift inspection recommendations list up to three robots ranked by simulated risk, excluding those already in maintenance.

The forecast is synthetic. Advice assumes no purchasing budget, lead times or safety stock. No orders are placed and robot status is unchanged. Re-run after changing records.

## Step 18 — Digital twin and what-if analysis

Open **Saved operations → Digital twin & what-if analysis → Load twin**. A saved floor, 1–16 placed robots, charging and packing stations, and 1–150 reserved orders are required. A generated Normal warehouse is a ready-to-run example.

The twin is a point-in-time copy of saved simulation inputs. It does not stream physical sensor data or follow a running live shift. The baseline uses priority allocation. Both shifts use cooperative A* and start from the same saved inputs. Change just one factor to measure its effect.

- Select a floor tool and click tiles to add or remove robots, packing stations, chargers or obstacles. Click a changed tile again to undo it. Up to 16 temporary edits are allowed. New robots start idle with 100% battery.
- Change demand from 50% to 200% within the order limit. The engine samples or repeats orders at regular intervals across the priority-sorted queue. This tests handling capacity and does not reserve extra inventory.
- Choose priority, Hungarian or OR-Tools allocation. Compare packed orders, waits and completion times. Compare throughput when workloads differ. An unfinished shift is never marked faster. Playback uses one clock and freezes each shift at its final frame.

GET /api/v1/warehouses/{warehouse_id}/twin loads the scoped snapshot. POST to the same path with its snapshot digest, demand percentage, allocation and edits. The server reconstructs the source and rejects stale snapshots with HTTP 409. Neither route changes warehouse records. Reloading discards edits and refreshes the snapshot. Run `python -m unittest test_twin` to verify isolation, validation, baseline parity and fleet changes.

## Step 19 — Scenario optimization

In **Saved operations → Digital twin & what-if analysis**, load the twin, choose a demand level and any floor edits, then select **Optimize scenarios**. The current row represents that draft. Load a ranked result to replace the draft and select Compare shifts to replay it against the original saved warehouse. No operational data changes.

POST /api/v1/warehouses/{warehouse_id}/twin/optimize takes the same fields as the twin comparison plus goal (fastest or lean). The search runs priority, Hungarian and OR-Tools allocation on identical orders with cooperative A*. It tests the draft fleet and up to two adjacent sizes. It removes a robot under maintenance first, otherwise the lowest charge, and places one fully charged robot at the empty tile with the lowest summed Manhattan distance to requested shelves. Existing draft edits are preserved. Fleet, space and edit limits can reduce the search below nine runs.

Fastest minimizes completion time, breaking ties by smaller fleet then fewer waits. Lean minimizes fleet size among completed shifts within 10% of the best time, then time and waits. Unfinished runs rank last. No winner is recommended if none finish. Results describe this bounded simulation search, not guaranteed global optima or physical throughput.

The AI assistant can also optimize the saved queue with “Optimize my fleet for the fastest shift” or “Find a lean fleet”. Gemini (optional) or local rules classify the request. LangGraph invokes the same simulation search on the server and reports the top three. Use the twin controls for custom draft demand and layout changes.

## Step 20 — Observability

Open [WarehousePilot in Grafana](http://127.0.0.1:3000/d/warehousepilot/warehousepilot-7c-operations), [Prometheus targets](http://127.0.0.1:9090/targets) and [alert rules](http://127.0.0.1:9090/alerts) on the monitoring computer. These ports bind to loopback. Anyone using that computer can view the dashboard and query metrics. Keep them off public networks.

### Setup on a new machine

1. Install the API dependencies. Run `python monitoring/init_keys.py` once. The three untracked key files are separate. Keep them private. Grafana uses grafana.key for the initial administrator password. Viewing requires no login.
2. Start the API. GET /metrics uses the bearer token in WP_METRICS_TOKEN or, if unset, monitoring/metrics.key. It returns 404 when unconfigured and 401 for missing or incorrect credentials when enabled. A metrics key grants no warehouse access.
3. For the cloud job, replace the hostname in monitoring/prometheus.yml with your own deployment before sending credentials. Store the contents of cloud.key as the deployed WP_METRICS_TOKEN secret, then redeploy. For local-only monitoring remove the warehousepilot-cloud job before starting. Cloud polling may keep the deployment awake.
4. Choose one launcher. The Windows launcher expects extracted Prometheus 3.17.0 and Grafana OSS 13.4.0 Windows AMD64 releases in WP_MONITOR_HOME (default ../../work/wp-monitor), under prometheus-3.17.0.windows-amd64 and grafana-13.4.0. Run StartMonitoring.cmd, or `python monitoring/windows.py`. Use `StartMonitoring.cmd stop` to stop both. Configuration, service logs, Grafana state and Prometheus samples are in the runtime folder under WP_MONITOR_HOME.
5. Alternatively on Docker Desktop, run `docker compose -f monitoring/compose.yaml up -d`. This uses host.docker.internal:8020 for the local API. Stop with `docker compose -f monitoring/compose.yaml down`. The volumes persist. Do not run both launchers together.

### Reading the dashboard

Prometheus scrapes local every 15 seconds and cloud every minute while monitoring is running. Local retention is seven days or 512 MB, whichever limit is reached first. UP means a successful metrics scrape. Check /health separately for database connectivity. Rate panels need at least two samples and activity. Simulation attempts include internal optimizer trials. A blank panel may indicate no events. Metrics are per API process and reset on restart. Separate Celery workers and cloud replicas are not aggregated. The process memory metric requires platform support.

The rules page flags failed scrapes for three minutes, repeated server errors and sustained high p95 latency. These are local Prometheus rules without email or chat notifications. Default thresholds are starting points for this simulator.

The API emits JSON events on stderr. Correlate the X-Request-ID response header with request_id in http.completed, simulation.finished and assistant.answered. The events use route templates and fixed categories, excluding query strings, credentials, account IDs, prompts and bodies. Platform access logs are separate. Prometheus stores metrics, not application logs. Run `python -m unittest test_observability` for access and redaction checks.

## Step 21 — Docker Compose

Use Docker with Linux containers, Compose v2 or newer and Python 3. On Windows run StartStack.cmd from a terminal. The equivalent commands from the repository root are

    python init_stack.py
    docker compose --env-file .env.compose build api
    docker compose --env-file .env.compose up -d --wait --wait-timeout 180

Open http://127.0.0.1:8021 and register a separate account. The stack uses its own PostgreSQL volume, separate session cookie and generated credentials. Keep .env.compose private and retain it when restarting existing volumes. No Neon or Gemini key is copied. Optionally set WP_STACK_GEMINI_KEY for this stack only.

The non-root API serves the bundled dashboard. The migration container runs once before application startup. Redis handles shared shifts. A dispatcher relays database jobs to RabbitMQ and Celery workers execute them. Only the API publishes a host port. Routing defaults to the in-memory grid. To include Neo4j and its one-time grid seed, use this command instead of the default up command

    docker compose --env-file .env.compose -f compose.yaml -f compose.graph.yaml up -d --wait --wait-timeout 300

For the graph variant include both -f arguments in subsequent Compose commands. These examples use the default stack

    docker compose --env-file .env.compose ps -a
    docker compose --env-file .env.compose logs --tail 50 api worker dispatcher
    docker compose --env-file .env.compose up -d --scale worker=2
    docker compose --env-file .env.compose down

Down preserves persistent volumes. Keep one dispatcher. Rebuild api after application changes before bringing the stack back up. Run docker build --target tests . for the Linux unit suite. The manual Compose integration workflow on GitHub uses a disposable stack with Neo4j and checks role permissions, Redis WebSockets, queued work, metrics and dashboard access. It does not deploy the app.

## Step 22 — Continuous integration and delivery

The WarehousePilot CI/CD workflow checks pull requests targeting warehousepilot and pushes to that branch. It builds the dashboard, checks the frontend simulation, runs Python tests in Docker and exercises the PostgreSQL, Redis, RabbitMQ, Celery and Neo4j stack with temporary credentials. No production token is used by the test job.

Successful pushes to warehousepilot automatically publish the tested frontend and selected backend sources to the existing FastAPI Cloud app. The production environment is restricted to that branch. Its FASTAPI_CLOUD_TOKEN secret must be renewed before expiration. Deployment runs are serialized and check the branch head before publishing. The release job checks the live API version, database health and exact dashboard bytes. A failed verification requires investigation and does not automatically roll back. Revert the offending commit on warehousepilot to rebuild and release the prior code.

For a manual run select Actions → WarehousePilot CI/CD → Run workflow. Leave release unchecked for testing only. Only the current warehousepilot head can be released. Cloud deployment does not start the Compose services or migrate the live database.

## Step 23 — Security and performance

The ASGI guard caps write bodies at 256 KiB and applies rolling 60-second limits using the client address supplied by the server. Configure trusted proxy addresses at the hosting layer. The application does not parse arbitrary forwarding headers. Each API process has its own bounded in-memory buckets. Restarts reset them, replicas multiply effective capacity and users behind a shared IP share limits.

- 360 HTTP API requests overall per client, including narrower budgets.
- 15 combined login and registration requests. Separate limits of 15 for sample generation, job submission and Gemini requests.
- 30 combined simulations, assistant requests and twin comparisons, 60 prediction requests and 8 optimizer requests including those routed through LangGraph.
- 30 WebSocket connection attempts. HTTP throttling returns 429 and Retry-After. A rejected socket is closed before acceptance.

Responses include framing, content type, referrer, permissions and cache controls. HTTPS responses include HSTS. The CSP restricts framing, objects and base URLs. Gzip applies to eligible responses from 2 KiB. Forecast caching retains at most 64 model results for warehouses of up to 150 products. Keys include site, SKUs, reservations and horizon. Authorization and available stock are read on every request.

Run python load_check.py for a fixed six-client, 120-request ASGI read benchmark against temporary SQLite. It runs during the Linux build and fails on unexpected status codes. It excludes Internet latency, PostgreSQL, live traffic, external AI and production capacity testing. Latencies are diagnostic and vary by runner. The workflow deploys only after tests pass.

## Step 24 — Workspace navigation

The overview runs an unsaved sample. Use the Saved operations shortcuts for the AI assistant, digital twin, forecasts or setup. On narrow screens the workspace and warehouse tool menus replace the desktop navigation.

In Saved operations, choose Setup to create or generate a warehouse and manage team access. Use the warehouse selector above the tool menu to switch facilities. The tool menu separates simulation, live playback, background jobs, floor editing, inventory, orders and robots. Switching tools within the same warehouse preserves drafts. Save changes before switching warehouses, leaving Saved operations or reloading. Expand Suggested questions in the assistant for examples.
