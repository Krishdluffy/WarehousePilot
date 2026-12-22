from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
import main
from safeguards import Limits, MAX_BODY
from predictions import demand_model


class SafeguardsTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(main, "folder", Path(temp.name)))
        self.c = self.enterContext(TestClient(main.app, base_url="https://testserver"))

    def test_window(self):
        limits = Limits()
        with patch("safeguards.monotonic", return_value=100) as clock:
            for _ in range(8):
                self.assertEqual(limits.check("first", "optimizer"), 0)
            self.assertEqual(limits.check("first", "optimizer"), 60)
            self.assertEqual(limits.check("second", "optimizer"), 0)
            self.assertEqual(limits.check("first", "auth"), 0)
            clock.return_value = 160
            self.assertEqual(limits.check("first", "optimizer"), 0)

    def test_rate_and_headers(self):
        for _ in range(15):
            self.assertEqual(self.c.post("/api/v1/auth/login",json={}).status_code, 422)
        response = self.c.post("/api/v1/auth/register", json={})
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response.headers["retry-after"]), 0)
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertIn("max-age", response.headers["strict-transport-security"])
        self.assertEqual(self.c.get("/health").status_code, 200)

    def test_body_and_origin(self):
        path = "/api/v1/auth/login"
        self.assertEqual(self.c.post(path, content=b"x"*(MAX_BODY+1)).status_code, 413)
        self.assertEqual(self.c.post(path, json={}, headers={"origin":"https://example.org"}).status_code, 403)

    def test_cache(self):
        c = self.c
        c.post("/api/v1/auth/register", json={"email":"cache@example.com",
               "password":"a-test-only-password"}).raise_for_status()
        root = "/api/v1/warehouses"
        site = root + "/" + str(c.post(root+"/generate", json={}).json()["id"])
        demand_model.cache_clear()
        url = site+"/predictions"
        before = c.get(url).json()
        product = c.get(site+"/inventory").json()[0]
        c.post(site+"/inventory/"+str(product["id"])+"/receive", json={"quantity":10}).raise_for_status()
        after = c.get(url).json()
        self.assertEqual(demand_model.cache_info().hits, 1)
        self.assertEqual(sum(i["available"] for i in after["items"]),
                         sum(i["available"] for i in before["items"])+10)
        c.post(site+"/orders",json={"product_id":product["id"],"quantity":1}).raise_for_status()
        c.get(url).raise_for_status()
        self.assertEqual(demand_model.cache_info().misses, 2)
        with patch.dict("safeguards.LIMITS", optimizer=1):
            self.assertEqual(c.post(site+"/twin/optimize", json={}).status_code, 422)
            blocked = c.post(site+"/assistant/ask", json={"question":"Optimize fleet"})
            self.assertEqual(blocked.status_code, 429)
        c.cookies.clear()
        self.assertEqual(c.get(url).status_code, 401)
