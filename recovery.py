"""One timed disruption per experiment, with identical pre-event conditions."""
from collections import Counter
from typing import Literal
from fastapi import HTTPException
from pydantic import Field
from operations import Schema


class Disruption(Schema):
    kind: Literal["robot","aisle","stock","surge","packing","charging"]
    tick: int = Field(strict=True,ge=0,lt=1500)
    duration: int = Field(default=60,strict=True,ge=5,le=300)
    target: str = Field(default="",max_length=32)


def prepare(body, source, baseline):
    frames=baseline["frames"]
    if body.tick>=len(frames)-1:
        raise HTTPException(422,"Choose a point before the end of the original shift.")
    cells=source["layout"]["cells"]
    bots=frames[body.tick][2]
    event=body.model_dump()
    event.update(until=body.tick+body.duration,position=None,extra=0)
    if body.kind=="aisle":
        unavailable={(c["x"],c["y"]) for c in cells if c["kind"]!="Robot"}
        unavailable.update(tuple(r[:2]) for r in bots)
        traffic=Counter(tuple(r[:2]) for frame in frames[body.tick+1:body.tick+body.duration+1]
                        for r in frame[2] if tuple(r[:2]) not in unavailable)
        if not traffic:
            raise HTTPException(422,"No open aisle with upcoming traffic. Choose an earlier time.")
        p=traffic.most_common(1)[0][0]
        event.update(position=p,target=f"Column {p[0]+1}, row {p[1]+1}")
    elif body.kind=="surge":
        event.update(extra=min(20,max(1,len(source["jobs"])//3)),target="Urgent orders",until=None)
    elif body.kind=="robot":
        active=[r["code"] for r,b in zip(source["robots"],bots) if b[3]!="maintenance"]
        if not active or (body.target and body.target not in active):
            raise HTTPException(422,"Choose an operational robot.")
        event["target"]=body.target or active[0]
    else:
        kind={"stock":"Shelf","charging":"Charging","packing":"Packing"}[body.kind]
        options={c["label"]:(c["x"],c["y"]) for c in cells if c["kind"]==kind}
        label=body.target or next(iter(options))
        if body.kind=="stock" and not body.target:
            demand=Counter(source["jobs"][r[4]]["shelf"] for frame in frames[body.tick:]
                           for r in frame[2] if r[3]=="picking")
            if demand:
                label=demand.most_common(1)[0][0]
        if label not in options:
            raise HTTPException(422,"Choose an existing location.")
        event.update(target=label,position=options[label])
    return event


def apply(event, active, robots, pending, jobs, held, events, tick):
    """Suspend unpicked work only. Completed picks remain in transit."""
    label,kind=event["target"],event["kind"]
    events.append([tick,f"{kind}: {label} "+("disrupted" if active else "restored")])
    if kind=="robot":
        r=next(r for r in robots if r["code"]==label)
        if r["job"] is not None:
            pending.append(r["job"])
            pending.sort()
            r["job"]=None
        r["state"]="maintenance" if active else "idle"
    elif kind=="stock":
        if active:
            for r in robots:
                if r["state"]=="picking" and jobs[r["job"]]["shelf"]==label:
                    pending.append(r["job"])
                    r.update(job=None,state="idle")
            held.extend(j for j in pending if jobs[j]["shelf"]==label)
            pending[:]=[j for j in pending if j not in held]
            events.append([tick,f"{len(held)} orders on hold"])
        else:
            pending.extend(held)
            pending.sort()
            held.clear()
    elif kind=="surge":
        pending[:0]=list(range(len(jobs)-event["extra"],len(jobs)))


def metrics(shift,total):
    last=shift["frames"][-1]
    return dict(packed=last[0],total=total,seconds=len(shift["frames"])-1,
                waits=shift["navigation"]["waits"],end=shift["end"])


def evaluate(source,body,run):
    original=run(source,[],body.algorithm,False,body.allocation)
    event=prepare(body.disruption,source,original)
    jobs=list(source["jobs"])
    for i in range(event["extra"]):
        jobs.append(dict(jobs[i%len(source["jobs"])],id=-(i+1),priority="High",quantity=1))
    trial=dict(source,jobs=jobs)
    scores={"baseline":metrics(original,len(source["jobs"]))}
    best=None
    for policy in dict.fromkeys([body.allocation,"priority","hungarian","ortools"]):
        result=run(trial,[],body.algorithm,False,body.allocation,event,policy)
        score=scores[policy]=metrics(result,len(jobs))
        rank=(-score["packed"],score["seconds"],score["waits"])
        if best is None or rank<best[0]:
            best=rank,policy,result
    _,winner,result=best
    return dict(**trial,**result,recovery=dict(event=event,scores=scores,
                current=body.allocation,winner=winner))

