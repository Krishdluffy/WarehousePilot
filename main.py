from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Annotated, Literal
from fastapi import Depends, FastAPI, HTTPException, Response, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from auth import private_store, router
import os
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from database import folder, migrate
from cloud import application_url as start
from models import Shipment, Event, record


@asynccontextmanager
async def lifespan(app):
    hosted = bool(os.getenv("DATABASE_URL"))
    if (hosted and not os.getenv("JWT_SECRET")) or (not hosted and not (folder / "local_pg.py").exists()):
        app.state.engine = None
        yield
        return
    engine = create_engine(start(), pool_pre_ping=True, hide_parameters=True)
    if not hosted:
        migrate(engine)
    app.state.engine = engine
    code = folder.parent.parent / "work" / "owner.key"
    app.state.owner_code = None if hosted else (code.read_text().strip() if code.exists() else None)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="FreightPilot", version="0.4", lifespan=lifespan)
app.include_router(router)
from routing import router as route_router
app.include_router(route_router)
from assistant_api import router as assistant_router
app.include_router(assistant_router)
from alerts import router as monitor_router
app.include_router(monitor_router)


@app.middleware("http")
async def protect(request: Request, call_next):
    if app.state.engine is None and request.url.path != "/health":
        return JSONResponse({"detail":"FreightPilot is being configured."}, status_code=503)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        allowed = os.getenv("APP_ORIGIN", "http://127.0.0.1:8010,http://localhost:8010,http://localhost:5173,http://127.0.0.1:5173").split(",")
        if os.getenv("DATABASE_URL"):
            allowed = [os.getenv("APP_ORIGIN") or "https://" + request.url.netloc]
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
Port = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
Status = Literal["booked", "in_transit", "delayed", "delivered"]
url = "/api/v1/shipments"


class Booking(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    origin: Port
    destination: Port
    eta: date
    status: Status = "booked"

    @model_validator(mode="after")
    def check_ports(self):
        if self.origin.casefold() == self.destination.casefold():
            raise ValueError("Choose two different ports")
        return self


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: Port | None = None
    destination: Port | None = None
    eta: date | None = None
    status: Status | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set or None in self.model_dump(exclude_unset=True).values():
            raise ValueError("Provide at least one change and omit null fields")
        return self


class View(Booking):
    id: int


class Snapshot(View):
    shipment_id: int
    action: str
    recorded_at: datetime


DB = Annotated[Session, Depends(private_store)]


def find(db, shipment_id, lock=False):
    query = select(Shipment).where(Shipment.id == shipment_id, Shipment.owner_id == db.info["uid"])
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None or row.archived:
        raise HTTPException(404, "Shipment not found")
    return row


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(folder / "index.html")


@app.get(url)
def list_shipments(db: DB, eta_before: date | None = None) -> list[View]:
    query = select(Shipment).where(Shipment.archived.is_(False), Shipment.owner_id == db.info["uid"])
    if eta_before:
        query = query.where(Shipment.eta < eta_before)
    return db.scalars(query.order_by(Shipment.id.desc())).all()


@app.post(url, status_code=201)
def create_shipment(booking: Booking, db: DB) -> View:
    row = Shipment(owner_id=db.info["uid"], **booking.model_dump())
    record(row, "created")
    db.add(row)
    db.commit()
    return row


@app.get(url + "/{shipment_id}")
def get_shipment(shipment_id: int, db: DB) -> View:
    return find(db, shipment_id)


@app.patch(url + "/{shipment_id}")
def update_shipment(shipment_id: int, changes: Changes, db: DB) -> View:
    row = find(db, shipment_id, True)
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    if row.origin.casefold() == row.destination.casefold():
        raise HTTPException(422, "Choose two different ports")
    if db.is_modified(row):
        record(row, "updated")
    db.commit()
    return row


@app.delete(url + "/{shipment_id}", status_code=204, summary="Archive shipment and retain history")
def archive_shipment(shipment_id: int, db: DB):
    row = find(db, shipment_id, True)
    row.archived = True
    record(row, "archived")
    db.commit()
    return Response(status_code=204)


@app.get(url + "/{shipment_id}/history")
def history(shipment_id: int, db: DB) -> list[Snapshot]:
    events = db.scalars(select(Event).join(Shipment).where(Shipment.owner_id == db.info["uid"], Event.shipment_id == shipment_id).order_by(Event.id)).all()
    if not events:
        raise HTTPException(404, "Shipment not found")
    return events


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8010)
