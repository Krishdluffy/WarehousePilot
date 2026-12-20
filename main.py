from contextlib import asynccontextmanager
from pathlib import Path
import os

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import create_engine, URL
from auth import router
from models import Base
from operations import router as operations_router
from warehouse import router as warehouse_router

folder = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app):
    url = URL.create("sqlite", database=str(folder / "warehouse.db"))
    engine = create_engine(url, hide_parameters=True)
    try:
        Base.metadata.create_all(engine)
        app.state.engine = engine
        yield
    finally:
        engine.dispose()


app = FastAPI(title="WarehousePilot", version="0.3.0", lifespan=lifespan)
app.include_router(router)
app.include_router(warehouse_router)
app.include_router(operations_router)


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
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok" if app.state.engine is not None else "setup"}


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    return JSONResponse({"detail":"Check the submitted fields."}, status_code=422)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8020)

