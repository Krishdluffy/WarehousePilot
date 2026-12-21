"""Snapshot-based warehouse twin. Edits apply only to an in-memory scenario."""
from copy import deepcopy
from hashlib import sha256
import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field

from operations import DB, Site, Schema
from recovery import metrics
from simulation import run, snapshot

router = APIRouter(prefix="/api/v1/warehouses/{warehouse_id}/twin", tags=["Digital twin"])


class Change(Schema):
    x: int = Field(strict=True, ge=0, lt=40)
    y: int = Field(strict=True, ge=0, lt=40)
    kind: Literal["Robot", "Obstacle", "Packing", "Charging", "Remove"]


class Trial(Schema):
    snapshot: str = Field(pattern="^[0-9a-f]{64}$")
    demand: int = Field(100, strict=True, ge=50, le=200)
    allocation: Literal["priority", "hungarian", "ortools"] = "priority"
    edits: list[Change] = Field(default_factory=list, max_length=16)


def capture(site, db):
    source = snapshot(site, db)
    db.rollback()
    digest = sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    return source, digest


@router.get("")
def load(site: Site, db: DB):
    source, digest = capture(site, db)
    return dict(snapshot=digest, layout=source["layout"], robots=source["robots"],
                orders=len(source["jobs"]))


def scenario(source, body):
    trial = deepcopy(source)
    layout, fleet = trial["layout"], trial["robots"]
    cells = {(c["x"], c["y"]): c for c in layout["cells"]}
    names = {c["label"].upper() for c in cells.values()}
    touched = set()
    for edit in body.edits:
        point = edit.x, edit.y
        if point in touched or edit.x >= layout["width"] or edit.y >= layout["height"]:
            raise HTTPException(422, "Edit each floor position at most once, within the grid.")
        touched.add(point)
        if edit.kind == "Remove":
            cell = cells.get(point)
            if not cell or cell["kind"] not in ("Robot", "Obstacle", "Packing", "Charging"):
                raise HTTPException(422, "Only robots, obstacles and stations can be removed.")
            if cell["kind"] == "Robot":
                fleet[:] = [r for r in fleet if r["code"] != cell["label"].upper()]
            del cells[point]
            continue
        if point in cells:
            raise HTTPException(422, "Choose an empty position for each addition.")
        label = next(f"T{i}" for i in range(1, len(names)+2) if f"T{i}" not in names)
        names.add(label)
        cells[point] = dict(kind=edit.kind, label=label, x=edit.x, y=edit.y)
        if edit.kind == "Robot":
            fleet.append(dict(code=label, pos=list(point), battery=100, state="idle", job=None))
    layout["cells"] = list(cells.values())
    if not 1 <= len(fleet) <= 16:
        raise HTTPException(422, "Keep 1 to 16 robots in the scenario.")
    if not {"Charging", "Packing"} <= {c["kind"] for c in cells.values()}:
        raise HTTPException(422, "Keep a charging station and a packing station.")
    jobs = source["jobs"]
    count = (len(jobs) * body.demand + 50) // 100
    if count > 150:
        raise HTTPException(422, "Reduce demand to keep the trial within 150 orders.")
    # Evenly sample or repeat the priority-sorted queue, retaining shelf and quantity.
    trial["jobs"] = [dict(jobs[i * len(jobs) // count], id=-(i+1)) for i in range(count)]
    return trial


def replay(source, policy):
    shift = run(source, [], "cooperative", allocation=policy)
    score = metrics(shift, len(source["jobs"]))
    frames = [[packed, [bot[:2] for bot in bots]] for packed, _, bots in shift["frames"]]
    return dict(layout=source["layout"], codes=[r["code"] for r in source["robots"]],
                frames=frames, allocation=policy, **score)


@router.post("")
def compare(site: Site, body: Trial, db: DB):
    source, digest = capture(site, db)
    if digest != body.snapshot:
        raise HTTPException(409, "Warehouse changed. Reload the twin before comparing.")
    trial = scenario(source, body)
    return dict(snapshot=digest, baseline=replay(source, "priority"),
                trial=replay(trial, body.allocation))


class Search(Trial):
    goal: Literal["fastest", "lean"] = "fastest"


def alternatives(base, edits):
    """Explore one smaller fleet and one demand-aware robot placement."""
    yield "Current fleet", edits
    if len(edits) >= 16:
        return
    touched = {(e.x, e.y) for e in edits}
    fleet = base["robots"]
    removable = [r for r in fleet if tuple(r["pos"]) not in touched]
    if len(fleet) > 1 and removable:
        bot = min(removable, key=lambda r: (r["state"] != "maintenance", r["battery"], r["code"]))
        x, y = bot["pos"]
        yield "Remove " + bot["code"], edits + [Change(x=x, y=y, kind="Remove")]
    if len(fleet) >= 16:
        return
    layout = base["layout"]
    occupied = {(c["x"], c["y"]) for c in layout["cells"]} | touched
    options = [(x, y) for y in range(layout["height"]) for x in range(layout["width"])
               if (x, y) not in occupied]
    if options:
        def distance(point):
            x, y = point
            return sum(abs(x-j["target"][0]) + abs(y-j["target"][1]) for j in base["jobs"])

        x, y = min(options, key=distance)
        yield f"Add at ({x}, {y})", edits + [Change(x=x, y=y, kind="Robot")]


def rank(rows, goal):
    complete = [r for r in rows if r["packed"] == r["total"]]
    fastest = min((r["seconds"] for r in complete), default=0)

    def score(r):
        if r["packed"] < r["total"]:
            return 2, -r["packed"], r["waits"], r["robots"]
        if goal == "lean" and 10*r["seconds"] <= 11*fastest:
            return 0, r["robots"], r["seconds"], r["waits"]
        return 1, r["seconds"], r["robots"], r["waits"]

    return sorted(rows, key=score)


def search(source, body):
    base = scenario(source, body)
    graph_cache = {}
    rows = []
    for change, edits in alternatives(base, body.edits):
        candidate = base if edits == body.edits else scenario(source, body.model_copy(update={"edits": edits}))
        for policy in ("priority", "hungarian", "ortools"):
            shift = run(candidate, [], "cooperative", allocation=policy, graph_cache=graph_cache)
            stats = metrics(shift, len(candidate["jobs"]))
            rows.append(dict(**stats, change=change, edits=edits, allocation=policy,
                             robots=len(candidate["robots"]),
                             current=edits == body.edits and policy == body.allocation))
    ranked = rank(rows, body.goal)
    winner = ranked[0]
    current = next(r for r in rows if r["current"])
    finished = winner["packed"] == winner["total"]
    if not finished:
        reason = "No tested configuration finished the queue. Check blocked routes and robot availability."
    else:
        reason = ("Fewest robots within 10% of the fastest completed shift."
                  if body.goal == "lean" else "Fastest completed shift among tested configurations.")
        if current["packed"] == current["total"]:
            delta = winner["seconds"] - current["seconds"]
            reason += (f" {abs(delta)}s {'slower' if delta > 0 else 'faster'} than your scenario."
                       if delta else " Same completion time as your scenario.")
        else:
            reason += " Your starting scenario did not finish."
    return dict(rows=ranked, finished=finished, reason=reason, goal=body.goal)


@router.post("/optimize")
def optimize(site: Site, body: Search, db: DB):
    source, digest = capture(site, db)
    if digest != body.snapshot:
        raise HTTPException(409, "Warehouse changed. Reload the twin before optimizing.")
    return search(source, body)
