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
