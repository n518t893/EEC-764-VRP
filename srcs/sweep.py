"""Sweep order customers clockwise around the depot, then fill the vehicles in that order.
"""

import math

from srcs.models import edge_cost


def angle(depot, n):
    # clockwise from the +x axis, in [0, 2*pi)
    return (-math.atan2(n.y_coord - depot.y_coord, n.x_coord - depot.x_coord)) % (2 * math.pi)


def dist(depot, n):
    return math.hypot(n.x_coord - depot.x_coord, n.y_coord - depot.y_coord)


def r_cost(depot, route):
    # depot -> route -> depot over direct edges, or None if an edge is missing
    if not route:
        return 0
    total = 0
    prev = depot
    for n in route + [depot]:
        step = edge_cost(prev, n)
        if step is None:
            return None
        total += step
        prev = n
    return total


def solve(graph, fleet):
    depot = graph.root
    if depot is None:
        raise ValueError("graph has no root")
    cus = [n for n in graph.nodes if n is not depot]
    if not cus:
        return 0, [[] for _ in fleet]
    if not fleet:
        return None

    cus.sort(key=lambda n: (angle(depot, n), dist(depot, n)))

    routes = [[] for _ in fleet]
    v = 0  # v: vehicle being filled; once passed it is never reopened
    load = 0
    for c in cus:
        while v < len(fleet) and load + c.demand > fleet[v]:
            v += 1
            load = 0
        if v == len(fleet):
            return None
        routes[v].append(c)
        load += c.demand

    total = 0
    for route in routes:
        cost = r_cost(depot, route)
        if cost is None:
            return None
        total += cost
    return total, routes
