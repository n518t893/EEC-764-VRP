"""Branch-and-bound tests.

The contract tests run now. The finalized tests are the ones for a finished
search: they skip while solve still returns None for a graph it should route.
A finished branch-and-bound result has to match brute force.
"""

import random
import unittest

from srcs import brute_force
from srcs.branch_and_bound import (
    blank,
    check_time,
    close,
    cannot_win,
    copy_routes,
    deadline_at,
    euclidean_bound,
    fits,
    keep,
    nearer_first,
    place,
    solve,
)
from srcs.generator import generate_fleet, generate_graph
from srcs.models import edge_cost, graph, graph_edge, graph_node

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


def exact(graph, fleet):
    return brute_force.solve(graph, fleet, time_limit=BRUTE_FORCE_TIME_LIMIT)


def search_is_ready():
    inst = Instance()
    cus = inst.add(1)
    inst.link(inst.depot, cus, 6)
    return solve(inst.graph, [5]) is not None


class BranchAndBoundLeafTests(unittest.TestCase):
    def test_place_appends_without_touching_the_old_route(self):
        inst = Instance()
        cus = inst.add(2)
        inst.link(inst.depot, cus, 4)
        routes, loads = blank([5])

        got = place(routes, loads, inst.depot, 0, 0, cus, 5)

        self.assertEqual(got[0], [[cus]])
        self.assertEqual(got[1], [2])
        self.assertIs(got[2], cus)
        self.assertEqual(got[3], 4)
        self.assertEqual(routes, [[]])
        self.assertEqual(loads, [0])

    def test_place_rejects_capacity_and_a_missing_edge(self):
        inst = Instance()
        heavy = inst.add(4)
        other = inst.add(1)
        inst.link(inst.depot, heavy, 2)
        routes, loads = blank([3])

        self.assertIsNone(place(routes, loads, inst.depot, 0, 0, heavy, 3))
        self.assertIsNone(place(routes, loads, inst.depot, 0, 0, other, 3))
        self.assertFalse(fits(2, 2, 3))
        self.assertTrue(fits(2, 1, 3))

    def test_close_empty_is_free_and_used_pays_the_return(self):
        inst = Instance()
        cus = inst.add(1)
        inst.link(inst.depot, cus, 6)
        routes, _loads = blank([5])

        self.assertEqual(close(routes, inst.depot, 3, 0, inst.depot), (3, 1, inst.depot))

        placed = place(routes, _loads, inst.depot, 0, 0, cus, 5)
        self.assertEqual(close(placed[0], placed[2], placed[3], 0, inst.depot), (12, 1, inst.depot))

    def test_close_used_without_a_return_is_impossible(self):
        inst = Instance()
        cus = inst.add(1)
        routes = [[cus]]

        self.assertIsNone(close(routes, cus, 4, 0, inst.depot))

    def test_cost_bound_and_incumbent(self):
        inst = Instance()
        cus = inst.add(1)
        routes = [[cus]]

        self.assertTrue(cannot_win(10, 10))
        self.assertFalse(cannot_win(9, 10))
        self.assertIsNone(keep(routes, 10, 10))
        saved = keep(routes, 9, 10)
        self.assertEqual(saved, (9, [[cus]]))
        saved[1][0].append(inst.depot)
        self.assertEqual(routes, [[cus]])
        self.assertEqual(copy_routes(routes), [[cus]])

    def test_euclidean_bound_adds_the_straight_return(self):
        inst = Instance()
        cus = inst.add(1)
        inst.link(inst.depot, cus, 6)

        self.assertEqual(euclidean_bound(4, cus, inst.depot), 10)
        self.assertEqual(euclidean_bound(4, inst.depot, inst.depot), 4)
        self.assertIsNone(euclidean_bound(4, cus, inst.add(0)))

    def test_nearer_customer_comes_first(self):
        inst = Instance()
        far = inst.add(1)
        near = inst.add(1)
        tied = inst.add(1)
        missing = inst.add(1)
        inst.link(inst.depot, far, 10)
        inst.link(inst.depot, near, 1)
        inst.link(inst.depot, tied, 10)

        self.assertEqual(nearer_first(inst.depot, [far, near, tied, missing]), [near, far, tied, missing])

    def test_time_limit(self):
        self.assertIsNone(deadline_at(None))
        check_time(None)
        with self.assertRaises(TimeoutError):
            check_time(deadline_at(0))


class BranchAndBoundTests(unittest.TestCase):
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


class BranchAndBoundFinalTests(unittest.TestCase):
    def setUp(self):
        if not search_is_ready():
            self.skipTest("branch and bound search is still TODO")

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
        self.assertEqual(exact(inst.graph, [5])[0], cost)

    def test_matches_exact_on_a_cycle(self):
        inst = Instance()
        a = inst.add(1)
        b = inst.add(1)
        c = inst.add(1)
        inst.link(inst.depot, a, 1)
        inst.link(inst.depot, b, 100)
        inst.link(inst.depot, c, 1)
        inst.link(a, b, 1)
        inst.link(b, c, 1)
        inst.link(a, c, 100)

        cost, routes = self.check(inst, [3], solve(inst.graph, [3]))
        best = exact(inst.graph, [3])

        self.assertEqual(cost, best[0])
        self.assertEqual(cost, 4)
        self.assertIn(routes[0], ([a, b, c], [c, b, a]))

    def test_random_matches_exact(self):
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
                want = exact(host, fleet)
                if want is None:
                    self.assertIsNone(got)
                    continue
                inst = Instance()
                inst.graph = host
                inst.depot = host.root
                cost, _routes = self.check(inst, fleet, got)
                self.assertAlmostEqual(cost, want[0])


if __name__ == "__main__":
    unittest.main()
