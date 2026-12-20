"""Rolling assignment of idle robots to reserved orders."""
from collections import Counter
from cooperative import distances

IDLE = 1_000_000
BLOCKED = 2*IDLE


def hungarian(matrix):
    """Shortest augmenting path Hungarian algorithm for rows <= columns."""
    n, m = len(matrix), len(matrix[0])
    if n > m or any(len(row) != m for row in matrix):
        raise ValueError("Expected a rectangular matrix with at least one column per robot")
    u, v = [0]*(n+1), [0]*(m+1)
    match, parent = [0]*(m+1), [0]*(m+1)
    for row in range(1,n+1):
        match[0] = row
        col = 0
        slack = [float("inf")]*(m+1)
        used = [False]*(m+1)
        while match[col]:
            used[col] = True
            i = match[col]
            delta = float("inf")
            for j in range(1,m+1):
                if used[j]:
                    continue
                reduced = matrix[i-1][j-1]-u[i]-v[j]
                if reduced < slack[j]:
                    slack[j], parent[j] = reduced, col
                if slack[j] < delta:
                    delta, nxt = slack[j], j
            for j in range(m+1):
                if used[j]:
                    u[match[j]] += delta
                    v[j] -= delta
                else:
                    slack[j] -= delta
            col = nxt
        while col:
            prev = parent[col]
            match[col] = match[prev]
            col = prev
    return [(match[j]-1,j-1) for j in range(1,m+1) if match[j]]


def min_cost(matrix, shelves):
    """Unit capacity per order, increasing marginal cost per shelf."""
    from ortools.graph.python import min_cost_flow
    flow = min_cost_flow.SimpleMinCostFlow()
    n, m = len(matrix), len(shelves)
    groups = {s:n+m+i for i,s in enumerate(dict.fromkeys(shelves))}
    sink = n+m+len(groups)
    arcs = {}
    for i,row in enumerate(matrix):
        flow.set_node_supply(i,1)
        flow.add_arc_with_capacity_and_unit_cost(i,sink,1,IDLE)
        for j,cost in enumerate(row):
            if cost < IDLE:
                arc = flow.add_arc_with_capacity_and_unit_cost(i,n+j,1,cost)
                arcs[arc] = (i,j)
    for j,s in enumerate(shelves):
        flow.add_arc_with_capacity_and_unit_cost(n+j,groups[s],1,0)
    for node in groups.values():
        for k in range(n):
            flow.add_arc_with_capacity_and_unit_cost(node,sink,1,8*k)
    flow.set_node_supply(sink,-n)
    if flow.solve() != flow.OPTIMAL:
        raise RuntimeError("No allocation solution")
    return [pair for arc,pair in arcs.items() if flow.flow(arc)]


class Allocator:
    def __init__(self, graph, targets, packing, docks, jobs, method):
        self.method, self.jobs = method, jobs
        self.routes = {}
        # Distances exclude shelves and static obstacles. Moving robots are
        # accounted for by the route planner after dispatch.
        dock_cost = distances(graph,docks,set())
        pack_cost = distances(graph,packing,set())
        self.reserve = {}
        for shelf,goals in zip((j["shelf"] for j in jobs),targets):
            if shelf in self.routes:
                continue
            self.routes[shelf] = [(distances(graph,{g},set()),pack_cost[g],g)
                                  for g in sorted(goals) if g in pack_cost]
        for p in packing:
            if p not in dock_cost:
                continue
            for cell,cost in distances(graph,{p},set()).items():
                self.reserve[cell] = min(self.reserve.get(cell,BLOCKED),cost+dock_cost[p])

    def assign(self, robots, pending):
        self.charge = set()
        ready = [i for i,r in enumerate(robots) if r["job"] is None and
                 r["state"]=="idle" and r["battery"]>35]
        if not ready or not pending:
            return {}
        busy = Counter(self.jobs[r["job"]]["shelf"] for r in robots if r["state"]=="picking")
        shelves = [self.jobs[j]["shelf"] for j in pending]
        matrix = []
        for i in ready:
            robot = robots[i]
            row = []
            for j,shelf in zip(pending,shelves):
                cost = BLOCKED
                for table,delivery,goal in self.routes[shelf]:
                    travel = table.get(robot["pos"],BLOCKED)
                    energy = travel+self.reserve.get(goal,BLOCKED)
                    if energy+4 > 2*robot["battery"]:
                        continue
                    priority = {"High":0,"Normal":12,"Low":24}[self.jobs[j]["priority"]]
                    penalty = max(0,40-int(robot["battery"]-energy/2))
                    cost = min(cost,travel+delivery+2+priority+penalty+8*busy[shelf])
                row.append(cost)
            if min(row) == BLOCKED and robot["battery"] < 100:
                self.charge.add(i)
            matrix.append(row)
        if self.method=="hungarian":
            pairs = hungarian([row+[IDLE]*len(ready) for row in matrix])
        else:
            pairs = min_cost(matrix,shelves)
        result = {}
        for i,j in pairs:
            if j<len(pending) and matrix[i][j]<IDLE:
                result[ready[i]]=pending[j]
        return result

