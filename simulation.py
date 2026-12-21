"""Deterministic, read-only simulations of saved warehouse backlogs."""
from typing import Literal
from recovery import Disruption, apply, evaluate
from allocation import Allocator
from observability import observe_simulation
from cooperative import Planner
from navigation import network, neighbors, shortest
from hashlib import sha256
import json

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import select

from operations import DB, Site, Schema, FloorPlan, Robot, Order, Product, SampleOrder

router = APIRouter(prefix="/api/v1/warehouses", tags=["Simulation"])
LIMIT = 1500


class Incident(Schema):
    tick: int = Field(strict=True, ge=0, lt=LIMIT)
    robot: str = Field(max_length=32)
    failed: bool


class Run(Schema):
    disruption: Disruption | None = None
    allocation: Literal["priority","hungarian","ortools"] = "priority"
    algorithm: Literal["astar", "dijkstra", "cooperative"] = "cooperative"
    compare: bool = False
    incidents: list[Incident] = Field(default_factory=list, max_length=20)
    snapshot: str | None = Field(default=None, max_length=64)


def snapshot(site, db):
    plan = db.get(FloorPlan, site)
    if not plan:
        raise HTTPException(422, "Save a floor or generate a sample warehouse first.")
    cells = plan.layout["cells"]
    shelves = {c["label"].upper(): [c["x"], c["y"]] for c in cells if c["kind"] == "Shelf"}
    starts = {c["label"].upper(): [c["x"], c["y"]] for c in cells if c["kind"] == "Robot"}
    fleet = db.scalars(select(Robot).where(Robot.warehouse_id == site).order_by(Robot.code).limit(17)).all()
    if not 1 <= len(fleet) <= 16 or any(r.code not in starts for r in fleet):
        raise HTTPException(422, "Register 1–16 robots and place each matching robot code on the floor.")
    if not all(any(c["kind"] == kind for c in cells) for kind in ("Charging", "Packing")):
        raise HTTPException(422, "Place at least one charging station and one packing station.")
    robots = [dict(code=r.code, pos=starts[r.code], battery=r.battery,
                   state=r.status, job=None) for r in fleet]
    rows = db.execute(select(Order, Product, SampleOrder).join(Product, Order.product_id == Product.id)
                      .outerjoin(SampleOrder, Order.id == SampleOrder.order_id)
                      .where(Order.warehouse_id == site, Product.warehouse_id == site,
                             Order.status == "reserved").order_by(Order.id).limit(151)).all()
    if not 1 <= len(rows) <= 150:
        raise HTTPException(422, "Use a warehouse with 1–150 reserved orders.")
    jobs = []
    for order, product, info in rows:
        if product.shelf not in shelves:
            raise HTTPException(422, f"Place shelf {product.shelf} on the saved floor.")
        jobs.append(dict(id=order.id, shelf=product.shelf, target=shelves[product.shelf],
                         quantity=order.quantity, priority=info.priority if info else "Normal"))
    jobs.sort(key=lambda j: ["High","Normal","Low"].index(j["priority"]))
    return dict(layout=plan.layout, robots=robots, jobs=jobs)


@observe_simulation
def run(source, incidents, algorithm="astar", compare=False, allocation="priority", disruption=None, policy=None, graph_cache=None):
    layout, jobs = source["layout"], source["jobs"]
    robots = [dict(r, pos=tuple(r["pos"])) for r in source["robots"]]
    cells = layout["cells"]
    def points(kind):
        return {(c["x"], c["y"]) for c in cells if c["kind"] == kind}
    walls = points("Shelf") | points("Obstacle") | points("Dispatch")
    docks, packing = points("Charging"), points("Packing")
    free = {(x,y) for x in range(layout["width"]) for y in range(layout["height"])} - walls
    # A scenario search shares one validated graph across identical walkable grids.
    if graph_cache is None:
        edges, graph_source = network(free)
    else:
        key = frozenset(free)
        if key not in graph_cache:
            graph_cache[key] = network(free)
        edges, graph_source = graph_cache[key]
    planner = Planner(edges) if algorithm == "cooperative" else None
    visits = {algorithm: 0}
    if compare:
        visits = {"astar": 0, "dijkstra": 0}
    searches = moves = waits = 0

    def route(start, goals, occupied):
        nonlocal searches, moves, waits
        searches += 1
        selected = []
        for method in visits:
            path, expanded = shortest(edges, start, goals, occupied, method)
            visits[method] += expanded
            if method == algorithm:
                selected = path
        if not selected:
            waits += 1
            return None
        moves += 1
        return selected[1]

    targets = [set(neighbors(j["target"])) & free for j in jobs]
    if not all(targets):
        raise HTTPException(422, "A shelf has no accessible picking cell.")
    if any(e.robot not in {r["code"] for r in robots} for e in incidents):
        raise HTTPException(422, "Unknown robot.")
    allocator = Allocator(edges, targets, packing, docks, jobs, allocation) if allocation!="priority" else None
    extra = disruption["extra"] if disruption else 0
    pending = list(range(len(jobs)-extra))
    held = []
    base_edges, base_targets = edges, targets
    base_docks, base_packing = docks, packing
    outage = False
    frames, events = [], []
    completed = units = stalled = 0
    repeats = {}
    end = "Time limit reached"
    for tick in range(LIMIT+1):
        if disruption and tick in (disruption["tick"],disruption["until"]):
            active = tick == disruption["tick"]
            outage = active and disruption["until"] is not None
            apply(disruption,active,robots,pending,jobs,held,events,tick)
            pos,kind = disruption["position"],disruption["kind"]
            edges,targets = base_edges,base_targets
            docks,packing = base_docks,base_packing
            if active and kind=="aisle":
                edges = {p:[n for n in ns if n!=pos] for p,ns in base_edges.items() if p!=pos}
                targets = [goals-{pos} for goals in base_targets]
            if active and kind=="charging":
                docks = base_docks-{pos}
            if active and kind=="packing":
                packing = base_packing-{pos}
            if planner:
                planner.graph = edges
                planner.cache.clear()
            allocator = Allocator(edges,targets,packing,docks,jobs,policy) if policy!="priority" else None
            stalled = 0
            repeats.clear()
            if active:
                events.append([tick,"Dispatch policy: "+policy])
        for event in incidents:
            if event.tick != tick:
                continue
            r = next(r for r in robots if r["code"] == event.robot)
            if r["job"] is not None:
                pending.append(r["job"])
                pending.sort()
                r["job"] = None
            if not event.failed and r["state"] == "maintenance" and r["battery"] == 0:
                r["battery"] = 100
            r["state"] = "maintenance" if event.failed else "idle"
            events.append([tick, r["code"] + (" offline" if event.failed else " restored")])
            stalled = 0
            repeats.clear()
        frames.append([completed, units, [[*r["pos"],r["battery"],r["state"],r["job"]] for r in robots]])
        if completed == len(jobs):
            end = "All orders packed"
            break
        if planner:
            # Repeated movement can mask an otherwise blocked aisle.
            signature = (completed, tuple((r["pos"],r["job"],r["state"],
                         r["battery"] if r["state"]=="charging" else None) for r in robots))
            repeats[signature] = repeats.get(signature,0)+1
            if repeats[signature] >= 6 and not outage:
                end = "Repeated traffic pattern - check aisle space or restore robots"
                break
        if stalled >= 12 and not outage:
            end = "Blocked · check routes or restore robots"
            break
        if tick == LIMIT:
            break
        occupied = {r["pos"] for r in robots}
        progress = False
        requests = {}
        if allocator:
            chosen = allocator.assign(robots,pending)
            for idx,task in chosen.items():
                pending.remove(task)
                robots[idx].update(job=task,state="picking")
            for idx in allocator.charge:
                robots[idx]["state"]="charging"
        for i,r in enumerate(robots):
            pos, job = r["pos"], r["job"]
            if r["state"] == "maintenance":
                continue
            if job is None:
                if r["battery"] <= 35 or r["state"] == "charging":
                    r["state"] = "charging"
                elif pending and not allocator:
                    job = r["job"] = pending.pop(0)
                    r["state"] = "picking"
                else:
                    r["state"] = "idle"
                    if pos in packing | docks:
                        step = next((n for n in edges[pos] if n not in occupied | packing | docks), None)
                        if step:
                            occupied.remove(pos)
                            occupied.add(step)
                            r["pos"] = step
                            r["battery"] -= 0.5
                            progress = True
                    continue
            state = r["state"]
            goals = docks if state == "charging" else targets[job] if state == "picking" else packing
            if not goals:
                continue
            if pos in goals:
                if state == "charging":
                    r["battery"] = min(100,r["battery"]+10)
                    if r["battery"] == 100:
                        r["state"] = "idle"
                elif state == "picking":
                    r["state"] = "delivering"
                else:
                    completed += 1
                    units += jobs[job]["quantity"]
                    events.append([tick+1,f'{r["code"]} packed #{jobs[job]["id"]}'])
                    r.update(job=None,state="idle")
                progress = True
                continue
            if r["battery"] == 0:
                if job is not None:
                    pending.append(job)
                    pending.sort()
                r.update(job=None,state="maintenance")
                events.append([tick+1,r["code"]+" battery depleted"])
                continue
            if planner:
                requests[i] = goals
                continue
            step = route(pos, goals, occupied)
            if step is not None:
                occupied.remove(pos)
                occupied.add(step)
                r["pos"] = step
                r["battery"] -= 0.5
                progress = True
        if planner:
            before = planner.stats["yields"]
            for i, dest in planner.step(robots, requests, tick).items():
                robots[i]["pos"] = dest
                robots[i]["battery"] -= 0.5
                progress = True
            if planner.stats["yields"] > before:
                events.append([tick+1, "Traffic recovery: robot yielded"])
        stalled = 0 if progress else stalled+1
    return dict(allocation=allocation, frames=frames, events=events, end=end,
                navigation=dict(source=graph_source, algorithm=algorithm, **planner.stats) if planner else dict(source=graph_source, algorithm=algorithm, visits=visits,
                                searches=searches, moves=moves, waits=waits))


@router.post("/{warehouse_id}/simulate")
def simulate(site: Site, body: Run, db: DB):
    source = snapshot(site, db)
    db.rollback()
    digest = sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    if body.snapshot and body.snapshot != digest:
        raise HTTPException(409, "Warehouse changed. Load a new shift to continue.")
    if body.disruption:
        if body.incidents:
            raise HTTPException(422,"Reset the shift before comparing disruptions.")
        return dict(snapshot=digest,**evaluate(source,body,run))
    return dict(**source, snapshot=digest, **run(source, body.incidents, body.algorithm, body.compare, body.allocation))

