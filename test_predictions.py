from pathlib import Path
from collections import deque
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
import main


class PredictionsTest(TestCase):
    def test_scenarios(self):
        with TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), \
                patch("auth.attempts", deque()), TestClient(main.app) as c:
            def register(name):
                c.post("/api/v1/auth/register", json=dict(
                    email=name+"@example.com", password="testing-password")).raise_for_status()

            register("planner")
            root = "/api/v1/warehouses"
            empty = root + "/" + str(c.post(root, json=dict(name="West")).json()["id"])
            self.assertEqual(c.get(empty+"/predictions").json()["items"], [])
            site = root + "/" + str(c.post(root+"/generate", json={"scenario":"Breakdown"}).json()["id"])
            url = site + "/predictions"
            before = c.get(site+"/inventory").json()
            report = c.get(url).raise_for_status().json()
            self.assertEqual(report, c.get(url).json())
            self.assertEqual(before, c.get(site+"/inventory").json())
            self.assertEqual(len(report["items"]), 30)
            self.assertEqual(len(report["robots"]), 5)
            self.assertEqual(sum(r["risk"] is None for r in report["robots"]), 1)
            self.assertTrue(all(0 <= r["risk"] <= 100 for r in report["robots"] if r["risk"] is not None))
            self.assertTrue(report["synthetic"])
            long = c.get(url+"?days=14").json()
            self.assertEqual(report["daily"], long["daily"][:7])
            self.assertEqual(len(long["daily"]), 14)
            for item in long["items"]:
                if item["shortage"]:
                    self.assertLessEqual(item["depletion"], 14)
            self.assertEqual(c.get(url+"?days=15").status_code, 422)
            c.cookies.clear()
            self.assertEqual(c.get(url).status_code, 401)
            register("other")
            self.assertIn(c.get(url).status_code, [403,404])
