"""Integration test. Use dedicated disposable Redis and RabbitMQ services only."""
import json
import os
import time
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from uuid import uuid4
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from celery.contrib.testing.worker import start_worker
from fastapi.testclient import TestClient
from models import Shipment
from main import app
import monitor


@unittest.skipUnless(os.getenv("TEST_QUEUE")=="1" and monitor.enabled, "Requires test broker and cache")
class QueueTest(unittest.TestCase):
    def test_monitor(self):
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread":False})
        name = "test."+uuid4().hex
        original = monitor.queue.conf.task_default_queue
        monitor.queue.conf.task_default_queue = name
        self.addCleanup(setattr, monitor.queue.conf, "task_default_queue", original)
        with patch("main.start"), patch("main.create_engine",return_value=engine), \
             patch("monitor.database",return_value=engine), \
             patch("monitor.key",side_effect=lambda uid:name+str(uid)), \
             patch("alerts.key",side_effect=lambda uid:name+str(uid)), TestClient(app) as client:
            redis = monitor.cache()
            self.addCleanup(redis.delete,name+"1",name+"2",name+"1:cooldown")
            path="/api/v1/monitor"
            self.assertEqual(client.get(path).status_code,401)
            for user in ("second","first"):
                self.assertEqual(client.post("/api/v1/auth/register",json={
                    "email":user+"@example.com","password":uuid4().hex}).status_code,201)
            with Session(engine) as db, db.begin():
                for owner,status,days,archived in [(2,"booked",-2,False),(1,"delayed",-2,False),
                    (2,"delivered",-3,False),(2,"booked",-3,True),(2,"booked",3,False)]:
                    db.add(Shipment(owner_id=owner,status=status,archived=archived,
                           eta=date.today()+timedelta(days=days),origin="Mumbai",destination="Dubai"))
            with start_worker(monitor.queue, pool="solo",perform_ping_check=False,shutdown_timeout=20):
                self.assertEqual(client.post(path+"/refresh").status_code,202)
                self.assertEqual(client.post(path+"/refresh").status_code,429)
                for _ in range(60):
                    if redis.exists(name+"2"):break
                    time.sleep(.2)
                self.assertEqual(client.get(path).json()["overdue"],[1])
                self.assertGreater(redis.ttl(name+"2"),0)
                monitor.schedule.delay()
                for _ in range(60):
                    if redis.exists(name+"1"):break
                    time.sleep(.2)
                self.assertEqual(json.loads(redis.get(name+"1"))["overdue"],[2])
                self.assertEqual(client.get(path).json()["overdue"],[1])
