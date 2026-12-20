"""Freight network. All rates and transit times are illustrative."""
from collections import defaultdict
from functools import lru_cache
from heapq import heappop, heappush
import os
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

router = APIRouter(prefix="/api/v1/routes", tags=["Route planner"])
# USD per container and days per leg, including handling. Symmetric demo services.
SERVICES = [
 ("Mumbai","Dubai",460,4), ("Mumbai","Rotterdam",2900,16),
 ("Mumbai","Salalah",770,4), ("Mumbai","Colombo",410,3),
 ("Dubai","Suez",840,8), ("Dubai","Salalah",410,4),
 ("Dubai","Rotterdam",2080,15), ("Salalah","Suez",760,6),
 ("Suez","Rotterdam",800,9), ("Suez","Valencia",530,5),
 ("Valencia","Rotterdam",360,4), ("Mumbai","Mundra",180,2),
 ("Mundra","Dubai",370,4), ("Mundra","Salalah",610,5),
 ("Chennai","Colombo",230,2), ("Chennai","Singapore",670,5),
 ("Colombo","Singapore",360,5), ("Colombo","Salalah",650,6),
 ("Colombo","Suez",1460,10), ("Singapore","Dubai",1080,9),
 ("Singapore","Shanghai",510,6), ("Shanghai","Busan",220,2),
 ("Singapore","Hong Kong",280,4), ("Hong Kong","Shanghai",180,3),
 ("Busan","Tokyo",230,2), ("Hong Kong","Tokyo",560,4),
 ("Singapore","Sydney",850,10), ("Sydney","Colombo",1150,14),
 ("Rotterdam","Hamburg",190,2), ("Hamburg","New York",870,10),
 ("Rotterdam","New York",1150,8), ("Valencia","New York",1020,9),
 ("Colombo","Cape Town",1200,13), ("Cape Town","Rotterdam",1350,14),
 ("Salalah","Cape Town",1240,12), ("Cape Town","New York",1400,15),
 ("Mumbai","Kochi",230,2), ("Kochi","Colombo",150,2),
 ("Karachi","Dubai",350,3), ("Karachi","Mundra",190,2)
]
EDGES = sorted((a,b,c,d) for x,y,c,d in SERVICES for a,b in [(x,y),(y,x)])
PORTS = sorted({a for a, *_ in EDGES})
local = Path(__file__).resolve().parent.parent.parent / "work" / "graph.key"


def settings():
    if os.getenv("NEO4J_URI"):
        return os.environ["NEO4J_URI"], os.getenv("NEO4J_USER","neo4j"), os.environ["NEO4J_PASSWORD"]
    if local.exists() and not os.getenv("DATABASE_URL"):
        return "bolt://127.0.0.1:17687", "neo4j", local.read_text().strip()


@lru_cache
def driver():
    from neo4j import GraphDatabase
    uri,user,password = settings()
    return GraphDatabase.driver(uri, auth=(user,password), connection_timeout=3, max_transaction_retry_time=3)


def network():
    if not settings():
        return EDGES,"sample"
    from neo4j.exceptions import DriverError, Neo4jError
    try:
        with driver().session(database="neo4j") as session:
            edges = [tuple(r.values()) for r in session.run(
                "MATCH (a:FPPort)-[s:FP_SERVICE {network:'demo1'}]->(b:FPPort) "
                "RETURN a.name,b.name,s.usd,s.days ORDER BY a.name,b.name")]
        if not edges or any(a not in PORTS or b not in PORTS or type(c)!=int or type(d)!=int
                            or min(c,d)<=0 for a,b,c,d in edges):
            raise HTTPException(503,"Check the Neo4j sample network.")
        return edges,"neo4j"
    except (DriverError,Neo4jError,OSError) as exc:
        raise HTTPException(503,"Neo4j unavailable.") from exc


def seed():
    if not settings():
        raise RuntimeError("Configure Neo4j before seeding")
    with driver().session(database="neo4j") as s:
        s.run("CREATE CONSTRAINT fp_name IF NOT EXISTS FOR (p:FPPort) REQUIRE p.name IS UNIQUE").consume()
        s.run("""UNWIND $edges AS e
        MERGE (a:FPPort {name:e[0]}) MERGE (b:FPPort {name:e[1]})
        MERGE (a)-[r:FP_SERVICE {network:'demo1'}]->(b)
        SET r.usd=e[2], r.days=e[3]""",edges=EDGES).consume()
    if network()[0]!=EDGES:
        raise RuntimeError("Network differs from fixture")
    print(len(PORTS),"ports,",len(EDGES),"directed services verified")


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: str = Field(max_length=80)
    destination: str = Field(max_length=80)
    priority: Literal["cost","time"]="cost"
    avoid: list[str] = Field(default_factory=list,max_length=20)


def shortest(graph, start, end, priority, skip=None):
    # Dijkstra with a lexicographic tie-break on the secondary metric.
    heap=[(0,0,(start,))]
    seen=set()
    while heap:
        first,second,path=heappop(heap)
        node=path[-1]
        if node in seen:
            continue
        seen.add(node)
        if node==end:
            return first,second,path
        for nxt,(usd,days) in graph[node].items():
            if (node,nxt)==skip or nxt in seen:
                continue
            x,y=(usd,days) if priority=="cost" else (days,usd)
            heappush(heap,(first+x,second+y,path+(nxt,)))


def solve(plan, edges):
    if plan.origin==plan.destination or {plan.origin,plan.destination}.intersection(plan.avoid):
        raise HTTPException(422,"Select two distinct open ports.")
    if not {plan.origin,plan.destination,*plan.avoid}.issubset(PORTS):
        raise HTTPException(422,"Unsupported port.")
    graph=defaultdict(dict)
    for a,b,c,d in edges:
        if a not in plan.avoid and b not in plan.avoid:
            graph[a][b]=(c,d)
    def run(skip=None):
        return shortest(graph,plan.origin,plan.destination,plan.priority,skip)
    winner=run()
    if not winner:
        return []
    # Every distinct simple alternative omits at least one winning edge.
    other=min((candidate for pair in zip(winner[2],winner[2][1:])
               if (candidate:=run(pair))),default=None)
    results=[]
    for item in (winner,other):
        if item:
            stops=item[2]
            legs=[dict(origin=a,destination=b,usd=graph[a][b][0],days=graph[a][b][1])
                  for a,b in zip(stops,stops[1:])]
            results.append(dict(stops=stops,legs=legs,usd=sum(i["usd"] for i in legs),
                                days=sum(i["days"] for i in legs)))
    return results


@router.get("/ports")
def ports():
    return PORTS


@router.post("/optimize")
def optimize(plan: Plan):
    edges,source=network()
    return {"source":source,"routes":solve(plan,edges)}


if __name__=="__main__":
    seed()
