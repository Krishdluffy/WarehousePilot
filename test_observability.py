from collections import deque
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
import main
import observability as obs


class MonitoringTest(TestCase):
    def test_monitoring(self):
        token = "test-only-" * 5
        headers = {"Authorization": "Bearer " + token}
        with TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), \
                patch("auth.attempts", deque()), patch.dict(os.environ, WP_METRICS_TOKEN=""), \
                TestClient(main.app) as c:
            self.assertEqual(c.get("/metrics").status_code, 404)
            os.environ["WP_METRICS_TOKEN"] = token
            self.assertEqual(c.get("/metrics").status_code, 401)
            self.assertEqual(c.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code, 401)
            with self.assertLogs(obs.logger, level="INFO") as logs:
                c.get("/untrusted-identifier?secret=abcXYZ", headers=headers)
                c.post("/api/v1/auth/register", json=dict(
                    email="watcher@example.com", password="testing-password")).raise_for_status()
                root = "/api/v1/warehouses"
                site = root + "/" + str(c.post(root+"/generate", json={}).json()["id"])
                response = c.post(site+"/simulate", json={}).raise_for_status()
                with patch("assistant.gemini_plan", side_effect=ValueError("private-error")):
                    c.post(site+"/assistant/ask", json=dict(
                        question="fleet private-question", gemini=True)).raise_for_status()
            events = [json.loads(record.getMessage()) for record in logs.records]
            related = [e for e in events if e["request_id"] == response.headers["x-request-id"]]
            self.assertEqual([e["event"] for e in related], ["simulation.finished", "http.completed"])
            self.assertEqual(related[1]["route"], root+"/{warehouse_id}/simulate")
            scrape = c.get("/metrics", headers=headers).raise_for_status()
            self.assertIn("text/plain", scrape.headers["content-type"])
            for name in ["wp_http_duration_seconds_bucket", "wp_http_requests_total",
                         'wp_simulations_total{outcome="complete"}', 'wp_assistant_requests_total{mode="fallback"}',
                         "wp_simulation_duration_seconds_count", "wp_websockets_active", "wp_http_inflight 0.0"]:
                self.assertIn(name, scrape.text)
            for value in [token, "private-question", "abcXYZ", "untrusted-identifier",
                          "watcher@example.com", "testing-password", "private-error", site+"/simulate"]:
                self.assertNotIn(value, scrape.text + str(events))
