"""Read-only logistics workflow. Gemini plans; server-side tools own the data."""
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import os
import re
from typing import Literal, TypedDict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, or_
from auth import Store, current, throttle
from models import Shipment
from routing import PORTS, Plan, network, solve

router = APIRouter(prefix="/api/v1/assistant", tags=["Operations assistant"])
keyfile = Path(__file__).resolve().parent.parent.parent / "work" / "gemini.dpapi"
model = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")


def api_key():
    if os.getenv("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    if os.name == "nt" and not os.getenv("DATABASE_URL") and keyfile.is_file():
        from cloud import crypt
        return crypt(keyfile.read_bytes(), "Unprotect").decode()
    return None


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=500)
    gemini: bool = False


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: Literal["list","risk","route","recovery","help"]
    shipment: int | None = Field(ge=1, le=2147483647)
    origin: str
    destination: str
    avoid: list[str]
    priority: Literal["cost","time"]


def gemini_plan(question, key):
    from google import genai
    from google.genai import types
    instruction = """Select a read-only freight tool. Never invent ports or shipment IDs.
    list for status or list, risk for past ETA or delayed, route for explicit endpoints or
    routing a specific shipment, recovery for rerouting at-risk shipments, help for writes,
    unrelated requests or unsupported constraints. Use null shipment unless explicitly given.
    Use empty strings for unspecified endpoints and [] for no exclusions. Default to cost.
    Preserve all requested exclusions, even unknown ports. Known ports: """ + ", ".join(PORTS)
    with genai.Client(api_key=key, vertexai=False,
                      http_options=types.HttpOptions(timeout=18000,
                          retry_options=types.HttpRetryOptions(attempts=1))) as client:
        result = client.models.generate_content(model=model, contents=question,
            config=types.GenerateContentConfig(system_instruction=instruction,
                response_mime_type="application/json", response_json_schema=Intent.model_json_schema()))
        return Intent.model_validate_json(result.text)


def local_plan(q):
    text = q.lower()
    match = re.search(r"(?:shp[- ]?|shipment #?)(\d{1,9})\b",text)
    names = {p.lower():p for p in PORTS}
    def named(part):
        return [names[x] for x in re.findall(r"\b(?:"+"|".join(names)+r")\b",part)]
    parts = re.split(r"\b(?:avoid(?:ing)?|excluding|without)\b",text,maxsplit=1)
    endpoints = named(parts[0])
    avoid = named(parts[1]) if len(parts)>1 else []
    risk = bool(re.search(r"delay|risk|overdue|past eta",text))
    route = bool(re.search(r"route|routing|cheap|fast|recover|cost",text))
    task = "help"
    if route:
        task = "recovery" if risk else "route"
    elif risk:
        task = "risk"
    elif match or "shipment" in text:
        task = "list"
    if re.search(r"delete|archive|update|cancel|change|email",text) or len(parts)>1 and not avoid:
        task = "help"
    return Intent(task=task, shipment=int(match[1]) if match and int(match[1]) else None,
                  origin=endpoints[0] if endpoints else "",destination=endpoints[1] if len(endpoints)>1 else "",
                  avoid=avoid,priority="time" if re.search(r"fast|quick|shortest time",text) else "cost")


class State(TypedDict,total=False):
    question: Question
    intent: Intent
    rows: list
    steps: list
    answers: list
    extra: bool
    source: str
    db: object
    uid: int
    today: object


def supervise(s):
    q=s["question"]
    if q.gemini:
        key=api_key()
        if not key:
            raise HTTPException(503,"Gemini is not configured. Use local mode.")
        try:
            plan=gemini_plan(q.question,key)
        except Exception:
            raise HTTPException(502,"Gemini could not plan this request. Check the key or use local mode.") from None
    else:
        plan=local_plan(q.question)
    return {"intent":plan,"steps":["Gemini planner" if q.gemini else "Local rules"]}


def lookup(s):
    p=s["intent"]
    query=select(Shipment).where(Shipment.owner_id==s["uid"], Shipment.archived.is_(False))
    if p.shipment:
        query=query.where(Shipment.id==p.shipment)
    if p.task in ("risk","recovery"):
        query=query.where(Shipment.status!="delivered",
            or_(Shipment.eta<s["today"], Shipment.status=="delayed"))
    rows=s["db"].scalars(query.order_by(Shipment.eta,Shipment.id).limit(11)).all()
    return {"rows":rows[:10],"extra":len(rows)>10,"steps":s["steps"]+["Shipment lookup"]}


def assess(s):
    lines=[]
    for r in s["rows"]:
        days=(s["today"]-r.eta).days
        warning=f" · {days} days past ETA" if days>0 and r.status!="delivered" else ""
        lines.append(f"SHP-{r.id:04d} · {r.origin} → {r.destination} · {r.status.replace('_',' ')} · ETA {r.eta}{warning}")
    if not lines:
        lines=["No matching at-risk shipments." if s["intent"].task in ("risk","recovery") else "No matching shipments."]
    return {"answers":lines,"steps":s["steps"]+["Status and ETA check"]}


def routes(s):
    p=s["intent"]
    pairs=[(r.origin,r.destination) for r in s["rows"]] if s.get("rows") else [(p.origin,p.destination)]
    edges,source=network()
    names={name.casefold():name for name in PORTS}
    lines=list(s.get("answers",[]))
    for origin,destination in dict.fromkeys(pairs):
        try:
            plan=Plan(origin=names[origin.strip().casefold()],destination=names[destination.strip().casefold()],
                      priority=p.priority,avoid=[names[n.strip().casefold()] for n in p.avoid])
            options=solve(plan,edges)
        except (KeyError,HTTPException,ValueError):
            lines.append(f"Check the ports for {origin or '?'} → {destination or '?'}. Use two distinct supported ports and exclude only intermediate ports.")
            continue
        lines.append(f"{origin} → {destination} · "+("Lowest cost" if p.priority=="cost" else "Fastest")+
                     (" · Excluding "+", ".join(plan.avoid) if plan.avoid else ""))
        if not options:
            lines.append("No route remains under these closures.")
        for label,r in zip(["Best","Alternative"],options):
            lines.append(f"{label} · {' → '.join(r['stops'])} · ${r['usd']:,} · {r['days']} days")
    return {"source":source,"answers":lines,"steps":s["steps"]+["Dijkstra route comparison"]}


def finish(s):
    lines=list(s.get("answers",[]))
    if not lines:
        lines=["Ask about shipment status, overdue shipments or routes between supported ports. I cannot change records."]
    if s.get("extra"):
        lines.append("Showing 10 matches with the earliest ETAs.")
    if s.get("source"):
        lines.append("Sample prices per container and transit times. No bookings were changed.")
    return {"answers":lines}


@lru_cache
def workflow():
    from langgraph.graph import StateGraph, START, END
    g=StateGraph(State)
    for fn in (supervise,lookup,assess,routes,finish):
        g.add_node(fn.__name__,fn)
    g.add_edge(START,"supervise")
    def choose(s):
        p=s["intent"]
        if p.task=="help":return "finish"
        return "routes" if p.task=="route" and not p.shipment else "lookup"
    g.add_conditional_edges("supervise",choose,["finish","routes","lookup"])
    g.add_edge("lookup","assess")
    g.add_conditional_edges("assess",lambda s:"routes" if s["rows"] and s["intent"].task in ("route","recovery") else "finish",["routes","finish"])
    g.add_edge("routes","finish")
    g.add_edge("finish",END)
    return g.compile()


@router.get("/status")
def status(user=Depends(current)):
    return {"gemini":bool(api_key()),"model":model}


@router.post("/ask")
def ask(q:Question,request:Request,db:Store,user=Depends(current)):
    if q.gemini:
        throttle(request)
    uid=user.id
    db.rollback()
    out=workflow().invoke({"question":q,"uid":uid,"db":db,"today":datetime.now(timezone.utc).date()})
    return {"answer":out["answers"],"steps":out["steps"],"source":out.get("source"),"task":out["intent"].task}
