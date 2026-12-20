"""Authenticated job submission. One outstanding job per warehouse."""
import secrets
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import ForeignKey, JSON, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from auth import throttle
from operations import Base, DB, Operate, Site, Schema
from simulation import snapshot

router = APIRouter(prefix="/api/v1/warehouses", tags=["Background jobs"])
Kind = Literal["simulation", "benchmark", "allocation", "breakdown", "inventory", "batch"]


class Job(Base):
    __tablename__ = "warehouse_jobs"
    id: Mapped[str] = mapped_column(primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    requester: Mapped[int] = mapped_column(ForeignKey("users.id"))
    slot: Mapped[int | None] = mapped_column(unique=True)
    kind: Mapped[str]
    status: Mapped[str]
    created: Mapped[float]
    due: Mapped[float]
    attempts: Mapped[int]
    progress: Mapped[int]
    result: Mapped[dict] = mapped_column(JSON)


class Submit(Schema):
    kind: Kind


class View(Submit):
    id: str
    status: str
    created: float
    progress: int
    attempts: int
    result: dict


@router.post("/{warehouse_id}/jobs", status_code=202, response_model=View, dependencies=[Depends(throttle)])
def submit(site: Operate, body: Submit, db: DB):
    if body.kind in ("simulation","benchmark", "allocation","breakdown"):
        snapshot(site,db)
    now = time.time()
    job = Job(id=secrets.token_hex(16),warehouse_id=site,requester=db.info["uid"],slot=site,
              kind=body.kind,status="queued",created=now,due=now,attempts=0,progress=0,result={})
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"A job is already queued or running here.") from None
    return job


@router.get("/{warehouse_id}/jobs",response_model=list[View])
def recent(site: Site, db: DB):
    return db.scalars(select(Job).where(Job.warehouse_id==site).order_by(Job.created.desc()).limit(15)).all()


@router.get("/{warehouse_id}/jobs/{job_id}",response_model=View)
def detail(site: Site, job_id: str, db: DB):
    job = db.get(Job,job_id)
    if not job or job.warehouse_id!=site:
        raise HTTPException(404,"Job not found.")
    return job


@router.post("/{warehouse_id}/jobs/{job_id}/cancel")
def cancel(site: Operate, job_id: str, db: DB):
    changed = db.execute(update(Job).where(Job.id==job_id,Job.warehouse_id==site,Job.slot==site)
                         .values(slot=None,status="cancelled"))
    if not changed.rowcount:
        raise HTTPException(409,"Job already finished or unavailable.")
    db.commit()
    return {"status":"cancelled"}

