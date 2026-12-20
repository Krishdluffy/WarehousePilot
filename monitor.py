"""Read-only ETA checks. Broker messages carry only an integer account ID."""
import os
from datetime import datetime, timezone
from functools import lru_cache
from celery import Celery
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError
from cloud import application_url
from models import Shipment, User

broker = os.getenv("RABBITMQ_URL")
cache_url = os.getenv("REDIS_URL")
enabled = bool(broker and cache_url)
queue = Celery("freightpilot", broker=broker)
queue.conf.update(
    task_default_queue="freightpilot.eta", task_ignore_result=True,
    task_serializer="json", accept_content=["json"], timezone="UTC",
    broker_connection_timeout=3, task_publish_retry=False,
    broker_transport_options={"confirm_publish": True},
    worker_prefetch_multiplier=1,
    beat_schedule={"scan-accounts":{"task":"eta.schedule","schedule":900.0,
                                    "options":{"expires":850}}},
)


@lru_cache
def cache():
    if not enabled:
        raise RuntimeError("Set REDIS_URL and RABBITMQ_URL")
    return Redis.from_url(cache_url, decode_responses=True, socket_timeout=2,
                          socket_connect_timeout=2, retry=Retry(NoBackoff(),0))


@lru_cache
def database():
    return create_engine(application_url(), pool_pre_ping=True, hide_parameters=True,
                         pool_size=2, max_overflow=1)


def key(uid):
    return f"freightpilot:eta:v1:{uid}"


def publish(uid):
    if not enabled:
        raise RuntimeError("Queue disabled")
    scan.apply_async(args=[uid], expires=600, retry=False)


retries = dict(autoretry_for=(OperationalError, RedisError, OSError),
               retry_backoff=5, retry_jitter=True, max_retries=3, acks_late=True)


@queue.task(name="eta.scan", **retries)
def scan(uid):
    if type(uid) is not int or uid < 1:
        raise ValueError("Invalid account")
    now = datetime.now(timezone.utc)
    query = select(Shipment.id).where(
        Shipment.owner_id == uid, Shipment.archived.is_(False),
        Shipment.status != "delivered", Shipment.eta < now.date()
    ).order_by(Shipment.id)
    with database().connect() as db:
        ids = db.scalars(query).all()
    # One expiring snapshot per user. A retry replaces it without duplicate alerts.
    import json
    cache().set(key(uid), json.dumps({"checked_at":now.isoformat(), "overdue":ids}), ex=2100)


@queue.task(name="eta.schedule", **retries)
def schedule():
    with database().connect() as db:
        users = db.scalars(select(User.id)).all()
    for uid in users:
        publish(uid)
