"""Question-only planning. All evidence is computed within the authorized site."""
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Callable, Literal, TypedDict

from fastapi import APIRouter, Request, HTTPException
from langgraph.graph import StateGraph, START, END
from pydantic import Field

from auth import throttle
from observability import record_answer
from operations import Site, DB, Schema, inventory, orders, robots
from recovery import Disruption
from predictions import predictions
from twin import Search, capture, search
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
    task: Literal["overview", "inventory", "fleet", "orders", "recovery", "restock", "inspect_robots", "priorities", "optimize", "lean", "help"]
    incident: Literal["robot", "aisle", "stock", "surge", "packing", "charging"] = "robot"


def gemini_plan(question):
    import httpx

    key = api_key()
    if not key:
        raise ValueError("Missing key")
    model = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    instruction = ("Choose optimize for fleet size or allocation optimization, lean to minimize fleet size. "
                   "Classify a warehouse question. Choose recovery for hypothetical "
                   "disruptions and select the incident. Choose fleet for robot battery or status. "
                   "Choose restock for demand, stockouts or replenishment advice, inspect_robots for "
                   "maintenance or inspection priorities, priorities for both or an action plan. "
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
    if re.search("lean fleet|fewest robots|minimum robots|smallest fleet", q):
        return Plan(task="lean")
    if re.search("optimi[sz]|best allocation|fastest shift|how many robots|best fleet", q):
        return Plan(task="optimize")
    stock = re.search(r"restock|reorder|replenish|run out|stockout|shortage|demand|buy|stock up|stock.*inspect", q)
    fleet = re.search(r"inspect|service|maintenance|repair|robot risk", q)
    if (stock and fleet) or re.search("action plan|decision support|what should i (do|prioritize)", q):
        return Plan(task="priorities")
    if stock or fleet:
        return Plan(task="restock" if stock else "inspect_robots")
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
    check_optimizer: Callable[[], int]
    outlook: dict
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


def forecast(state):
    q = state["body"].question.lower()
    match = re.search(r"\b(\d+)[ -]*(days?|weeks?)\b", q)
    days = 14 if re.search("two weeks|fortnight|fourteen days", q) else 7
    if match:
        days = int(match[1]) * (7 if match[2].startswith("week") else 1)
    if not 1 <= days <= 14:
        return dict(outlook={}, trace=["Check horizon"])
    return dict(outlook=predictions(state["site"], state["db"], days),
                trace=["Synthetic forecast"])


def recommend(state):
    report = state["outlook"]
    if not report:
        return dict(lines=["Choose a forecast horizon of 1 to 14 days."])
    task = state["plan"].task
    lines = ["Synthetic scenario only. No changes made."]
    trace = list(state["trace"])
    if task != "inspect_robots":
        trace.append("Rank shortages")
        # The forecast sorts by earliest depletion, then largest shortfall.
        needs = [p for p in report["items"] if p["shortage"]]
        days = report["days"]
        if not report["items"]:
            lines.append("Add products to calculate restocking needs.")
        elif not needs:
            lines.append(f"Available stock covers the next {days} days of forecast demand.")
        else:
            units = sum(p["shortage"] for p in needs)
            lines.append(f"{days}-day plan assuming no deliveries: {units} extra units across "
                         f"{len(needs)} SKUs. First {min(5, len(needs))} by depletion date:")
            for p in needs[:5]:
                when = f"day {p['depletion']}" if p["depletion"] else "now"
                lines.append(f"{p['sku']} ({p['name']}): add {p['shortage']} units. "
                             f"Stock runs out {when}. Available {p['available']}, forecast about {p['demand']}.")
            if len(needs) > 5:
                lines.append("See Predictive analytics for the full list at the same horizon.")
    if task != "restock":
        trace.append("Rank inspections")
        candidates = [r for r in report["robots"] if r["risk"] is not None]
        if not candidates:
            lines.append("No robots eligible for inspection. Robots in maintenance are excluded.")
        else:
            lines.append("Next-shift inspection order by simulated risk, excluding robots in maintenance:")
            for r in candidates[:3]:
                lines.append(f"{r['code']}: {r['risk']}% risk. Battery {r['battery']}%, "
                             f"simulated service age {r['hours']} hours, vibration {r['vibration']}/10.")
    return dict(lines=lines, trace=trace)


def optimize_shift(state):
    wait = state["check_optimizer"]()
    if wait:
        raise HTTPException(429, f"Retry in {wait}s.", headers={"Retry-After":str(wait)})
    source, digest = capture(state["site"], state["db"])
    goal = "lean" if state["plan"].task == "lean" else "fastest"
    report = search(source, Search(snapshot=digest, goal=goal))
    rows = report["rows"]
    lines = [f"Saved queue: {rows[0]['total']} orders. Tested {len(rows)} configurations. No changes made.",
             report["reason"]]
    for r in rows[:3]:
        lines.append(f"{r['change']} / {r['robots']} robots / {r['allocation']}: "
                     f"{r['packed']}/{r['total']} packed in {r['seconds']}s, {r['waits']} waits.")
    return dict(lines=lines, trace=["Digital twin", "Fleet and allocation search", goal])


def route(state):
    task = state["plan"].task
    if task in ("optimize", "lean"):
        return "optimize_shift"
    if task in ("restock", "inspect_robots", "priorities"):
        return "forecast"
    return "experiment" if task == "recovery" else "inspect"


def build_graph():
    graph = StateGraph(State)
    graph.add_node("classify", plan)
    graph.add_node("inspect", inspect_site)
    graph.add_node("experiment", experiment)
    graph.add_edge(START, "classify")
    graph.add_node("forecast", forecast)
    graph.add_node("recommend", recommend)
    graph.add_conditional_edges("classify", route)
    graph.add_edge("forecast", "recommend")
    graph.add_edge("recommend", END)
    graph.add_node("optimize_shift", optimize_shift)
    for node in ("experiment", "inspect", "optimize_shift"):
        graph.add_edge(node, END)
    return graph.compile()


workflow = build_graph()


@router.post("/ask")
def ask(site: Site, body: Question, db: DB, request: Request):
    if body.gemini:
        throttle(request)
    host = request.client.host if request.client else "local"
    result = workflow.invoke(dict(site=site, body=body, db=db,
                                  check_optimizer=lambda: request.app.state.limits.check(host, "optimizer")))
    record_answer(body.gemini, result["mode"])
    return {key: result[key] for key in ("mode", "lines", "trace")}
