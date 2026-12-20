import json
from fastapi import APIRouter, Depends, HTTPException
from redis import RedisError
from kombu.exceptions import OperationalError
from auth import current
from monitor import enabled, cache, key, publish

router = APIRouter(prefix="/api/v1/monitor", tags=["ETA monitoring"])


@router.get("")
def latest(user=Depends(current)):
    if not enabled:
        return {"state":"disabled"}
    try:
        raw = cache().get(key(user.id))
        return {"state":"ready", **json.loads(raw)} if raw else {"state":"waiting"}
    except RedisError:
        return {"state":"unavailable"}


@router.post("/refresh", status_code=202)
def refresh(user=Depends(current)):
    if not enabled:
        raise HTTPException(503,"Monitor is disabled.")
    cooldown = key(user.id)+":cooldown"
    try:
        if not cache().set(cooldown,"1",ex=30,nx=True):
            raise HTTPException(429,"Wait 30 seconds between checks.")
        publish(user.id)
    except (RedisError, OperationalError, OSError, TimeoutError):
        raise HTTPException(503,"Monitor unavailable. Try again in 30 seconds.")
    return {"state":"queued"}
