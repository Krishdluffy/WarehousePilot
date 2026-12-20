"""Unit-cost warehouse navigation over a reusable 40x40 graph."""
from functools import lru_cache
from heapq import heappush, heappop
from itertools import count
import os
from pathlib import Path

from fastapi import HTTPException
from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError


def neighbors(p):
    x,y = p
    return [(x-1,y),(x+1,y),(x,y-1),(x,y+1)]


@lru_cache
def driver():
    uri = os.getenv("NEO4J_URI")
    key = Path(__file__).resolve().parent.parent.parent / "work" / "graph.key"
    if uri:
        password = os.environ["NEO4J_PASSWORD"]
    elif key.exists():
        password = key.read_text().strip()
        uri = "bolt://127.0.0.1:17687"
    else:
        return None
    return GraphDatabase.driver(uri, auth=(os.getenv("NEO4J_USER","neo4j"),password),
                                connection_timeout=3, max_transaction_retry_time=2)


def seed():
    client = driver()
    if client is None:
        raise RuntimeError("Configure Neo4j before seeding")
    with client.session() as session:
        session.run("CREATE CONSTRAINT wp_grid_id IF NOT EXISTS FOR (n:WPGridV1) REQUIRE n.id IS UNIQUE").consume()
        session.run("UNWIND range(0,1599) AS i MERGE (:WPGridV1 {id:i})").consume()
        session.run("""UNWIND range(0,1599) AS i
            MATCH (a:WPGridV1 {id:i})
            UNWIND [i+1,i+40] AS j
            WITH a,i,j WHERE j<1600 AND (j=i+40 OR i%40<>39)
            MATCH (b:WPGridV1 {id:j})
            MERGE (a)-[:WP_STEP]->(b)""").consume()


def network(free):
    embedded = {p:[n for n in neighbors(p) if n in free] for p in free}
    try:
        client = driver()
        if client is None:
            return embedded, "In memory"
        with client.session() as session:
            rows = session.run("""UNWIND $ids AS i MATCH (a:WPGridV1 {id:i})
                OPTIONAL MATCH (a)-[:WP_STEP]-(b:WPGridV1)
                RETURN i,collect(b.id) AS adjacent""",ids=[x+40*y for x,y in free])
            graph = {}
            for i, adjacent in rows:
                p = (i%40,i//40)
                links = {(j%40,j//40) for j in adjacent} & free
                graph[p] = sorted(links,key=neighbors(p).index)
        if graph != embedded:
            raise ValueError("Incomplete grid")
        return graph, "Neo4j"
    except (DriverError, Neo4jError, OSError, ValueError, KeyError):
        if os.getenv("NEO4J_URI"):
            raise HTTPException(503,"Configured Neo4j grid unavailable.") from None
        return embedded, "In memory (local graph unavailable)"


def shortest(edges, start, goals, blocked, algorithm):
    """Return a shortest path including the start, and number of settled cells."""
    goals = goals - (blocked - {start})
    if not goals:
        return [], 0
    serial = count()
    queue = [(0,0,next(serial),start)]
    parent = {start:None}
    distance = {start:0}
    visited = 0
    while queue:
        _,cost,_,point = heappop(queue)
        if cost != distance[point]:
            continue
        visited += 1
        if point in goals:
            path = []
            while point is not None:
                path.append(point)
                point = parent[point]
            return path[::-1], visited
        for n in edges[point]:
            if n in blocked or distance.get(n, float("inf")) <= cost+1:
                continue
            distance[n] = cost+1
            parent[n] = point
            h = 0
            if algorithm == "astar" and len(goals) <= 16:
                h = min(abs(n[0]-x)+abs(n[1]-y) for x,y in goals)
            heappush(queue,(cost+1+h,cost+1,next(serial),n))
    return [], visited


if __name__ == "__main__":
    seed()
    grid, source = network({(x,y) for x in range(40) for y in range(40)})
    assert source == "Neo4j"
    print(source,len(grid),sum(map(len,grid.values()))//2)
    driver().close()
