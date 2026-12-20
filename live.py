"""Warehouse-scoped, versioned shared playback of immutable simulation frames."""
import asyncio
import json
import os
import secrets
import time
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Literal

import redis
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import Field
from sqlalchemy import ForeignKey, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column, Session
from starlette.concurrency import run_in_threadpool

from auth import current
from operations import Base, DB, Operate, Schema, require, PositiveId
from simulation import simulate, Run

router = APIRouter(prefix="/api/v1/warehouses", tags=["Shared simulation"])
TTL = 7200


class SharedShift(Base):
    __tablename__ = "shared_shifts"
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), primary_key=True)
    version: Mapped[str]
    payload: Mapped[bytes]


@lru_cache
def broker():
    url = os.getenv("WAREHOUSE_REDIS_URL")
    options = dict(socket_timeout=3, socket_connect_timeout=2)
    if url:
        return redis.Redis.from_url(url, **options)
    config = Path(__file__).resolve().parent.parent.parent / "work/wp-redis/redis.conf"
    if os.name == "nt" and config.exists() and not os.getenv("WAREHOUSE_SQL_PLAYBACK"):
        password = next(s.split()[1] for s in config.read_text().splitlines() if s.startswith("requirepass "))
        return redis.Redis(host="127.0.0.1", port=16381, password=password, **options)
    return None


def key(site):
    return os.getenv("WAREHOUSE_REDIS_PREFIX", "warehousepilot") + f":shift:v1:{site}"


def read(db, site, previous=None):
    client = broker()
    if client:
        version = client.hget(key(site),"version")
        if not version:
            return None
        if previous and version.decode() == previous["version"]:
            return previous
        blob = client.hget(key(site),"payload")
    else:
        version = db.scalar(select(SharedShift.version).filter_by(warehouse_id=site))
        if previous and version == previous["version"]:
            return previous
        blob = db.scalar(select(SharedShift.payload).filter_by(warehouse_id=site)) if version else None
    return json.loads(zlib.decompress(blob)) if blob else None


def save(db, site, state, expected):
    blob = zlib.compress(json.dumps(state,separators=(",",":")).encode(),1)
    conflict = HTTPException(409,"Shift changed. Wait for the latest state and retry.")
    client = broker()
    if client:
        with client.pipeline() as pipe:
            try:
                pipe.watch(key(site))
                if (pipe.hget(key(site),"version") or b"").decode() != expected:
                    raise conflict
                pipe.multi()
                pipe.hset(key(site), mapping={"version":state["version"],"payload":blob})
                pipe.expire(key(site),TTL)
                pipe.publish(key(site),state["version"])
                pipe.execute()
            except redis.WatchError:
                raise conflict from None
    else:
        if expected:
            result = db.execute(update(SharedShift).where(
                SharedShift.warehouse_id==site,SharedShift.version==expected
            ).values(payload=blob,version=state["version"]))
            if not result.rowcount:
                raise conflict
        else:
            db.add(SharedShift(warehouse_id=site,version=state["version"],payload=blob))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise conflict from None


def now():
    client = broker()
    if client:
        sec,micro = client.time()
        return sec+micro/1e6
    return time.time()


def position(state, timestamp):
    delta = max(0,timestamp-state["at"]) if state["playing"] else 0
    return min(len(state["frames"])-1,state["tick"]+int(delta*state["speed"]))


class Command(Schema):
    action: Literal["load","start","pause","reset","speed"]
    version: str = Field(max_length=32)
    speed: Literal[1,5,10,20] = 1


@router.post("/{warehouse_id}/live")
def command(site: Operate, body: Command, db: DB):
    try:
        state = read(db,site)
        if (state["version"] if state else "") != body.version:
            raise HTTPException(409,"Another controller changed the shift. Retry after sync.")
        if body.action=="load":
            result = simulate(site,Run(),db)
            state = dict(layout=result["layout"],frames=result["frames"],end=result["end"],
                         codes=[r["code"] for r in result["robots"]],
                         jobs=[j["id"] for j in result["jobs"]],tick=0,playing=False,speed=body.speed)
        elif not state:
            raise HTTPException(409,"Load a shared shift first.")
        timestamp = now()
        if body.action!="load":
            state["tick"] = position(state,timestamp)
            if body.action=="reset":
                state.update(tick=0,playing=False)
            elif body.action=="start":
                if state["tick"]==len(state["frames"])-1:
                    state["tick"]=0
                state["playing"]=True
            elif body.action=="pause":
                state["playing"]=False
            else:
                state["speed"]=body.speed
        state.update(at=timestamp,version=secrets.token_hex(12))
        save(db,site,state,body.version)
        return {"version":state["version"]}
    except redis.RedisError:
        raise HTTPException(503,"Redis unavailable. Check the simulation service.") from None


def refresh(ws, site, previous):
    with Session(ws.app.state.engine) as db:
        db.info["uid"] = current(ws,db).id
        require("viewer","operator","manager")(site,db)
        return read(db,site,previous)


async def disconnected(ws):
    while True:
        if (await ws.receive())["type"]=="websocket.disconnect":
            return


@router.websocket("/{warehouse_id}/live")
async def stream(ws: WebSocket, warehouse_id: PositiveId):
    origins=os.getenv("APP_ORIGIN","http://127.0.0.1:8020,http://localhost:8020,http://localhost:5173,http://127.0.0.1:5173").split(",")
    if ws.headers.get("origin") not in origins:
        await ws.close(code=1008)
        return
    site=warehouse_id
    sub=listener=None
    try:
        state=await run_in_threadpool(refresh,ws,site,None)
        await ws.accept()
        listener=asyncio.create_task(disconnected(ws))
        client=broker()
        if client:
            sub=client.pubsub(ignore_subscribe_messages=True)
            await run_in_threadpool(sub.subscribe,key(site))
        backend="Redis" if client else ws.app.state.engine.dialect.name
        sent=None
        check=heartbeat=0
        while not listener.done():
            clock=time.monotonic()
            if clock>=check:
                state=await run_in_threadpool(refresh,ws,site,state)
                check=time.monotonic()+(4 if client else 1)
            version=state["version"] if state else ""
            tick=position(state,await run_in_threadpool(now)) if state and state["playing"] else (state["tick"] if state else 0)
            if sent!=(version,tick) or clock>=heartbeat:
                packet=dict(backend=backend,version=version,tick=tick)
                if state:
                    last=len(state["frames"])-1
                    packet.update(frame=state["frames"][tick],speed=state["speed"],last=last,
                                  playing=state["playing"] and tick<last,end=state["end"])
                    if not sent or sent[0]!=version:
                        packet.update(layout=state["layout"],codes=state["codes"],jobs=state["jobs"])
                await ws.send_json(packet)
                sent=(version,tick)
                heartbeat=clock+10
            delay=0.2 if state and state["playing"] and tick<len(state["frames"])-1 else 0.6
            if sub:
                if await run_in_threadpool(sub.get_message,timeout=delay):
                    check=0
            else:
                await asyncio.sleep(delay)
    except HTTPException:
        await ws.close(code=1008)
    except (WebSocketDisconnect,OSError):
        pass
    except redis.RedisError:
        await ws.close(code=1013)
    finally:
        if listener:
            listener.cancel()
        if sub:
            await run_in_threadpool(sub.close)

