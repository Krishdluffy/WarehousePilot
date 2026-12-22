from contextlib import asynccontextmanager
from pathlib import Path
import os

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import create_engine, text
from storage import database_url
from safeguards import Guard, Limits
from starlette.middleware.gzip import GZipMiddleware
from observability import Observe, metrics
from assistant import router as assistant_router
from predictions import router as predictions_router
from twin import router as twin_router
from auth import router
from models import Base
from operations import router as operations_router
from jobs import router as jobs_router
from live import router as live_router
from simulation import router as simulation_router
from samples import router as sample_router
from warehouse import router as warehouse_router

folder = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app):
    app.state.limits = Limits()
    url = database_url(folder)
    engine = create_engine(url, hide_parameters=True, pool_pre_ping=True)
    try:
        if engine.dialect.name == "sqlite":
            Base.metadata.create_all(engine)
        else:
            with engine.connect() as conn:
                if conn.scalar(text("SELECT version_num FROM alembic_version")) != "wp006":
                    raise RuntimeError("Warehouse schema upgrade needed")
        app.state.engine = engine
        yield
    finally:
        engine.dispose()


app = FastAPI(title="WarehousePilot", version="0.24.5", lifespan=lifespan)
app.include_router(router)
app.include_router(warehouse_router)
app.include_router(operations_router)
app.include_router(sample_router)
app.include_router(simulation_router)
app.include_router(live_router)
app.include_router(jobs_router)
app.include_router(assistant_router)
app.include_router(predictions_router)
app.include_router(twin_router)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(folder / "index.html")


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        allowed = os.getenv("APP_ORIGIN", "http://127.0.0.1:8020,http://localhost:8020,http://localhost:5173,http://127.0.0.1:5173").split(",")
        if (origin and origin not in allowed) or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail":"Invalid origin"}, status_code=403)
    return await call_next(request)


app.add_middleware(GZipMiddleware, minimum_size=2048, compresslevel=4)
app.add_middleware(Guard)
app.add_middleware(Observe)
app.add_api_route("/metrics", metrics, methods=["GET"], include_in_schema=False)


@app.get("/health", include_in_schema=False)
def health():
    with app.state.engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": conn.dialect.name}


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    return JSONResponse({"detail":"Check the submitted fields."}, status_code=422)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8020, access_log=False)


