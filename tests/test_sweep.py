"""sweep tests
"""

import random
import unittest

from srcs import brute_force

BRUTE_FORCE_TIME_LIMIT = 20
from srcs.generator import generate_fleet, generate_graph
from srcs.models import edge_cost, graph, graph_edge, graph_node
from srcs.sweep import solve


class Instance:
    def __init__(self, dep_dem=0):
        self.graph = graph(0)
        self._e_id = 0
        self.depot = self.add(dep_dem, 0, 0)
        self.graph.root = self.depot

    def add(self, dem, x, y):
        n = graph_node(len(self.graph.nodes), dem, x, y)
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


def r_cost(depot, route):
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


class SweepTests(unittest.TestCase):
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

    def test_angle_order_one_vehicle(self):
        # atan2 order is east, then north. Both fit on the one vehicle.
        inst = Instance()
        east = inst.add(1, 2, 0)
        north = inst.add(1, 0, 3)
        inst.link(inst.depot, east, 2)
        inst.link(inst.depot, north, 3)
        inst.link(east, north, 4)

        cost, routes = self.check(inst.graph, [2], solve(inst.graph, [2]))

        self.assertEqual(routes, [[east, north]])
        self.assertEqual(cost, 2 + 4 + 3)

    def test_capacity_opens_the_next_vehicle(self):
        inst = Instance()
        east = inst.add(1, 2, 0)
        north = inst.add(1, 0, 3)
        inst.link(inst.depot, east, 2)
        inst.link(inst.depot, north, 3)
        inst.link(east, north, 4)

        cost, routes = self.check(inst.graph, [1, 1], solve(inst.graph, [1, 1]))

        self.assertEqual(routes, [[east], [north]])
        self.assertEqual(cost, 4 + 6)

    def test_does_not_return_to_a_skipped_vehicle(self):
        # demand 5 skips the first vehicle; the later demand 1 stays on the second
        inst = Instance()
        east = inst.add(5, 2, 0)
        north = inst.add(1, 0, 3)
        inst.link(inst.depot, east, 1)
        inst.link(inst.depot, north, 1)
        inst.link(east, north, 1)

        cost, routes = self.check(inst.graph, [1, 10], solve(inst.graph, [1, 10]))

        self.assertEqual(routes, [[], [east, north]])
        self.assertEqual(cost, 1 + 1 + 1)

    def test_over_cap(self):
        inst = Instance()
        cus = inst.add(4, 1, 0)
        inst.link(inst.depot, cus, 2)

        self.assertIsNone(solve(inst.graph, [3]))

    def test_missing_coordinates(self):
        inst = Instance()
        cus = inst.add(1, None, None)
        inst.link(inst.depot, cus, 2)

        self.assertIsNone(solve(inst.graph, [5]))

    def test_missing_edge(self):
        inst = Instance()
        east = inst.add(1, 1, 0)
        north = inst.add(1, 0, 1)
        inst.link(inst.depot, east, 1)
        inst.link(inst.depot, north, 1)

        self.assertIsNone(solve(inst.graph, [2]))

    def test_no_customer(self):
        inst = Instance()

        self.assertEqual(solve(inst.graph, [4, 4]), (0, [[], []]))

    def test_no_root(self):
        host = graph(1)
        host.nodes.append(graph_node(0, 1, 1, 1))

        with self.assertRaises(ValueError):
            solve(host, [1])

    def test_no_fleet(self):
        inst = Instance()
        cus = inst.add(1, 1, 0)
        inst.link(inst.depot, cus, 1)

        self.assertIsNone(solve(inst.graph, []))

    def test_random_vs_brute_force(self):
        found = 0
        for seed in range(8):
            for num_nodes in range(2, 7):
                random.seed(seed)
                host = generate_graph(
                    num_nodes=num_nodes,
                    euclidean=True,
                    average_node_demand=3,
                    node_demand_range=2,
                )
                fleet = generate_fleet(
                    host,
                    average_fleet_size=2,
                    fleet_size_range=0,
                    fleet_capacity_average_multiplier=1.5,
                    fleet_capacity_multiplier_range=0,
                )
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
