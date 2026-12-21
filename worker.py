"""Celery consumes IDs only. Neon records are the durable outbox and results."""
from functools import lru_cache
import os
from pathlib import Path
import time
from celery import Celery
from fastapi import HTTPException
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from jobs import Job
from operations import Order, Product, require
from simulation import Incident, run, snapshot
from storage import database_url
from start_worker import state

url = os.getenv("WAREHOUSE_AMQP_URL")
if not url:
    url = "amqp://warehouse:"+ (state/"worker.key").read_text().strip()+"@127.0.0.1:15675//"
queue = Celery("warehousepilot", broker=url)
queue.conf.update(task_default_queue="warehousepilot.jobs.v1",accept_content=["json"],
                  task_serializer="json",task_ignore_result=True,task_acks_late=True,
                  worker_prefetch_multiplier=1,broker_connection_retry_on_startup=True,
                  broker_transport_options={"confirm_publish":True})


@lru_cache
def engine():
    return create_engine(database_url(Path(__file__).resolve().parent),pool_pre_ping=True,hide_parameters=True)


def owned(job_id, attempt):
    return update(Job).where(Job.id==job_id,Job.attempts==attempt,Job.status=="running")


def authorize(db, job):
    db.info["uid"]=job.requester
    require("operator","manager")(job.warehouse_id,db)


def process(db, job):
    authorize(db,job)
    site=job.warehouse_id
    if job.kind=="inventory":
        products=db.scalars(select(Product).where(Product.warehouse_id==site)).all()
        return dict(products=len(products),available=sum(p.available for p in products),
                    reserved=sum(p.reserved for p in products),
                    low_stock=sum(p.available<=10 for p in products))
    if job.kind=="batch":
        products=db.scalars(select(Product).where(Product.warehouse_id==site,Product.available>0)
                            .order_by(Product.id).limit(10).with_for_update()).all()
        if not products:
            raise HTTPException(422,"Receive stock before creating a batch.")
        for product in products:
            product.available-=1
            product.reserved+=1
            db.add(Order(warehouse_id=site, product_id=product.id, quantity=1,status="reserved"))
        return dict(orders_created=len(products),units_reserved=len(products))

    job_id,attempt,kind=job.id,job.attempts,job.kind
    source=snapshot(site,db)
    db.rollback()
    cases={"cooperative":("cooperative",[])}
    if kind=="allocation":
        cases={k:("cooperative",[]) for k in ("priority","hungarian","ortools")}
    if kind=="benchmark":
        cases.update(astar=("astar",[]),dijkstra=("dijkstra",[]))
    if kind=="breakdown":
        robot=next((r for r in source["robots"] if r["state"]!="maintenance"),None)
        if not robot:
            raise HTTPException(422,"Restore a robot before simulating a breakdown.")
        cases["failure "+robot["code"]]=("cooperative",[Incident(tick=0,robot=robot["code"],failed=True)])
    result={}
    for label,(method,events) in cases.items():
        shift=run(source,events,method,allocation=label if kind=="allocation" else "priority")
        frames=shift["frames"]
        result[label]=dict(packed=frames[-1][0],orders=len(source["jobs"]),units=frames[-1][1],
                           seconds=len(frames)-1,waits=shift["navigation"]["waits"],end=shift["end"])
        if len(result)<len(cases):
            changed=db.execute(owned(job_id,attempt).values(progress=round(90*len(result)/len(cases))))
            db.commit()
            if not changed.rowcount:
                break
    return result


@queue.task(bind=True,name="warehousepilot.execute",max_retries=2)
def execute(self, job_id):
    with Session(engine(),expire_on_commit=False) as db:
        job=db.scalar(update(Job).where(Job.id==job_id,Job.status.in_(["queued","retrying"]))
                      .values(status="running",attempts=Job.attempts+1,progress=10,due=time.time()+300)
                      .returning(Job))
        db.commit()
        if not job:
            return
        attempt=job.attempts
        try:
            result=process(db,job)
            # Any inventory changes and the terminal transition commit together.
            changed=db.execute(owned(job_id,attempt).values(status="completed",slot=None,
                               progress=100,result=result))
            if changed.rowcount:
                db.commit()
            else:
                db.rollback()
        except Exception as exc:
            db.rollback()
            retry=attempt<3 and (not isinstance(exc,HTTPException) or exc.status_code>=500)
            message=exc.detail if isinstance(exc,HTTPException) else "Worker error. Check service availability."
            changed=db.execute(owned(job_id,attempt).values(
                status="retrying" if retry else "failed",slot=job.warehouse_id if retry else None,
                result={"message":message},due=time.time()+60))
            db.commit()
            if retry and changed.rowcount:
                raise self.retry(countdown=3*attempt)


def relay():
    now=time.time()
    with Session(engine(),expire_on_commit=False) as db:
        jobs=db.scalars(select(Job).where(Job.slot.is_not(None),Job.due<=now)
            .order_by(Job.created).limit(8).with_for_update(skip_locked=True)).all()
        ids=[]
        for job in jobs:
            if job.attempts>=3:
                job.slot=None
                job.status="failed"
                job.result={"message":"Worker timed out."}
            else:
                if job.status=="running":
                    job.status="retrying"
                job.due=now+60
                ids.append(job.id)
        db.commit()
    for job_id in ids:
        execute.apply_async(args=[job_id],retry=False)
    return len(ids)


def dispatch(consumer=None):
    print("WarehousePilot dispatcher active. Ctrl+C stops polling.",flush=True)
    last_work = time.monotonic()
    idle = int(os.getenv("WAREHOUSE_IDLE_SECONDS","1800"))
    while consumer is None or consumer.poll() is None:
        if idle and time.monotonic()-last_work > idle:
            print("Idle timeout. Restart StartWorker.cmd to process more jobs.",flush=True)
            return
        try:
            count=relay()
            if count:
                last_work = time.monotonic()
            time.sleep(1 if count else 10)
        except Exception as exc:
            print("Dispatch retry:",type(exc).__name__,flush=True)
            time.sleep(15)

