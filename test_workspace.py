import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import main


class WorkspaceTest(TestCase):
    def test_workspace(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), TestClient(main.app) as c:
            floor = "/api/v1/warehouses/preview"
            auth = "/api/v1/auth/"
            self.assertEqual(c.get(floor).status_code, 401)
            self.assertEqual(c.get("/api/v1/shipments").status_code, 404)
            data = dict(email="preview@example.com", password="preview-password")
            self.assertEqual(c.post(auth+"register", json=data).status_code, 201)
            cells = c.get(floor).json()["cells"]
            self.assertEqual(len(cells), 23)
            self.assertEqual(len({(cell["x"],cell["y"]) for cell in cells}), len(cells))
            self.assertEqual(c.post(auth+"logout").status_code, 200)
            self.assertEqual(c.get(floor).status_code, 401)
            self.assertEqual(c.post(auth+"login", json=data).status_code, 200)
            self.assertEqual(c.get(floor).status_code, 200)
