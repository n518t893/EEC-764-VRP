import math

from srcs.models import edge_cost


def solve(graph, fleet):
    depot = graph.root

    if depot is None:
        raise ValueError("no root in the graph")

    customers = [node for node in graph.nodes if node is not depot]

    if not customers:
        return 0, [[] for _ in fleet]

    if not fleet:
        return None

    for node in graph.nodes:
        if node.x is None or node.y is None:
            print("Sweep needs node coordinates.")
            return None

    def angle_key(node):
        angle = math.atan2(
            node.y - depot.y,
            node.x - depot.x,
        )
        return angle % math.tau, node.id

    customers = sorted(customers, key=angle_key)

    routes = [[] for _ in fleet]
    loads = [0 for _ in fleet]
    vehicle = 0

    for customer in customers:
        while (
            vehicle < len(fleet) and loads[vehicle] + customer.demand > fleet[vehicle]
        ):
            vehicle += 1

        if vehicle == len(fleet):
            return None

        routes[vehicle].append(customer)
        loads[vehicle] += customer.demand

    total = 0

    for route in routes:
        if not route:
            continue
        previous = depot
        for customer in route:
            cost = edge_cost(previous, customer)
            if cost is None:
                return None
            total += cost
            previous = customer
        back = edge_cost(previous, depot)
        if back is None:
            return None

        total += back
    return total, routes
