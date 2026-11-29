"""Clarke-Wright savings heuristic, savings-list version: build the saving for
every pair of customers, sort them, and merge in that order.
 O(n^2) space, O(n^2 log n) time.
srcs/clarke_wright.py in O(n) space, O(n * E) time.
"""


def costs(graph):
    # cheapest edge cost for every linked pair of nodes, keyed both ways
    best = {}
    for e in graph.edges:
        a, b = e.node_1, e.node_2
        if a is not b and ((a, b) not in best or e.cost < best[(a, b)]):
            best[(a, b)] = best[(b, a)] = e.cost
    return best


class Route:
    def __init__(self, c):
        self.cus = [c]
        self.load = c.demand


def solve(graph, fleet):
    depot = graph.root
    if depot is None:
        raise ValueError("graph has no root")
    cus = [n for n in graph.nodes if n is not depot]
    if not cus:
        return 0, [[] for _ in fleet]
    if not fleet:
        return None

    d = costs(graph)
    savings = []
    for x, i in enumerate(cus):
        for j in cus[x + 1 :]:
            legs = (d.get((depot, i)), d.get((depot, j)), d.get((i, j)))
            if None not in legs:
                savings.append((legs[0] + legs[1] - legs[2], i, j))
    savings.sort(key=lambda s: -s[0])

    cap = max(fleet)  # a merged route has to fit in some vehicle
    of = {c: Route(c) for c in cus}  # of[c]: the route c is on
    for _, i, j in savings:
        a, b = of[i], of[j]
        if a is b or a.load + b.load > cap:
            continue
        if i not in (a.cus[0], a.cus[-1]) or j not in (b.cus[0], b.cus[-1]):
            continue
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
        if route:
            legs = [d.get(p) for p in zip([depot] + route, route + [depot])]
            if None in legs:
                return None
            total += sum(legs)
    return total, routes
