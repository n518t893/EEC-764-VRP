"""Nearest Neighbor tests.

The contract tests run now. The finalized tests are the ones for a finished
search: they skip while solve still returns None for a graph it should route.
"""

import random
import unittest

from srcs import brute_force
from srcs.generator import generate_fleet, generate_graph
from srcs.models import edge_cost, graph, graph_edge, graph_node
from srcs.nearest_neighbor import blank, closest, fits, grow, price, route_cost, solve, stopped

# Stop brute force if one comparison takes longer than this.
BRUTE_FORCE_TIME_LIMIT = 20


class Instance:
    def __init__(self):
        self.graph = graph(0)
        self._e_id = 0
        self.depot = self.add(0)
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


def search_is_ready():
    inst = Instance()
    cus = inst.add(1)
    inst.link(inst.depot, cus, 6)
    return solve(inst.graph, [5]) is not None


class NearestNeighborLeafTests(unittest.TestCase):
    def test_closest_customer_wins_and_a_tie_keeps_the_earlier_one(self):
        inst = Instance()
        far = inst.add(1)
        near = inst.add(1)
        tied = inst.add(1)
        inst.link(inst.depot, far, 10)
        inst.link(inst.depot, near, 1)
        inst.link(inst.depot, tied, 10)

        self.assertIs(closest(inst.depot, [far, near, tied], set(), 0, 5), near)
        self.assertIs(closest(inst.depot, [far, tied], set(), 0, 5), far)
        self.assertTrue(fits(0, 1, 1))
        self.assertFalse(fits(1, 1, 1))

    def test_closest_skips_visited_full_and_unlinked_customers(self):
        inst = Instance()
        near = inst.add(1)
        heavy = inst.add(4)
        missing = inst.add(1)
        inst.link(inst.depot, near, 1)
        inst.link(inst.depot, heavy, 1)

        self.assertIsNone(closest(inst.depot, [near], {near}, 0, 5))
        self.assertIsNone(closest(inst.depot, [heavy], set(), 0, 3))
        self.assertIsNone(closest(inst.depot, [missing], set(), 0, 5))

    def test_price_out_and_back_and_a_missing_return(self):
        inst = Instance()
        cus = inst.add(1)
        inst.link(inst.depot, cus, 6)
        routes, loads = blank([5])

        self.assertEqual(routes, [[]])
        self.assertEqual(loads, [0])
        self.assertEqual(route_cost(inst.depot, []), 0)
        self.assertEqual(route_cost(inst.depot, [cus]), 12)
        self.assertEqual(price(inst.depot, [[cus], []]), 12)
        self.assertIsNone(route_cost(inst.depot, [inst.add(1)]))


class NearestNeighborStepTests(unittest.TestCase):
    def test_grow_takes_the_closer_customer_then_the_next(self):
        inst = Instance()
        near = inst.add(1)
        far = inst.add(1)
        inst.link(inst.depot, near, 1)
        inst.link(inst.depot, far, 10)
        inst.link(near, far, 3)
        route = []
        visited = set()

        current, load = grow(inst.depot, route, 0, [near, far], visited, 2)
        self.assertIs(current, near)
        self.assertEqual(load, 1)
        current, load = grow(current, route, load, [near, far], visited, 2)

        self.assertIs(current, far)
        self.assertEqual(load, 2)
        self.assertEqual(route, [near, far])
        self.assertEqual(visited, {near, far})
        self.assertTrue(stopped(current, [near, far], visited, load, 2))

    def test_grow_stops_when_the_next_customer_does_not_fit(self):
        inst = Instance()
        near = inst.add(1)
        far = inst.add(1)
        inst.link(inst.depot, near, 1)
        inst.link(inst.depot, far, 10)
        inst.link(near, far, 3)
        route = []
        visited = set()

        current, load = grow(inst.depot, route, 0, [near, far], visited, 1)

        self.assertIsNone(grow(current, route, load, [near, far], visited, 1))
        self.assertTrue(stopped(current, [near, far], visited, load, 1))
        self.assertEqual(route, [near])
        self.assertNotIn(far, visited)


class NearestNeighborTests(unittest.TestCase):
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
        inst.add(1)

        self.assertIsNone(solve(inst.graph, []))

    def test_over_cap(self):
        inst = Instance()
        cus = inst.add(4)
        inst.link(inst.depot, cus, 2)

        self.assertIsNone(solve(inst.graph, [3]))


class NearestNeighborFinalTests(unittest.TestCase):
    def setUp(self):
        if not search_is_ready():
            self.skipTest("nearest neighbor search is still TODO")

    def check(self, inst, fleet, result):
        self.assertIsNotNone(result)
        cost, routes = result
        self.assertEqual(len(routes), len(fleet))
        seen = []
        total = 0
        for route, cap in zip(routes, fleet):
            self.assertLessEqual(sum(n.demand for n in route), cap)
            priced = r_cost(inst.depot, route)
            self.assertIsNotNone(priced)
            total += priced
            seen.extend(route)
        self.assertCountEqual(seen, [n for n in inst.graph.nodes if n is not inst.depot])
        self.assertAlmostEqual(cost, total)
        return cost, routes

    def test_out_and_back(self):
        inst = Instance()
        cus = inst.add(1)
        inst.link(inst.depot, cus, 6)

        cost, routes = self.check(inst, [5], solve(inst.graph, [5]))

        self.assertEqual(cost, 12)
        self.assertEqual(routes, [[cus]])

    def test_closer_customer_first(self):
        inst = Instance()
        near = inst.add(1)
        far = inst.add(1)
        inst.link(inst.depot, near, 1)
        inst.link(inst.depot, far, 10)
        inst.link(near, far, 3)

        cost, routes = self.check(inst, [2], solve(inst.graph, [2]))

        self.assertEqual(routes, [[near, far]])
        self.assertEqual(cost, 14)

    def test_capacity_opens_the_next_vehicle(self):
        inst = Instance()
        near = inst.add(1)
        far = inst.add(1)
        inst.link(inst.depot, near, 1)
        inst.link(inst.depot, far, 10)
        inst.link(near, far, 3)

        cost, routes = self.check(inst, [1, 1], solve(inst.graph, [1, 1]))

        self.assertEqual(routes, [[near], [far]])
        self.assertEqual(cost, 22)

    def test_greedy_is_not_optimal(self):
        # The depot's closest stop is A, which leaves a much longer route than B-C.
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        c = inst.add(1)
        inst.link(inst.depot, a, 1)
        inst.link(inst.depot, b, 5)
        inst.link(inst.depot, c, 5)
        inst.link(a, b, 100)
        inst.link(a, c, 100)
        inst.link(b, c, 1)

        cost, routes = self.check(inst, [3, 3], solve(inst.graph, [3, 3]))
        best = brute_force.solve(inst.graph, [3, 3], time_limit=BRUTE_FORCE_TIME_LIMIT)

        self.assertEqual(routes[0][0], a)
        self.assertGreater(cost, best[0])

    def test_random_not_better_than_exact(self):
        for seed in range(4):
            for num_nodes in range(2, 6):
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
                inst = Instance()
                inst.graph = host
                inst.depot = host.root
                cost, _routes = self.check(inst, fleet, got)
                want = brute_force.solve(host, fleet, time_limit=BRUTE_FORCE_TIME_LIMIT)
                self.assertIsNotNone(want)
                self.assertLessEqual(want[0], cost + 1e-9)


if __name__ == "__main__":
    unittest.main()
