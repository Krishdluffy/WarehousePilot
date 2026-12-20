"""Rolling-horizon prioritized space-time A* for unit-speed warehouse robots."""
from collections import deque
from heapq import heappop, heappush
from itertools import count

WINDOW = 6


class Reservations:
    def __init__(self):
        self.cells = set()
        self.edges = set()

    def allows(self, src, dst, t):
        return (t, dst) not in self.cells and (t, dst, src) not in self.edges

    def reserve(self, path):
        for t in range(1, WINDOW + 1):
            src, dst = path[min(t-1, len(path)-1)], path[min(t, len(path)-1)]
            self.cells.add((t, dst))
            self.edges.add((t, src, dst))


def distances(graph, goals, fixed):
    # Reverse BFS gives an admissible lower bound on this undirected grid.
    dist = {p:0 for p in goals if p not in fixed}
    queue = deque(dist)
    while queue:
        p = queue.popleft()
        for nxt in graph[p]:
            if nxt not in dist and nxt not in fixed:
                dist[nxt] = dist[p]+1
                queue.append(nxt)
    return dist


def search(graph, start, dist, reserved):
    if start not in dist:
        return [start], 0
    serial = count()
    queue = [(dist[start], dist[start], next(serial), [start])]
    seen = {(0,start)}
    expanded = 0
    while queue:
        _, h, _, path = heappop(queue)
        pos, t = path[-1], len(path)-1
        expanded += 1
        if t == WINDOW or (h == 0 and all(
                reserved.allows(pos, pos, k) for k in range(t+1,WINDOW+1))):
            return path, expanded
        for nxt in [*graph[pos], pos]:
            state = (t+1, nxt)
            if nxt not in dist or state in seen or not reserved.allows(pos,nxt,t+1):
                continue
            seen.add(state)
            heappush(queue,(t+1+dist[nxt],dist[nxt],next(serial),path+[nxt]))
    return [start], expanded


class Planner:
    def __init__(self, graph):
        self.graph = graph
        self.cache = {}
        self.age = {}
        self.stats = dict(searches=0, moves=0, waits=0, yields=0, recoveries=0,
                          visits={"cooperative":0}, horizon=WINDOW)

    def step(self, robots, requests, tick):
        reserved = Reservations()
        fixed = frozenset(r["pos"] for r in robots if r["state"]=="maintenance")
        order = sorted(range(len(robots)),key=lambda i:(
            -self.age.get(i,0), (i-tick)%len(robots)))
        # Unplanned robots hold their cells until their turn. This guarantees
        # a safe wait even when a robot cannot reach any goal.
        for r in robots:
            reserved.reserve([r["pos"]])
        moves = {}
        for i in order:
            if i not in requests:
                self.age[i] = 0
                continue
            start = robots[i]["pos"]
            for t in range(1,WINDOW+1):
                reserved.cells.discard((t,start))
                reserved.edges.discard((t,start,start))
            key = (frozenset(requests[i]),fixed)
            if key not in self.cache:
                if len(self.cache)>=160:
                    self.cache.clear()
                self.cache[key] = distances(self.graph,*key)
            path, expanded = search(self.graph,start,self.cache[key],reserved)
            self.stats["searches"] += 1
            self.stats["visits"]["cooperative"] += expanded
            # Yield into a free side cell after repeated waits. Never displace
            # maintenance robots or violate a previously reserved movement.
            if (len(path)<2 or path[1]==start) and self.age.get(i,0)>=2:
                choices = [p for p in self.graph[start] if reserved.allows(start,p,1)
                           and all(reserved.allows(p,p,t) for t in range(2,WINDOW+1))]
                if choices:
                    dest = min(choices,key=lambda p:(len(self.graph[p]),p))
                    path = [start,dest]
                    self.stats["yields"] += 1
            reserved.reserve(path)
            if len(path)>1 and path[1]!=start:
                moves[i] = path[1]
                self.stats["moves"] += 1
                if self.age.get(i,0)>=2:
                    self.stats["recoveries"] += 1
                self.age[i] = 0
            else:
                self.age[i] = self.age.get(i,0)+1
                self.stats["waits"] += 1
        return moves

