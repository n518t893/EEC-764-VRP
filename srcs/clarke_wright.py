"""Clarke-Wright start with one route per customer, then keep merging the two routes
whose join saves the most travel until no more merges are possible.
"""

from srcs.models import edge_cost


class Route:
    def __init__(self, c):
        self.cus = [c]
        self.load = c.demand


def other(e, n):
    # the far end of edge e from node n, or None if e doesn't touch n
    if e.node_1 is n:
        return e.node_2
    if e.node_2 is n:
        return e.node_1
    return None


def solve(graph, fleet):
    depot = graph.root
    if depot is None:
        raise ValueError("graph has no root")
    cus = [n for n in graph.nodes if n is not depot]
    if not cus:
        return 0, [[] for _ in fleet]
    if not fleet:
        return None

    pos = {c: k for k, c in enumerate(cus)}  # equal savings go to the pair that comes first
    leg = {}  # leg[c]: cheapest depot edge of customer c
    for e in depot.edges:
        c = other(e, depot)
        if c in pos and (c not in leg or e.cost < leg[c]):
            leg[c] = e.cost

    cap = max(fleet)  # a merged route has to fit in some vehicle
    of = {c: Route(c) for c in cus}  # of[c]: the route c is on
    while True:
        # biggest saving among pairs of route ends that can still merge
        best = None
        for i in cus:
            a = of[i]
            if i not in leg or i not in (a.cus[0], a.cus[-1]):
                continue
            for e in i.edges:
                j = other(e, i)
                if j not in leg or pos[j] <= pos[i]:
                    continue
                b = of[j]
                if a is b or j not in (b.cus[0], b.cus[-1]) or a.load + b.load > cap:
                    continue
                key = (leg[i] + leg[j] - e.cost, -pos[i], -pos[j])
                if best is None or key > best[0]:
                    best = (key, i, j)
        if best is None:
            break
        _, i, j = best
        a, b = of[i], of[j]
        # turn the routes so i ends a and j starts b, then join them
        if a.cus[-1] is not i:
            a.cus.reverse()
        if b.cus[0] is not j:
            b.cus.reverse()
        a.cus += b.cus
        a.load += b.load
        for c in b.cus:
            of[c] = a

    # biggest route to the biggest vehicle
    rs = sorted(dict.fromkeys(of.values()), key=lambda r: -r.load)
    if len(rs) > len(fleet):
        return None
    routes = [[] for _ in fleet]
    for r, v in zip(rs, sorted(range(len(fleet)), key=lambda v: -fleet[v])):
        if r.load > fleet[v]:
            return None
        routes[v] = r.cus

    total = 0
    for route in routes:
        if not route:
            continue
        prev = depot
        for n in route + [depot]:
            step = edge_cost(prev, n)
            if step is None:
                return None
            total += step
            prev = n
    return total, routes
