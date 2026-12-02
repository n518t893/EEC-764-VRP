"""clarke-wright savings tests
"""

import random
import unittest

from srcs import brute_force

BRUTE_FORCE_TIME_LIMIT = 20
from srcs.clarke_wright import solve
from srcs.generator import generate_fleet, generate_graph
from srcs.models import edge_cost, graph, graph_edge, graph_node


class Instance:
    def __init__(self, dep_dem=0):
        self.graph = graph(0)
        self._e_id = 0
        self.depot = self.add(dep_dem)
        self.graph.root = self.depot

    def add(self, dem):
        n = graph_node(len(self.graph.nodes), dem)
        self.graph.nodes.append(n)
        return n

    def link(self, a, b, cost):
        e = graph_edge(self._e_id, cost)
        self._e_id += 1
        e.node_1 = a
        e.node_2 = b
        a.edges.append(e)
        b.edges.append(e)
        self.graph.edges.append(e)
        return e

    def star(self, cost, *cus):
        # same depot leg cost for every customer given
        for c in cus:
            self.link(self.depot, c, cost)


def r_cost(depot, route):
    # cost of depot -> route -> depot, or None if an edge is missing
    total = 0
    prev = depot
    for n in route:
        step = edge_cost(prev, n)
        if step is None:
            return None
        total += step
        prev = n
    if route:
        back = edge_cost(prev, depot)
        if back is None:
            return None
        total += back
    return total


class ClarkeWrightTests(unittest.TestCase):
    def check(self, host, fleet, result):
        self.assertIsNotNone(result)
        cost, routes = result
        self.assertEqual(len(routes), len(fleet))
        seen = []
        total = 0
        for route, cap in zip(routes, fleet):
            self.assertLessEqual(sum(n.demand for n in route), cap)
            priced = r_cost(host.root, route)
            self.assertIsNotNone(priced)
            total += priced
            seen.extend(route)
        self.assertCountEqual(seen, [n for n in host.nodes if n is not host.root])
        self.assertAlmostEqual(cost, total)
        return cost, routes

    def test_out_and_back(self):
        inst = Instance()
        cus = inst.add(1)
        inst.link(inst.depot, cus, 6)

        cost, routes = self.check(inst.graph, [5], solve(inst.graph, [5]))

        self.assertEqual(cost, 12)
        self.assertEqual(routes, [[cus]])

    def test_merge(self):
        # joining a and b drops two depot legs (5 + 5) for one edge (2)
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        inst.star(5, a, b)
        inst.link(a, b, 2)

        cost, routes = self.check(inst.graph, [2], solve(inst.graph, [2]))

        self.assertEqual(cost, 12)
        self.assertIn(routes[0], ([a, b], [b, a]))

    def test_capacity_blocks_merge(self):
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        inst.star(5, a, b)
        inst.link(a, b, 2)

        cost, routes = self.check(inst.graph, [1, 1], solve(inst.graph, [1, 1]))

        self.assertEqual(cost, 20)
        self.assertCountEqual(routes, [[a], [b]])

    def test_biggest_saving_first(self):
        # a-b saves 10 and b-c saves 8; a vehicle holds two customers, so a-b wins and c rides alone
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        c = inst.add(1)
        inst.star(6, a, b, c)
        inst.link(a, b, 2)
        inst.link(b, c, 4)
        inst.link(a, c, 11)

        cost, routes = self.check(inst.graph, [2, 2], solve(inst.graph, [2, 2]))

        self.assertEqual(cost, 26)
        self.assertCountEqual([set(r) for r in routes], [{a, b}, {c}])

    def test_tie_goes_to_earlier_pair(self):
        # a-b and b-c both save 8 and only one can happen; the pair that comes first in node order wins
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        c = inst.add(1)
        inst.star(6, a, b, c)
        inst.link(a, b, 4)
        inst.link(b, c, 4)
        inst.link(a, c, 11)

        cost, routes = self.check(inst.graph, [2, 2], solve(inst.graph, [2, 2]))

        self.assertCountEqual([set(r) for r in routes], [{a, b}, {c}])
        self.assertEqual(cost, 28)

    def test_only_ends_join(self):
        # once a-b-c forms, b is inside the route, so d joins at c even though b-d saves more
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        c = inst.add(1)
        d = inst.add(1)
        inst.star(6, a, b, c, d)
        inst.link(a, b, 2)
        inst.link(b, c, 3)
        inst.link(b, d, 4)
        inst.link(c, d, 9)
        inst.link(a, d, 10)
        inst.link(a, c, 11)

        cost, routes = self.check(inst.graph, [4], solve(inst.graph, [4]))

        self.assertIn(routes[0], ([a, b, c, d], [d, c, b, a]))
        self.assertEqual(cost, 26)

    def test_turns_routes_to_join(self):
        # a-b and c-d form first; joining a to d means flipping both routes
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        c = inst.add(1)
        d = inst.add(1)
        inst.star(6, a, b, c, d)
        inst.link(a, b, 1)
        inst.link(c, d, 2)
        inst.link(a, d, 3)
        inst.link(a, c, 12)
        inst.link(b, c, 12)
        inst.link(b, d, 12)

        cost, routes = self.check(inst.graph, [4], solve(inst.graph, [4]))

        self.assertIn(routes[0], ([b, a, d, c], [c, d, a, b]))
        self.assertEqual(cost, 18)

    def test_merges_without_saving(self):
        # like the pseudocode, it merges whatever fits even when that saves nothing;
        # here it is the only way to serve both customers with one vehicle
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        inst.star(3, a, b)
        inst.link(a, b, 7)

        cost, routes = self.check(inst.graph, [2], solve(inst.graph, [2]))

        self.assertEqual(cost, 13)
        self.assertIn(routes[0], ([a, b], [b, a]))

    def test_not_optimal(self):
        # taking the biggest saving (a-b) first blocks the better pairs a-c and b-d
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        c = inst.add(1)
        d = inst.add(1)
        inst.star(6, a, b, c, d)
        inst.link(a, b, 2)
        inst.link(a, c, 3)
        inst.link(b, d, 3)
        inst.link(c, d, 11)
        inst.link(a, d, 12)
        inst.link(b, c, 12)

        cost, routes = self.check(inst.graph, [2, 2], solve(inst.graph, [2, 2]))
        best, _routes = self.check(inst.graph, [2, 2], brute_force.solve(inst.graph, [2, 2], time_limit=BRUTE_FORCE_TIME_LIMIT))

        self.assertCountEqual([set(r) for r in routes], [{a, b}, {c, d}])
        self.assertEqual(cost, 37)
        self.assertEqual(best, 30)

    def test_biggest_route_biggest_vehicle(self):
        # the merged route has load 3, and only vehicle 1 can carry it
        inst = Instance()
        a = inst.add(2)
        b = inst.add(1)
        inst.star(4, a, b)
        inst.link(a, b, 2)

        cost, routes = self.check(inst.graph, [1, 5], solve(inst.graph, [1, 5]))

        self.assertEqual(routes[0], [])
        self.assertIn(routes[1], ([a, b], [b, a]))
        self.assertEqual(cost, 10)

    def test_fleet_mismatch(self):
        # merging b-d first leaves routes of 3, 3 and 2 for vehicles of 4, 4 and 1;
        # the brute force fits everyone with a-d and b-c
        inst = Instance()
        a = inst.add(3)
        b = inst.add(2)
        c = inst.add(2)
        d = inst.add(1)
        inst.star(6, a, b, c, d)
        inst.link(b, d, 1)
        for x, y in ((a, b), (a, c), (a, d), (b, c), (c, d)):
            inst.link(x, y, 6)

        self.assertIsNone(solve(inst.graph, [4, 4, 1]))
        self.check(inst.graph, [4, 4, 1], brute_force.solve(inst.graph, [4, 4, 1], time_limit=BRUTE_FORCE_TIME_LIMIT))

    def test_over_cap(self):
        inst = Instance()
        cus = inst.add(4)
        inst.link(inst.depot, cus, 2)

        self.assertIsNone(solve(inst.graph, [3]))

    def test_missing_edge(self):
        # without an a-b edge the two customers can't share a route
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        inst.star(3, a, b)

        self.assertIsNone(solve(inst.graph, [2]))

        cost, routes = self.check(inst.graph, [1, 1], solve(inst.graph, [1, 1]))

        self.assertEqual(cost, 12)
        self.assertCountEqual(routes, [[a], [b]])

    def test_no_depot_edge(self):
        # hid only links to gate, so it has no saving and no route of its own
        inst = Instance()
        gate = inst.add(1)
        hid = inst.add(1)
        inst.link(inst.depot, gate, 2)
        inst.link(gate, hid, 1)

        self.assertIsNone(solve(inst.graph, [2]))
        self.assertIsNone(solve(inst.graph, [1, 1]))

    def test_depot_demand(self):
        # depot demand 9 is not a delivery; capacity 1 still serves the customer
        inst = Instance(dep_dem=9)
        cus = inst.add(1)
        inst.link(inst.depot, cus, 5)

        cost, routes = self.check(inst.graph, [1], solve(inst.graph, [1]))

        self.assertEqual(cost, 10)
        self.assertEqual(routes, [[cus]])

    def test_zero_demand(self):
        # demand 0 still has to be visited
        inst = Instance()
        cus = inst.add(0)
        inst.link(inst.depot, cus, 7)

        cost, routes = self.check(inst.graph, [0], solve(inst.graph, [0]))

        self.assertEqual(cost, 14)
        self.assertEqual(routes, [[cus]])

    def test_spare_v(self):
        # second vehicle is unused and stays an empty route
        inst = Instance()
        cus = inst.add(1)
        inst.link(inst.depot, cus, 4)

        cost, routes = self.check(inst.graph, [5, 5], solve(inst.graph, [5, 5]))

        self.assertEqual(cost, 8)
        self.assertEqual(routes, [[cus], []])

    def test_no_customer(self):
        inst = Instance()

        self.assertEqual(solve(inst.graph, [4, 4]), (0, [[], []]))

    def test_no_root(self):
        host = graph(1)
        host.nodes.append(graph_node(0, 1))

        with self.assertRaises(ValueError):
            solve(host, [1])

    def test_no_fleet(self):
        inst = Instance()
        cus = inst.add(1)
        inst.link(inst.depot, cus, 1)

        self.assertIsNone(solve(inst.graph, []))

    def test_random_vs_brute_force(self):
        # on small random graphs, sparse and complete, every answer is a valid
        # routing that costs no less than the optimum
        found = 0
        for seed in range(20):
            for num_nodes in range(2, 8):
                for complete in (False, True):
                    random.seed(seed)
                    host = generate_graph(num_nodes=num_nodes, complete=complete)
                    fleet = generate_fleet(host)
                    got = solve(host, fleet)
                    if got is None:
                        continue
                    found += 1
                    cost, _routes = self.check(host, fleet, got)
                    want = brute_force.solve(host, fleet, time_limit=BRUTE_FORCE_TIME_LIMIT)
                    self.assertIsNotNone(want)
                    self.assertLessEqual(want[0], cost + 1e-9)
        self.assertGreater(found, 0)


if __name__ == "__main__":
    unittest.main()
