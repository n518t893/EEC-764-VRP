"""Nearest Neighbor.

solve(graph, fleet) -> (cost, routes) or None.
cost is a number. routes has one list of customer nodes per vehicle.
Same contract as the other solvers.
The outline below is the docs' pseudocode, corrected where that block
does not match this fleet problem.

What the docs say
    Start at the depot. Go to the closest unvisited customer the current
    vehicle can still carry. Repeat until that vehicle is full or every
    customer is served. Time O(n^2), extra space O(n). Not optimal: the
    closest stop can force a longer route later.

What that pseudocode actually does, and what is wrong with it
    It builds one tour, depot included at both ends, and never looks at
    demand or the fleet. The scan can also pick a customer with no edge,
    then append that empty choice. Distance is not named. This solver's
    route lists do not contain the depot, and a missing hop is not a stop.

Corrected procedure
    routes and loads start empty, one slot per vehicle, vehicle 0 open.
    current starts at the depot. visited is a local set, not node.was_visited,
    so a shared graph is left alone. The depot is not a customer.

    While customers remain and a vehicle is still open:
        Scan the unvisited customers in graph order.
        A candidate must have demand that still fits this vehicle and an
        edge_cost from current. Closest means the smallest edge_cost.
        A tie keeps the earlier customer, because the scan replaces only
        when the new cost is strictly smaller.
        If someone qualifies, append that customer, add the demand, mark
        them visited, and set current to them.
        If nobody qualifies, this vehicle is finished. Move to the next
        vehicle and set current back to the depot. Do not put a later
        customer on a vehicle already left behind.

    Then price every non-empty route as depot, its customers, depot,
    using edge_cost. Empty vehicles add nothing. The stored routes stay
    customers only.

    Return None when a customer fits on no remaining vehicle, or when a
    finished route has no hop back to the depot. A partial routing is not
    a result. No root raises ValueError. No customers returns
    (0, one empty route per vehicle). No fleet returns None.

Checks this has to pass
    One customer, edge 6, fleet [5]: cost 12, route [[customer]].
    Near edge 1 and far edge 10, with near-far edge 3, one vehicle of
    capacity 2: [[near, far]], cost 14.
    Those same customers with fleet [1, 1]: [[near], [far]], cost 22.
    The next vehicle starts at the depot, so each customer is an out-and-back.
    Depot-A 1, depot-B 5, depot-C 5, A-B 100, A-C 100, B-C 1, fleet [3, 3]:
    the first vehicle takes A, then B and C, because all three fit.
    The exact split is A alone and B-C, which costs less.
"""

from srcs.models import edge_cost


def fits(load, demand, capacity):
    return load + demand <= capacity


def blank(fleet):
    # One empty route and a zero load per vehicle. Vehicle 0 is open.
    count = len(fleet)
    return [[] for _ in range(count)], [0 for _ in range(count)]


def closest(current, customers, visited, load, capacity):
    # First customer in the list keeps a tie. A missing edge is not a stop.
    best = None
    best_cost = None
    for customer in customers:
        if customer in visited or not fits(load, customer.demand, capacity):
            continue
        step = edge_cost(current, customer)
        if step is None:
            continue
        if best_cost is None or step < best_cost:
            best = customer
            best_cost = step
    return best


def route_cost(depot, route):
    # Depot, customers, depot. An empty route costs nothing.
    total = 0
    previous = depot
    for customer in route:
        step = edge_cost(previous, customer)
        if step is None:
            return None
        total += step
        previous = customer
    if route:
        back = edge_cost(previous, depot)
        if back is None:
            return None
        total += back
    return total


def price(depot, routes):
    total = 0
    for route in routes:
        step = route_cost(depot, route)
        if step is None:
            return None
        total += step
    return total


def grow(current, route, load, customers, visited, capacity):
    # Append the closest customer this vehicle can still reach. None means it is full.
    customer = closest(current, customers, visited, load, capacity)
    if customer is None:
        return None
    route.append(customer)
    visited.add(customer)
    return customer, load + customer.demand


def stopped(current, customers, visited, load, capacity):
    return closest(current, customers, visited, load, capacity) is None


def solve(graph, fleet):
    depot = graph.root
    if depot is None:
        raise ValueError("graph has no root")
    customers = [node for node in graph.nodes if node is not depot]
    if not customers:
        return 0, [[] for _ in fleet]
    if not fleet:
        return None

    routes, loads = blank(fleet)
    visited = set()
    vehicle = 0
    current = depot
    while len(visited) < len(customers):
        if vehicle >= len(fleet):
            return None
        grown = grow(
            current,
            routes[vehicle],
            loads[vehicle],
            customers,
            visited,
            fleet[vehicle],
        )
        if grown is None:
            vehicle += 1
            current = depot
            continue
        current, loads[vehicle] = grown
    total = price(depot, routes)
    if total is None:
        return None
    return total, routes
