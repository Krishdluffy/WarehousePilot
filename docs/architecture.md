# Architecture and data model

## Deployment topology

```mermaid
flowchart LR
    Browser["React workspace"] -->|"REST and WebSockets"| API["FastAPI API"]
    API --> DB[("PostgreSQL / Neon")]
    API --> Sim["Simulation and scenario optimizer"]
    Sim --> Grid["In-memory grid or Neo4j"]
    API --> Agent["LangGraph assistant"]
    Agent -->|"Optional question classification"| Gemini["Gemini"]
    Agent --> Sim
    Agent --> Forecast["NumPy forecasting"]
    API -->|"Optional shared clock and updates"| Redis[("Redis")]
    Dispatcher["Job dispatcher"] -->|"Lease due jobs"| DB
    Dispatcher -->|"Publish job IDs"| MQ["RabbitMQ"]
    MQ --> Worker["Celery worker"]
    Worker --> Sim
    Worker -->|"Persist results"| DB
    Prometheus["Prometheus"] -->|"Protected metrics scrape"| API
    Grafana["Grafana"] --> Prometheus
```

The React bundle is served by FastAPI. The public app runs on FastAPI Cloud with Neon. The full Compose stack supplies PostgreSQL, Redis, RabbitMQ and Celery, with Neo4j available through an overlay. Configure a worker against the same database to execute queued jobs. Without Redis, shared playback stores state in PostgreSQL and polls for updates. Without Neo4j, routing uses an equivalent in-memory grid. Grafana and Prometheus can run independently of the app.

## Assistant and optimization flow

```mermaid
sequenceDiagram
    actor Operator
    participant API as FastAPI
    participant Agent as LangGraph
    participant Gemini
    participant Tools as Warehouse tools
    Operator->>API: Ask a warehouse question
    API->>API: Check session, role and request limits
    API->>Agent: Pass question and warehouse scope
    opt Gemini enabled for this question
        Agent->>Gemini: Question and classification instructions
        Gemini-->>Agent: Validated intent or local fallback
    end
    Agent->>Tools: Select a scoped read or simulation
    Tools-->>Agent: Records, forecasts or ranked simulation metrics
    Agent-->>Operator: Answer and tool trace
```

A scenario search keeps the order queue and chosen layout fixed while testing the draft fleet and adjacent fleet sizes, where feasible. Each fleet option uses up to three allocation policies. Candidates that complete the queue rank before incomplete runs. The lean objective favors fewer robots within 10% of the fastest completed shift. The chosen result remains a draft.

The dispatcher leases due database jobs before publishing their IDs. Celery workers claim jobs through conditional updates and recheck access before processing. The final state and any inventory changes commit together. This supports retry and cancellation without treating broker delivery as proof that a job completed.

## Database relationships

```mermaid
erDiagram
    users ||--o{ facilities : owns
    users ||--o{ memberships : holds
    facilities ||--o{ memberships : grants
    facilities ||--o{ products : stocks
    facilities ||--o{ robots : registers
    facilities ||--o{ orders : receives
    products ||--o{ orders : fulfills
    orders ||--o| sample_orders : annotates
    facilities ||--o| floor_plans : configures
    facilities ||--o| shared_shifts : plays
    facilities ||--o{ warehouse_jobs : queues
    users ||--o{ warehouse_jobs : requests

    memberships {
        int warehouse_id PK, FK
        int user_id PK, FK
        string role
    }
    floor_plans {
        int warehouse_id PK, FK
        int version
        json layout
    }
    orders {
        int id PK
        int warehouse_id FK
        int product_id FK
        int quantity
        string status
    }
    warehouse_jobs {
        string id PK
        int warehouse_id FK
        int requester FK
        int slot UK
        string status
        json result
    }
```

The facility ID scopes access throughout the API. Floor plans use a version for optimistic updates. The nullable unique job slot permits one active job per warehouse. Generated orders can carry synthetic arrival and priority metadata. The relational schema is versioned in [Alembic migrations](../migrations/versions/).

## Release flow

```mermaid
flowchart LR
    Commit["Pull request or branch push"] --> CI["React build and Linux tests"]
    CI --> Compose["Isolated Compose integration"]
    Compose --> Artifact["Verified dashboard and API sources"]
    Artifact -->|"Successful trusted branch push"| Cloud["FastAPI Cloud"]
    Cloud --> Check["Check API version, database health and dashboard bytes"]
```

The production credential is scoped to the release environment. CI runs the service integration and load check with temporary data.
