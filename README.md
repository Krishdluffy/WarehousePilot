# WarehousePilot

A warehouse operations simulator in development. This first milestone includes FastAPI accounts, a React floor inspector and a synthetic layout with 18 shelves, three robots and two packing stations. Step 2 adds a browser-only dashboard with 54 sample orders, shelf stock, robot assignments and throughput. Playback opens 52 seconds into a sample shift. Reset returns to the beginning. Reloading discards playback state. Robot motion follows scripted lanes and packing is a timed handoff.

## Run locally

Use Python 3.11 or 3.12 in a virtual environment. Install dependencies with `python -m pip install -r requirements.txt` and run `python main.py`. Open http://127.0.0.1:8020 and create a local account. The original Windows workspace also supports Start.cmd.

Accounts persist in the ignored warehouse.db SQLite file. The default signing key changes on restart. No Neon or Gemini credentials are needed. The API reference is at /docs.

## Development

Run `python -m unittest test_workspace` to test the API with a temporary database. In frontend run `npm ci` and `npm run build`, then copy dist/index.html into the repository root.

The prior application is preserved on backup/freightpilot. This branch replaces the shipment interface and endpoints. Persistent orders and inventory, autonomous routing, background jobs and AI are future milestones. Run node --experimental-strip-types shift.test.mjs in frontend with Node 22.16 to check the demo.

