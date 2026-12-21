"""Question-only planning. All evidence is computed within the authorized site."""
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, TypedDict

from fastapi import APIRouter, Request
from langgraph.graph import StateGraph, START, END
from pydantic import Field

from auth import throttle
from operations import Site, DB, Schema, inventory, orders, robots
from recovery import Disruption
from simulation import simulate, Run
from storage import decrypt

router = APIRouter(prefix="/api/v1/warehouses/{warehouse_id}/assistant", tags=["Assistant"])


@lru_cache
def api_key():
    if os.getenv("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    if os.name == "nt":
        path = Path(__file__).resolve().parent.parent.parent / "work" / "gemini.dpapi"
        if path.is_file():
            return decrypt(path).strip()


class Question(Schema):
    question: str = Field(min_length=2, max_length=500)
    gemini: bool = Field(default=False, strict=True)


class Plan(Schema):
    task: Literal["overview", "inventory", "fleet", "orders", "recovery", "help"]
    incident: Literal["robot", "aisle", "stock", "surge", "packing", "charging"] = "robot"


def gemini_plan(question):
    import httpx

    key = api_key()
    if not key:
        raise ValueError("Missing key")
    model = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    instruction = ("Classify a warehouse question. Choose recovery for hypothetical "
                   "disruptions and select the incident. Choose fleet for robot battery or status. "
                   "Use overview for general health, help for unrelated requests or changes.")
    response = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": key.strip()}, timeout=25,
        json={"systemInstruction": {"parts": [{"text": instruction}]},
              "contents": [{"role": "user", "parts": [{"text": question}]}],
              "generationConfig": {"responseMimeType": "application/json",
                                   "responseJsonSchema": Plan.model_json_schema()}})
    response.raise_for_status()
    parts = response.json()["candidates"][0]["content"]["parts"]
    return Plan.model_validate_json(parts[-1]["text"])


def local_plan(question):
    q = question.lower()
    if re.search("what if|recover|disrupt|fail|block|outage|surge|break down", q):
        for kind in ("charging", "packing", "aisle", "surge", "stock", "robot"):
            if kind in q:
                return Plan(task="recovery", incident=kind)
        return Plan(task="help")
    for task, pattern in [("fleet", "robot|fleet|batter|charg"), ("inventory", "stock|sku|inventor"),
                          ("orders", "order|backlog"), ("overview", "health|overview|summary|warehouse")]:
        if re.search(pattern, q):
            return Plan(task=task)
    return Plan(task="help")


class State(TypedDict, total=False):
    body: Question
    site: int
    db: object
    plan: Plan
    mode: str
    lines: list[str]
    trace: list[str]


def plan(state):
    body = state["body"]
    if body.gemini:
        try:
            return dict(plan=gemini_plan(body.question), mode="Gemini")
        except Exception as exc:
            # Only report fixed categories, never credentials or raw provider errors.
            code = getattr(getattr(exc, "response", None), "status_code", None)
            category = {"ReadTimeout": "timed out", "ConnectTimeout": "connection timeout",
                        "ConnectError": "connection error", "ValidationError": "invalid plan",
                        "ValueError": "not configured", "KeyError": "no result"}.get(type(exc).__name__, "unavailable")
            reason = {429: "quota or rate limit", 403: "access denied", 400: "request rejected",
                      503: "service busy", 404: "model unavailable"}.get(code, category)
            return dict(plan=local_plan(body.question), mode=f"Gemini {reason}, local rules used")
    return dict(plan=local_plan(body.question),
                mode="Local rules")


def inspect_site(state):
    site, db = state["site"], state["db"]
    task = state["plan"].task
    lines, trace = [], []
    if task in ("overview", "inventory"):
        trace.append("Stock check")
        items = sorted(inventory(site, db), key=lambda p: p.available)
        lines.append(f"{len(items)} SKUs, {sum(p.available for p in items)} available units, "
                     f"{sum(p.reserved for p in items)} reserved.")
        if items:
            lines.append("Lowest availability: " + ", ".join(
                f"{p.sku} ({p.available} at {p.shelf})" for p in items[:3]))
    if task in ("overview", "fleet"):
        trace.append("Fleet check")
        fleet = sorted(robots(site, db), key=lambda r: r.battery)
        lines.append(f"{sum(r.status == 'idle' for r in fleet)} of {len(fleet)} robots idle.")
        if fleet:
            lines.append("Lowest batteries: " + ", ".join(
                f"{r.code} ({r.battery}%, {r.status})" for r in fleet[:3]))
    if task in ("overview", "orders"):
        trace.append("Order check")
        rows = orders(site, db)
        pending = [o for o in rows if o["status"] == "reserved"]
        lines.append(f"{len(pending)} of {len(rows)} orders reserved, "
                     f"{sum(o['quantity'] for o in pending)} units awaiting fulfillment.")
    if not lines:
        lines.append("Ask for a warehouse overview, lowest stock, robot batteries, reserved orders "
                     "or a disruption simulation. I cannot change saved records.")
    return dict(lines=lines, trace=trace)


def experiment(state):
    kind = state["plan"].incident
    event = Disruption(kind=kind, tick=0, duration=60)
    report = simulate(state["site"], Run(disruption=event), state["db"])["recovery"]
    lines = [f"Simulated {kind} disruption at shift start. Recommended policy: {report['winner']}."]
    for policy, score in report["scores"].items():
        lines.append(f"{policy}: {score['packed']}/{score['total']} packed in "
                     f"{score['seconds']}s, {score['waits']} waits.")
    return dict(lines=lines, trace=["Shift snapshot", "Simulate disruption", "Rank policies"])


def build_graph():
    graph = StateGraph(State)
    graph.add_node("classify", plan)
    graph.add_node("inspect", inspect_site)
    graph.add_node("experiment", experiment)
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", lambda s: "experiment" if s["plan"].task == "recovery" else "inspect")
    for node in ("experiment", "inspect"):
        graph.add_edge(node, END)
    return graph.compile()


workflow = build_graph()


@router.post("/ask")
def ask(site: Site, body: Question, db: DB, request: Request):
    if body.gemini:
        throttle(request)
    result = workflow.invoke(dict(site=site, body=body, db=db))
    return {key: result[key] for key in ("mode", "lines", "trace")}
