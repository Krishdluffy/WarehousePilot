from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
import main


class TwinTest(TestCase):
    def test_compare(self):
        with TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), \
                patch("auth.attempts", deque()), TestClient(main.app) as c:
            def register(name):
                c.post("/api/v1/auth/register", json=dict(
                    email=name+"@example.com", password="testing-password")).raise_for_status()

            register("planner")
            root = "/api/v1/warehouses"
            site = root + "/" + str(c.post(root+"/generate", json={}).json()["id"])
            url = site + "/twin"
            initial = c.get(url).raise_for_status().json()
            body = dict(snapshot=initial["snapshot"])
            control = c.post(url, json=body).raise_for_status().json()
            self.assertEqual(control["baseline"], control["trial"])
            self.assertEqual(control["baseline"]["total"], 30)

            changes = [dict(kind="Robot", x=0, y=1), dict(kind="Packing", x=0, y=2)]
            params = dict(**body, demand=150, allocation="hungarian", edits=changes)
            result = c.post(url, json=params).raise_for_status().json()
            self.assertEqual(result["baseline"], control["baseline"])
            trial = result["trial"]
            self.assertEqual((trial["total"], len(trial["codes"])), (45, 6))
            for _, positions in trial["frames"]:
                self.assertEqual(len(set(map(tuple, positions))), 6)
            self.assertEqual(initial, c.get(url).json())
            robot = dict(kind="Remove", x=2, y=6)
            fewer = c.post(url, json=dict(**body, demand=50, edits=[robot])).json()["trial"]
            self.assertEqual((fewer["total"], len(fewer["codes"])), (15, 4))
            for edits in [[robot, robot], [dict(kind="Remove", x=2, y=2)],
                          [dict(kind="Robot", x=16, y=0)], [dict(kind="Obstacle", x=2, y=2)]]:
                self.assertEqual(c.post(url, json=dict(**body, edits=edits)).status_code, 422)
            order = c.get(site+"/orders").json()[0]
            c.post(site+"/orders/"+str(order["id"])+"/cancel").raise_for_status()
            self.assertEqual(c.post(url, json=body).status_code, 409)
            c.cookies.clear()
            self.assertEqual(c.get(url).status_code, 401)
            register("outsider")
            for response in [c.get(url), c.post(url, json=body)]:
                self.assertIn(response.status_code, (403, 404))
