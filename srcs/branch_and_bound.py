"""Branch and bound: the same optimum as brute force, on a smaller tree.

solve(graph, fleet, time_limit=None) -> (cost, routes) or None.
cost is a number. routes has one list of customer nodes per vehicle.
Same contract as brute_force.solve, including TimeoutError when time_limit
is set. The outline below is what the search does.

Why this exists
    Brute force builds every vehicle assignment in memory, then every visit
    order, then prices the finished routing. This search makes those same
    choices one customer at a time and drops a branch as soon as it cannot
    beat the best complete routing already found. The answer is still optimal.
    Once it is in, it is the exact solver to test the heuristics against on
    graphs where brute force has already passed 20 seconds.

Search state
    routes      one customer list per vehicle, fleet order, copied when saved
    loads       demand already on each vehicle
    end         last customer on the open route, or the depot when it is empty
    spent       cost of edges already chosen. The open route's return to the
                depot is not in spent yet.
    vehicle     index of the vehicle being filled
    remaining   customers not placed yet

One recursive step, in this order
    1. Place. For each remaining customer that still fits on this vehicle and
       has an edge from end, append that customer, add edge_cost(end, customer)
       to spent, and recurse. Try nearer customers first so a complete routing
       shows up early and later branches can be cut. Every customer that fits
       is still tried.
    2. Close. Finish this vehicle and move to the next one. An empty vehicle
       closes for free. A used vehicle closes only when edge_cost(end, depot)
       exists, and that return is added to spent. Spare vehicles are the empty
       closes, so fleet order stays fixed and each routing is built once.
    3. Done. Every customer is placed and the last used route is closed.
       If spent is cheaper than the best complete cost, keep a copy of routes.

Prune, and only these
    Capacity: demand would pass the vehicle's capacity.
    Missing edge: edge_cost returned None. That partial route is impossible.
    Cost, any graph whose edges are >= 0: spent >= best complete cost.
        Every edge still to be added costs at least 0, so this partial cannot win.
    Cost, Euclidean graphs only: spent + edge_cost(end, depot) >= best.
        Triangle inequality makes any finish of the open route at least the
        straight return, and later vehicles only add more. Do not use this on
        the random-cost graphs; a detour there can be cheaper than the direct hop.
    Cost, every graph: spent + a minimum connector of the depot, the open end,
        and the customers still waiting. Any finish has to join those with
        new hops, and that set of hops costs at least a spanning tree.
        The straight return ignores waiting customers, so it barely prunes.
    Same partial state: the customers still waiting, the open end, the vehicle,
        and its load already decide the future. A more expensive way to reach
        that same state is dropped, so visit orders are not all searched.
    Time: time.perf_counter() >= deadline raises TimeoutError, same as brute force.
        Check at the start of each recursive call. time_limit=None means no cutoff.

What not to do
    Do not build the assignment list or the permutation list up front.
    Do not drop a branch because it looks unlikely. A bound has to be a real
    lower bound, or the result can beat brute force's cost and the finalized
    tests will fail.
    Do not mutate the incumbent's route lists after saving them.

Same edges as brute force, before the search
    No root raises ValueError("graph has no root").
    No customers returns (0, one empty route per vehicle).
    No fleet returns None.
    If no complete routing is feasible, return None.
"""

import math
import time

from srcs.clarke_wright import solve as clarke_solve
from srcs.models import edge_cost


def deadline_at(time_limit):
    # None means the search runs until it finishes.
    if time_limit is None:
        return None
    return time.perf_counter() + time_limit


def expired(deadline):
    return deadline is not None and time.perf_counter() >= deadline


def check_time(deadline):
    if expired(deadline):
        raise TimeoutError("branch and bound time limit reached")


def fits(load, demand, capacity):
    return load + demand <= capacity


def blank(fleet):
    # One empty route and a zero load per vehicle. Vehicle 0 is open.
    count = len(fleet)
    return [[] for _ in range(count)], [0 for _ in range(count)]


def copy_routes(routes):
    return [list(route) for route in routes]


def nearer_first(end, customers):
    # Missing edges sort last. Equal costs keep the order the caller passed.
    def key(customer):
        step = edge_cost(end, customer)
        if step is None:
            return (1, 0)
        return (0, step)

    return sorted(customers, key=key)


def cannot_win(spent, best):
    # Edges still to be added cost at least 0, so spent already decides this.
    return spent >= best


def euclidean_bound(spent, end, depot):
    # Straight return is a lower bound only when the graph obeys triangle inequality.
    if end is depot:
        return spent
    back = edge_cost(end, depot)
    if back is None:
        return None
    return spent + back


def place(routes, loads, end, spent, vehicle, customer, capacity):
    # Append one customer, or None when the demand or the edge does not work.
    if not fits(loads[vehicle], customer.demand, capacity):
        return None
    step = edge_cost(end, customer)
    if step is None:
        return None
    routes2 = list(routes)
    routes2[vehicle] = routes[vehicle] + [customer]
    loads2 = list(loads)
    loads2[vehicle] = loads[vehicle] + customer.demand
    return routes2, loads2, customer, spent + step


def close(routes, end, spent, vehicle, depot):
    # Finish this vehicle. An empty one is free. A used one must get back.
    if routes[vehicle]:
        back = edge_cost(end, depot)
        if back is None:
            return None
        spent = spent + back
    return spent, vehicle + 1, depot


def keep(routes, spent, best):
    # First complete cost wins a tie. The saved lists are not the search's lists.
    if cannot_win(spent, best):
        return None
    return spent, copy_routes(routes)


def uses_return_bound(nodes):
    # A point on every node means the edges are coordinate distances.
    return all(node.x is not None and node.y is not None for node in nodes)


def dominated(spent, end, depot, best, use_return_bound):
    # True when this partial routing cannot beat the best complete one.
    if cannot_win(spent, best):
        return True
    if not use_return_bound:
        return False
    bound = euclidean_bound(spent, end, depot)
    return bound is not None and cannot_win(bound, best)


def record(routes, end, spent, vehicle, depot, best_cost):
    # Close the open route, then keep the routing when it is cheaper.
    closed = close(routes, end, spent, vehicle, depot)
    if closed is None:
        return None
    spent2, _vehicle2, _end2 = closed
    return keep(routes, spent2, best_cost)


def cost_table(nodes):
    # One lookup per pair. Scanning edge lists inside the search was the slow part.
    table = {}
    for index, left in enumerate(nodes):
        for right in nodes[index + 1 :]:
            step = edge_cost(left, right)
            table[(left, right)] = step
            table[(right, left)] = step
    return table


def mst_cost(nodes, table):
    # Minimum connector. None when some node cannot be reached.
    count = len(nodes)
    if count <= 1:
        return 0
    inside = [False] * count
    cheapest = [None] * count
    inside[0] = True
    for index in range(1, count):
        cheapest[index] = table.get((nodes[0], nodes[index]))
    total = 0
    for _ in range(count - 1):
        pick = None
        pick_cost = None
        for index in range(count):
            step = cheapest[index]
            if inside[index] or step is None:
                continue
            if pick_cost is None or step < pick_cost:
                pick = index
                pick_cost = step
        if pick is None:
            return None
        inside[pick] = True
        total += pick_cost
        for index in range(count):
            if inside[index]:
                continue
            step = table.get((nodes[pick], nodes[index]))
            if step is None:
                continue
            if cheapest[index] is None or step < cheapest[index]:
                cheapest[index] = step
    return total


def degree_bound(depot, end, remaining, table):
    # Each waiting customer is entered and left. Half the sum cannot over-count.
    total = 0
    for customer in remaining:
        options = []
        depot_hop = table.get((customer, depot))
        if depot_hop is not None:
            options.append(depot_hop)
            options.append(depot_hop)
        if end is not depot:
            hop = table.get((customer, end))
            if hop is not None:
                options.append(hop)
        for other in remaining:
            if other is customer:
                continue
            hop = table.get((customer, other))
            if hop is not None:
                options.append(hop)
        if len(options) < 2:
            return None
        options.sort()
        total += options[0] + options[1]
    return total / 2


def connect_bound(depot, end, remaining, table):
    # Future hops must join the depot, the open end, and every waiting customer.
    if end is depot:
        nodes = [depot]
    else:
        nodes = [depot, end]
    nodes.extend(remaining)
    tree = mst_cost(nodes, table)
    if tree is None:
        return None
    legs = degree_bound(depot, end, remaining, table)
    if legs is None:
        return None
    if legs > tree:
        return legs
    return tree


def adopt(graph, depot, fleet, customers, best):
    # A priced Clarke-Wright routing is only an upper bound. Search can still replace it.
    hint = clarke_solve(graph, fleet)
    if hint is None:
        return
    _cost, routes = hint
    if len(routes) != len(fleet):
        return
    seen = []
    total = 0
    for route, cap in zip(routes, fleet):
        load = 0
        prev = depot
        for node in route:
            step = edge_cost(prev, node)
            if step is None:
                return
            total += step
            load += node.demand
            prev = node
        if load > cap:
            return
        if route:
            back = edge_cost(prev, depot)
            if back is None:
                return
            total += back
        seen.extend(route)
    if len(seen) != len(customers):
        return
    if {id(node) for node in seen} != {id(node) for node in customers}:
        return
    best[0] = total
    best[1] = copy_routes(routes)


def waiting(customers, mask):
    return [customers[index] for index in range(len(customers)) if mask & (1 << index)]


def search(routes, loads, end, spent, vehicle, depot, fleet, best, deadline, use_return_bound, table, customers, mask, seen, index_of):
    check_time(deadline)
    if vehicle >= len(fleet):
        return
    end_index = -1 if end is depot else index_of[end]
    state = (mask, end_index, vehicle, loads[vehicle])
    previous = seen.get(state)
    if previous is not None and spent >= previous:
        return
    seen[state] = spent
    if cannot_win(spent, best[0]):
        return
    if use_return_bound and end is not depot:
        back = table.get((end, depot))
        if back is not None and cannot_win(spent + back, best[0]):
            return
    if mask == 0:
        kept = record(routes, end, spent, vehicle, depot, best[0])
        if kept is not None:
            best[0], best[1] = kept
        return

    remaining = waiting(customers, mask)
    extra = connect_bound(depot, end, remaining, table)
    if extra is None or cannot_win(spent + extra, best[0]):
        return

    def sort_key(customer):
        step = table.get((end, customer))
        if step is None:
            return (1, 0)
        return (0, step)

    for customer in sorted(remaining, key=sort_key):
        step = table.get((end, customer))
        if step is None or not fits(loads[vehicle], customer.demand, fleet[vehicle]):
            continue
        route = routes[vehicle]
        route.append(customer)
        loads[vehicle] += customer.demand
        search(
            routes,
            loads,
            customer,
            spent + step,
            vehicle,
            depot,
            fleet,
            best,
            deadline,
            use_return_bound,
            table,
            customers,
            mask ^ (1 << index_of[customer]),
            seen,
            index_of,
        )
        route.pop()
        loads[vehicle] -= customer.demand

    if routes[vehicle]:
        back = table.get((end, depot))
        if back is None:
            return
        spent2 = spent + back
    else:
        spent2 = spent
    search(
        routes,
        loads,
        depot,
        spent2,
        vehicle + 1,
        depot,
        fleet,
        best,
        deadline,
        use_return_bound,
        table,
        customers,
        mask,
        seen,
        index_of,
    )


def solve(graph, fleet, time_limit=None):
    depot = graph.root
    if depot is None:
        raise ValueError("graph has no root")
    customers = [node for node in graph.nodes if node is not depot]
    if not customers:
        return 0, [[] for _ in fleet]
    if not fleet:
        return None

    routes, loads = blank(fleet)
    best = [math.inf, None]
    adopt(graph, depot, fleet, customers, best)
    search(
        routes,
        loads,
        depot,
        0,
        0,
        depot,
        fleet,
        best,
        deadline_at(time_limit),
        uses_return_bound(graph.nodes),
        cost_table(graph.nodes),
        customers,
        (1 << len(customers)) - 1,
        {},
        {node: index for index, node in enumerate(customers)},
    )
    if best[1] is None:
        return None
    return best[0], best[1]
