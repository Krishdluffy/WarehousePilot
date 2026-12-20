from datetime import date,timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from main import app
from routing import EDGES


class AssistantTest(unittest.TestCase):
    def test_workflow(self):
        db=create_engine("sqlite://",poolclass=StaticPool,connect_args={"check_same_thread":False})
        with patch("main.start"),patch("main.create_engine",return_value=db),patch("assistant_api.network",return_value=(EDGES,"sample")),TestClient(app) as client:
            url="/api/v1/assistant/ask"
            def ask(text,gemini=False):
                return client.post(url,json={"question":text,"gemini":gemini})
            self.assertEqual(ask("Show my shipments").status_code,401)
            for name in ("private","other"):
                self.assertEqual(client.post("/api/v1/auth/register",json={"email":name+"@example.com","password":uuid4().hex}).status_code,201)
                r=client.post("/api/v1/shipments",json={"origin":"Mumbai" if name=="other" else "SecretPort",
                    "destination":"Rotterdam","eta":(date.today()-timedelta(days=2)).isoformat()})
                self.assertEqual(r.status_code,201)
            self.assertNotIn("SecretPort",ask("SHP-0001").text)
            result=ask("Find cheaper routes for delayed shipments").json()
            self.assertEqual(result["task"],"recovery")
            self.assertIn("$2,100",str(result))
            self.assertNotIn("SecretPort",str(result))
            self.assertEqual(ask("delete shipment 2").json()["task"],"help")
            self.assertIn("$2,540",ask("Cheapest route Mumbai to Rotterdam avoiding Suez").text)
            with patch("assistant_api.api_key",return_value=None):
                self.assertEqual(ask("my shipments",True).status_code,503)
            with patch("assistant_api.api_key",return_value="test"),patch("google.genai.Client") as client_class:
                generate=client_class.return_value.__enter__.return_value.models.generate_content
                generate.return_value=SimpleNamespace(text='{"task":"recovery","shipment":null,"origin":"","destination":"","avoid":["Suez"],"priority":"cost"}')
                response=ask("reroute late freight",True)
                self.assertIn("$2,540",response.text)
                self.assertEqual(generate.call_args.kwargs["contents"],"reroute late freight")
                generate.return_value=SimpleNamespace(text='{"task":"delete"}')
                self.assertEqual(ask("invalid plan",True).status_code,502)
            self.assertEqual(len(client.get("/api/v1/shipments").json()),1)
