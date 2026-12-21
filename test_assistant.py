from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
import main
from assistant import Plan


class AssistantTest(TestCase):
    def test_scoped_tools(self):
        with TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), \
                patch("auth.attempts", deque()), TestClient(main.app) as c, \
                patch("assistant.gemini_plan") as planner:
            def register(name):
                c.post("/api/v1/auth/register", json=dict(
                    email=name+"@example.com", password="testing-password")).raise_for_status()

            register("operator1")
            root = "/api/v1/warehouses"
            site = root + "/" + str(c.post(root+"/generate", json={}).json()["id"])
            url = site + "/assistant/ask"
            self.assertEqual(c.post(url, json={"question": "overview"}).json()["trace"],
                             ["Stock check", "Fleet check", "Order check"])
            result = c.post(url, json={"question": "What if an aisle is blocked?"})
            self.assertEqual(len(result.raise_for_status().json()["lines"]), 5)
            planner.assert_not_called()
            planner.return_value = Plan(task="fleet")
            body = dict(question="Which batteries are low?", gemini=True)
            self.assertEqual(c.post(url, json=body).json()["trace"], ["Fleet check"])
            planner.assert_called_once_with(body["question"])
            planner.side_effect = RuntimeError("secret")
            fallback = c.post(url, json=body)
            self.assertIn("local rules", fallback.json()["mode"])
            self.assertNotIn("secret", fallback.text)
            c.cookies.clear()
            self.assertEqual(c.post(url, json=body).status_code, 401)
            register("operator2")
            self.assertIn(c.post(url, json=body).status_code, (403, 404))
            self.assertEqual(planner.call_count, 2)

    def test_cloud_key_needs_no_local_path(self):
        from assistant import api_key
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-only"}), patch("assistant.Path", side_effect=AssertionError):
            self.assertEqual(api_key.__wrapped__(), "test-only")

    def test_provider_payload(self):
        from assistant import gemini_plan
        with patch("assistant.api_key", return_value="test-only"), patch("httpx.post") as post:
            post.return_value.json.return_value = {"candidates": [{"content": {"parts": [
                {"text": '{"task":"inventory"}'}]}}]}
            self.assertEqual(gemini_plan("Lowest stock").task, "inventory")
            payload = post.call_args.kwargs["json"]
            self.assertEqual(set(payload), {"systemInstruction", "contents", "generationConfig"})
            self.assertEqual(payload["contents"], [{"role": "user", "parts": [{"text": "Lowest stock"}]}])

    def test_decision_support(self):
        with TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), \
                patch("auth.attempts", deque()), TestClient(main.app) as c:
            c.post("/api/v1/auth/register", json=dict(
                email="advisor@example.com", password="testing-password")).raise_for_status()
            root = "/api/v1/warehouses"
            site = root + "/" + str(c.post(root+"/generate", json={"scenario":"Surge"}).json()["id"])

            def ask(question, gemini=False):
                return c.post(site+"/assistant/ask", json=dict(
                    question=question, gemini=gemini)).raise_for_status().json()

            before = c.get(site+"/predictions?days=14").json()
            result = ask("What should I restock in two weeks and which robots should I inspect?")
            self.assertEqual(result["trace"], ["Synthetic forecast", "Rank shortages", "Rank inspections"])
            self.assertIn("14-day", result["lines"][1])
            self.assertIn(before["items"][0]["sku"], result["lines"][2])
            self.assertIn(before["robots"][0]["code"], result["lines"][-3])
            self.assertEqual(before, c.get(site+"/predictions?days=14").json())
            self.assertEqual(ask("Restock in 30 days")["trace"], ["Check horizon"])
            with patch("assistant.gemini_plan", return_value=Plan(task="restock")):
                self.assertEqual(ask("What should I buy?", True)["trace"][-1], "Rank shortages")
            with patch("assistant.gemini_plan", side_effect=RuntimeError):
                self.assertEqual(ask("Which robots need inspection?", True)["trace"][-1], "Rank inspections")
