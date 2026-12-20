import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import main


class OperationsTest(TestCase):
    def test_operations(self):
        root = "/api/v1/warehouses"
        with tempfile.TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), TestClient(main.app) as c:
            self.assertEqual(c.get(root).status_code, 401)

            def register(name):
                c.cookies.clear()
                r = c.post("/api/v1/auth/register", json={"email":name+"@example.com","password":"test-password"})
                self.assertEqual(r.status_code, 201)

            register("one")
            site = root + "/" + str(c.post(root, json={"name":"West"}).json()["id"])
            product = dict(sku="usb", name="Cable", shelf="A1")
            pid = c.post(site+"/products", json=product).json()["id"]
            self.assertEqual(c.post(site+"/products", json=product).status_code, 409)
            receive = site+f"/inventory/{pid}/receive"
            self.assertEqual(c.post(receive, json={"quantity":0}).status_code, 422)
            self.assertEqual(c.post(receive, json={"quantity":1}).json()["available"], 1)

            def reserve(_):
                return c.post(site+"/orders", json={"product_id":pid,"quantity":1})

            with ThreadPoolExecutor(2) as pool:
                results = list(pool.map(reserve, range(2)))
            self.assertEqual(sorted(r.status_code for r in results), [201, 409])
            oid = c.get(site+"/orders").json()[0]["id"]
            cancel = site+f"/orders/{oid}/cancel"
            self.assertEqual(c.post(cancel).json()["status"], "cancelled")
            self.assertEqual(c.post(cancel).status_code, 409)
            order = reserve(0).json()
            self.assertEqual(c.post(site+f"/orders/{order['id']}/fulfill").json()["status"], "fulfilled")
            stock = c.get(site+"/inventory").json()[0]
            self.assertEqual((stock["available"], stock["reserved"]), (0, 0))
            self.assertEqual(c.post(site+"/robots", json=dict(code="R1",battery=110)).status_code, 422)
            rid = c.post(site+"/robots", json=dict(code="R1")).json()["id"]
            robot = site+f"/robots/{rid}"
            self.assertEqual(c.patch(robot,json=dict(status="maintenance")).json()["status"], "maintenance")
            register("two")
            self.assertEqual(c.get(root).json(), [])
            for endpoint in ("robots","inventory","products","orders"):
                self.assertEqual(c.get(site+"/"+endpoint).status_code, 404)
            self.assertEqual(c.post(receive,json=dict(quantity=2)).status_code, 404)
            self.assertEqual(c.patch(robot,json=dict(status="idle")).status_code, 404)
            self.assertEqual(reserve(0).status_code, 404)
            self.assertEqual(c.post(cancel).status_code, 404)
