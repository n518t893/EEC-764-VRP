"""sweep heuristic tests
"""

import math
import random
import unittest

from srcs import brute_force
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
        n = graph_node(len(self.graph.nodes), dem, input_x_coord=x, input_y_coord=y)
        self.graph.nodes.append(n)
        return n

    def link(self, a, b, cost=None):
        # cost defaults to the distance between the coordinates
        if cost is None:
            cost = math.hypot(a.x_coord - b.x_coord, a.y_coord - b.y_coord)
        e = graph_edge(self._e_id, cost)
        self._e_id += 1
        e.node_1 = a
        e.node_2 = b
        a.edges.append(e)
        b.edges.append(e)
        self.graph.edges.append(e)
        return e

    def link_all(self):
        nodes = self.graph.nodes
        for i, a in enumerate(nodes):
            for b in nodes[i + 1 :]:
                self.link(a, b)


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

    def test_clockwise(self):
        # added out of order; the route still goes east, south, west, north
        inst = Instance()
        n = inst.add(1, 0, 2)
        w = inst.add(1, -2, 0)
        s = inst.add(1, 0, -2)
        e = inst.add(1, 2, 0)
        inst.link_all()

        cost, routes = self.check(inst.graph, [4], solve(inst.graph, [4]))

        self.assertEqual(routes, [[e, s, w, n]])
        self.assertAlmostEqual(cost, 4 + 6 * math.sqrt(2))

    def test_same_angle(self):
        # on one ray the closer customer comes first
        inst = Instance()
        far = inst.add(1, 4, 0)
        near = inst.add(1, 1, 0)
        inst.link_all()

        cost, routes = self.check(inst.graph, [2], solve(inst.graph, [2]))

        self.assertEqual(routes, [[near, far]])
        self.assertAlmostEqual(cost, 8)

    def test_split(self):
        # the third customer does not fit, so it starts the second vehicle
        inst = Instance()
        e = inst.add(2, 2, 0)
        s = inst.add(2, 0, -2)
        w = inst.add(2, -2, 0)
        inst.link_all()

        cost, routes = self.check(inst.graph, [4, 4], solve(inst.graph, [4, 4]))

        self.assertEqual(routes, [[e, s], [w]])

    def test_skip_small(self):
        # the first customer is too big for vehicle 0, which stays empty
        inst = Instance()
        e = inst.add(3, 2, 0)
        s = inst.add(1, 0, -2)
        inst.link_all()

        cost, routes = self.check(inst.graph, [1, 5], solve(inst.graph, [1, 5]))

        self.assertEqual(routes, [[], [e, s]])

    def test_no_reopen(self):
        # vehicle 0 could take s, but the sweep has already moved past it
        inst = Instance()
        inst.add(2, 2, 0)
        inst.add(1, 0, -2)
        inst.link_all()

        self.assertIsNone(solve(inst.graph, [1, 2]))
        self.check(inst.graph, [1, 2], brute_force.solve(inst.graph, [1, 2]))

    def test_angle_not_distance(self):
        # sweep pairs angular neighbours; the optimum pairs far with far and near with near
        inst = Instance()
        a = inst.add(1, 10, -1)
        b = inst.add(1, 1, -1)
        c = inst.add(1, 7, -8)
        d = inst.add(1, 0, -1)
        inst.link_all()

        cost, routes = self.check(inst.graph, [2, 2], solve(inst.graph, [2, 2]))
        best, _routes = self.check(inst.graph, [2, 2], brute_force.solve(inst.graph, [2, 2]))

        self.assertEqual(routes, [[a, b], [c, d]])
        self.assertLess(best, cost)

    def test_over_cap(self):
        inst = Instance()
        inst.add(4, 2, 0)
        inst.link_all()

        self.assertIsNone(solve(inst.graph, [3]))

    def test_missing_edge(self):
        # one vehicle needs the e-s edge; two vehicles only need the depot edges
        inst = Instance()
        e = inst.add(1, 2, 0)
        s = inst.add(1, 0, -2)
        inst.link(inst.depot, e)
        inst.link(inst.depot, s)

        self.assertIsNone(solve(inst.graph, [2]))

        cost, routes = self.check(inst.graph, [1, 1], solve(inst.graph, [1, 1]))

        self.assertEqual(routes, [[e], [s]])
        self.assertAlmostEqual(cost, 8)

    def test_depot_demand(self):
        # depot demand 9 is not a delivery; capacity 1 still serves the customer
        inst = Instance(dep_dem=9)
        cus = inst.add(1, 3, 0)
        inst.link_all()

        cost, routes = self.check(inst.graph, [1], solve(inst.graph, [1]))

        self.assertEqual(routes, [[cus]])
        self.assertAlmostEqual(cost, 6)

    def test_zero_demand(self):
        # demand 0 still has to be visited
        inst = Instance()
        cus = inst.add(0, 0, 3)
        inst.link_all()

        cost, routes = self.check(inst.graph, [0], solve(inst.graph, [0]))

        self.assertEqual(routes, [[cus]])
        self.assertAlmostEqual(cost, 6)

    def test_spare_v(self):
        # second vehicle is unused and stays an empty route
        inst = Instance()
        cus = inst.add(1, 2, 0)
        inst.link_all()

        cost, routes = self.check(inst.graph, [5, 5], solve(inst.graph, [5, 5]))

        self.assertEqual(routes, [[cus], []])
        self.assertAlmostEqual(cost, 4)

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
        inst.add(1, 2, 0)
        inst.link_all()

        self.assertIsNone(solve(inst.graph, []))

    def test_random_vs_brute_force(self):
        # on small random graphs, sparse and complete, every sweep answer is a
        # valid routing that costs no less than the optimum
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
                    want = brute_force.solve(host, fleet)
                    self.assertIsNotNone(want)
                    self.assertLessEqual(want[0], cost + 1e-9)
        self.assertGreater(found, 0)


if __name__ == "__main__":
    unittest.main()
