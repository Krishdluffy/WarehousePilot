import unittest
from unittest.mock import patch
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool
from main import app, url
from local_pg import start
import os


class ShipmentTests(unittest.TestCase):
    def test_lifecycle(self):
        if os.getenv("TEST_POSTGRES"):
            admin = make_url(start())
            name = "test_" + uuid4().hex
            server = create_engine(admin, isolation_level="AUTOCOMMIT")
            with server.connect() as conn:
                conn.exec_driver_sql("CREATE DATABASE " + name)
            def cleanup():
                with server.connect() as conn:
                    conn.exec_driver_sql("DROP DATABASE " + name)
                server.dispose()
            self.addCleanup(cleanup)
            engine = create_engine(admin.set(database=name))
        else:
            engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        with patch("main.start"), patch("main.create_engine", return_value=engine), TestClient(app) as c:
            self.assertTrue(inspect(engine).get_indexes("shipment_events"))
            self.assertTrue(inspect(engine).get_indexes("shipments"))
            data = dict(origin="Mumbai", destination="Dubai", eta="2027-03-12")
            self.assertEqual(c.get("/").status_code, 200)
            auth = "/api/v1/auth/"
            app.state.owner_code = "test-only"
            member = dict(email="client@example.com", password=uuid4().hex)
            owner = dict(email="owner@example.com", password=uuid4().hex)
            self.assertEqual(c.get(url).status_code, 401)
            self.assertEqual(c.post(auth+"register",json=dict(member,role="owner")).status_code,422)
            self.assertEqual(c.post(auth+"register",json=dict(member,owner_code="wrong")).status_code,403)
            self.assertEqual(c.post(auth+"register",json=member).json()["role"],"member")
            self.assertEqual(c.post(auth+"register",json=member).status_code,409)
            self.assertEqual(c.post(url, json=data).status_code, 201)
            path = url + "/1"
            from models import Shipment, record
            from sqlalchemy.orm import Session
            from datetime import date
            with Session(engine) as db:
                old = Shipment(origin="Old",destination="Port",eta=date.today(),status="booked")
                record(old,"imported")
                db.add(old)
                db.commit()
            self.assertEqual(len(c.get(url).json()),1)
            token=c.cookies.get("freight_session")
            self.assertEqual(c.post(auth+"logout").status_code,200)
            self.assertEqual(c.get(url,headers={"Cookie":"freight_session="+token}).status_code,401)
            self.assertEqual(c.post(auth+"register",json=dict(owner,owner_code="test-only")).json()["role"],"owner")
            self.assertEqual(c.get(url).json()[0]["origin"],"Old")
            self.assertEqual(c.get(path).status_code,404)
            self.assertEqual(c.get(path+"/history").status_code,404)
            self.assertEqual(c.patch(path,json={"status":"delayed"}).status_code,404)
            self.assertEqual(c.delete(path).status_code,404)
            self.assertEqual(c.post(auth+"logout").status_code,200)
            self.assertEqual(c.post(auth+"login",json=dict(member,password=uuid4().hex)).status_code,401)
            self.assertEqual(c.post(auth+"login",json=member).status_code,200)
            self.assertEqual(c.post(auth+"logout",headers={"origin":"https://example.org"}).status_code,403)
            self.assertEqual(c.get(path).json()["status"], "booked")
            for bad in [{},{"eta":None},{"destination":" mumbai "},{"status":"fake"}]:
                self.assertEqual(c.patch(path, json=bad).status_code, 422)
            self.assertEqual(c.get(url+"?eta_before=2027-03-01").json(), [])
            self.assertEqual(c.patch(path, json={"status":"in_transit"}).json()["status"], "in_transit")
            self.assertEqual(c.delete(path).status_code, 204)
            self.assertEqual(c.get(path).status_code, 404)
            self.assertEqual(c.get(url).json(), [])
            events = c.get(path+"/history").json()
            self.assertEqual([e["action"] for e in events], ["created","updated","archived"])
            self.assertEqual(events[0]["status"], "booked")
