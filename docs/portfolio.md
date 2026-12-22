# Portfolio and interview guide

[Live demo](https://warehousepilot.fastapicloud.dev/) · [Architecture](architecture.md) · [API walkthrough](api.md) · [Verified release](https://github.com/Krishdluffy/WarehousePilot/actions/runs/51042831115)

## Project description

WarehousePilot is a full-stack warehouse simulator for testing robot fleet size, order allocation and inventory decisions. Users generate a realistic synthetic workload, compare configurations through a digital twin, and ask an AI assistant for recommendations backed by simulation and forecast tools.

The GitHub repository is private. Use the live URL in applications and share source access with individual reviewers if needed. Include the Actions link only for reviewers with repository access.

## Three-minute demo

| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | Sign in and generate **Normal shift** from **Setup**. Show the saved overview. | “This seeded warehouse starts with five robots, 30 products and 30 orders. Its records are stored in PostgreSQL.” |
| 0:30–1:20 | Open **Digital twin**. Select **Load twin**, then **Optimize scenarios**. | “Every candidate handles the same queue. The table shows completion time alongside waits and orders packed.” |
| 1:20–2:00 | Load the recommended draft, then **Compare shifts**. Play both timelines. | “We can inspect how the recommended configuration behaves before saving any operational changes.” |
| 2:00–2:40 | Open **AI assistant**. Ask “Which robots should I inspect first?” Expand the trace. Optionally enable Gemini. | “LangGraph selects a tool. The forecast and ranking run on the server. The optional provider sees the question for classification.” |
| 2:40–3:00 | Show **Forecasts** and the architecture diagram. | “The app compares models with simple baselines on synthetic data. Docker Compose and CI exercise the distributed stack.” |

If you have limited interview time, begin with the simulation already open. Use the local assistant mode if the provider is slow. Demonstrate background jobs only with a connected worker.

## Résumé bullets

**Software engineering or backend**

- Built WarehousePilot, a React and FastAPI warehouse simulator with PostgreSQL, role-based access and OpenAPI endpoints for inventory, orders and robot operations.
- Implemented cooperative pathfinding and a digital twin that reduced simulated completion time from 158 to 128 seconds for 30 orders in one seeded comparison, while exposing the traffic-wait trade-off.
- Containerized PostgreSQL, Redis, RabbitMQ, Celery and optional Neo4j with Docker Compose. Automated integration tests and FastAPI Cloud releases through GitHub Actions.

**AI engineering**

- Built a LangGraph assistant that routes warehouse questions to scoped forecasting, recovery and scenario optimization tools. Integrated optional Gemini intent classification with a local fallback.
- Implemented ridge regression and logistic regression with NumPy and evaluated them against simple baselines on held-out synthetic data. Used model outputs to rank replenishment and inspection actions.

Use the bullets that match the role. Keep “simulated” next to timing figures and “synthetic” next to model evaluation results.

## Interview talking points

| Prompt | Talking point |
|---|---|
| How do robots avoid collisions? | Cooperative A* reserves future cells and edges, including waits. Robots replan every tick. Priority and congestion can still produce stalls. |
| How do you make comparisons fair? | Keep the starting inputs and backlog fixed. The 158-to-128 second result changed both fleet size and allocation. To attribute improvement to one factor, rerun with that factor alone. |
| Where does the AI get its answer? | Gemini may classify the question. LangGraph chooses a validated tool. The backend calculates the result using warehouse-scoped data and includes the tool trace. |
| What happens when a worker dies? | Job state persists in PostgreSQL. A dispatcher can requeue stale work. Conditional claims and guarded commits prevent a cancelled job from applying its result. |
| How did you validate performance? | Separate simulation metrics from API latency. Run a bounded concurrent read benchmark against temporary SQLite, and integration tests against the Compose services. Production capacity would need its own controlled test. |
| Where would you improve it? | Use representative telemetry to calibrate the models and evaluate routing on more layouts and demand patterns. Add worker and scheduler monitoring if dedicated workers run in production. |

For a logistics software interview, lead with exception handling, the trade-off between throughput and congestion, and the reproducibility of the simulation. Connect the feature to an operator decision before describing the algorithm.
