# API walkthrough

Use the [live Swagger UI](https://warehousepilot.fastapicloud.dev/docs) for schemas and response types, or open /docs on your local instance. The [OpenAPI JSON](https://warehousepilot.fastapicloud.dev/openapi.json) can be imported into an API client. WebSocket messages are covered in the [shared playback notes](engineering-notes.md#shared-playback).

## Walk through a saved warehouse

Register or sign in through the application first. The API uses an HTTP-only session cookie. Swagger UI shares that session when opened on the same origin. For an API client, send the login request first and enable its cookie jar. Use disposable accounts for local experiments.

All warehouse paths below are relative to `/api/v1/warehouses`. Replace `{warehouse_id}` with an ID from your account.

| Method and path | Request or result |
|---|---|
| GET base path | Warehouses you own or can access |
| POST /generate | `{"scenario":"Normal","seed":42}` creates a saved synthetic warehouse |
| GET /{warehouse_id}/inventory | SKU records with available and reserved units |
| GET /{warehouse_id}/orders | Order quantities, statuses and sample metadata |
| GET /{warehouse_id}/robots | Saved robot battery levels and statuses |
| POST /{warehouse_id}/simulate | `{}` runs the default shift and returns a timeline |
| GET /{warehouse_id}/twin | Saved floor, starting fleet and snapshot identifier |
| POST /{warehouse_id}/twin/optimize | Send the snapshot with `{"snapshot":"…","goal":"fastest"}` to rank candidate configurations |
| GET /{warehouse_id}/predictions?days=7 | Seven-day demand projection and simulated maintenance risk |
| POST /{warehouse_id}/assistant/ask | `{"question":"Which robots have low batteries?","gemini":false}` asks without using the provider |
| POST /{warehouse_id}/jobs | `{"kind":"simulation"}` queues a report and returns HTTP 202 |
| GET /{warehouse_id}/jobs/{job_id} | Job status and result, when available |

For shared playback, connect to `ws://` locally or `wss://` on HTTPS at `/api/v1/warehouses/{warehouse_id}/live`. Operators, managers and administrators control playback via POST to the same path and send the current version. A job needs a reachable dispatcher, broker and worker to finish.

Expired sessions return 401. Access is checked against the selected warehouse and role. A stale twin snapshot can return 409. Invalid inputs return 422 and rate-limited HTTP requests return 429 with a retry interval. Responses include request IDs for log lookup.
