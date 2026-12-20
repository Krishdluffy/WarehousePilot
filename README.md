# WarehousePilot

A warehouse operations simulator in development. This first milestone includes FastAPI accounts, a React floor inspector and a synthetic layout with 18 shelves, three robots and two packing stations. Positions are static. All accounts see the same read-only layout.

## Run locally

Use Python 3.11 or 3.12 in a virtual environment. Install dependencies with `python -m pip install -r requirements.txt` and run `python main.py`. Open http://127.0.0.1:8020 and create a local account. The original Windows workspace also supports Start.cmd.

Accounts persist in the ignored warehouse.db SQLite file. The default signing key changes on restart. No Neon or Gemini credentials are needed. The API reference is at /docs.

## Development

Run `python -m unittest test_workspace` to test the API with a temporary database. In frontend run `npm ci` and `npm run build`, then copy dist/index.html into the repository root.

The prior application is preserved on backup/freightpilot. This branch replaces the shipment interface and endpoints. Orders, inventory, movement, background jobs and AI are future milestones.
