"""Functionality tests for the pieces in merged so far: the graph model and the generator.
"""

import math
import random
import unittest

from srcs.generator import generate_fleet, generate_graph
from srcs.models import edge_cost, graph, graph_edge, graph_node


def link(host, a, b, cost):
    edge = graph_edge(len(host.edges), cost)
    edge.node_1 = a
    edge.node_2 = b
    a.edges.append(edge)
    b.edges.append(edge)
    host.edges.append(edge)
    return edge


def pair_count(n):
    return n * (n - 1) // 2


class ModelTests(unittest.TestCase):
    def test_node_starts_without_a_point(self):
        node = graph_node(4, 2)

        self.assertEqual(node.id, 4)
        self.assertEqual(node.demand, 2)
        self.assertEqual(node.edges, [])
        self.assertFalse(node.was_visited)
        self.assertIsNone(node.x)
        self.assertIsNone(node.y)
        self.assertIsNone(node.x_coord)
        self.assertIsNone(node.y_coord)

    def test_origin_is_a_real_point(self):
        node = graph_node(0, 1, 0, 0)

        self.assertEqual(node.x, 0)
        self.assertEqual(node.y, 0)
        self.assertEqual(node.x_coord, 0)
        self.assertEqual(node.y_coord, 0)

    def test_branch_names_set_the_same_point(self):
        node = graph_node(1, 1, input_x_coord=0, input_y_coord=4)

        self.assertEqual((node.x, node.y), (0, 4))
        self.assertEqual((node.x_coord, node.y_coord), (0, 4))

    def test_x_y_win_when_both_names_are_passed(self):
        node = graph_node(1, 1, x=3, y=8, input_x_coord=9, input_y_coord=1)

        self.assertEqual((node.x, node.y), (3, 8))

    def test_either_name_updates_the_point(self):
        node = graph_node(1, 1, 2, 3)

        node.x_coord = 5
        node.y = 7

        self.assertEqual((node.x, node.y), (5, 7))
        self.assertEqual((node.x_coord, node.y_coord), (5, 7))

    def test_totals_and_reset(self):
        host = graph(3)
        a = graph_node(0, 4)
        b = graph_node(1, 6)
        host.nodes.extend((a, b))
        host.root = a
        link(host, a, b, 10)
        link(host, a, b, 2.5)
        a.was_visited = True
        b.was_visited = True
        host.edges[0].was_visited = True

        self.assertEqual(host.total_node_demand(), 10)
        self.assertEqual(host.total_edge_cost(), 12.5)

        host.reset_nodes_and_edges()

        self.assertFalse(a.was_visited)
        self.assertFalse(b.was_visited)
        self.assertFalse(any(edge.was_visited for edge in host.edges))

    def test_edge_cost_uses_the_cheapest_undirected_edge(self):
        host = graph(0)
        a = graph_node(0, 1)
        b = graph_node(1, 1)
        c = graph_node(2, 1)
        host.nodes.extend((a, b, c))
        link(host, a, b, 10)
        link(host, a, b, 3)

        self.assertEqual(edge_cost(a, b), 3)
        self.assertEqual(edge_cost(b, a), 3)
        self.assertIsNone(edge_cost(a, c))

    def test_edge_cost_skips_an_edge_that_does_not_touch_the_node(self):
        a = graph_node(0, 1)
        b = graph_node(1, 1)
        other = graph_node(2, 1)
        stray = graph_edge(0, 1)
        stray.node_1 = other
        stray.node_2 = other
        a.edges.append(stray)

        self.assertIsNone(edge_cost(a, b))


class GeneratorTests(unittest.TestCase):
    def test_negative_node_count_returns_none(self):
        self.assertIsNone(generate_graph(num_nodes=-1))

    def test_empty_graph(self):
        host = generate_graph(num_nodes=0, has_root=True)

        self.assertEqual(host.nodes, [])
        self.assertEqual(host.edges, [])
        self.assertIsNone(host.root)

    def test_single_node_has_no_edges_or_coordinates(self):
        random.seed(1)
        host = generate_graph(
            num_nodes=1,
            average_node_demand=4,
            node_demand_range=2,
            has_root=True,
        )

        self.assertEqual(len(host.nodes), 1)
        self.assertEqual(host.edges, [])
        self.assertIs(host.root, host.nodes[0])
        self.assertIsNone(host.root.x)
        self.assertIsNone(host.root.y)
        self.assertGreaterEqual(host.root.demand, 3)
        self.assertLessEqual(host.root.demand, 5)

    def test_root_can_be_left_unset(self):
        host = generate_graph(num_nodes=1, has_root=False)

        self.assertEqual(len(host.nodes), 1)
        self.assertIsNone(host.root)

    def test_sparse_graph_uses_random_costs_and_no_coordinates(self):
        random.seed(2)
        host = generate_graph(
            num_nodes=6,
            average_edge_cost=10,
            edge_cost_range=4,
            max_extra_edges_per_node=0,
            average_node_demand=4,
            node_demand_range=2,
            has_root=True,
            complete=False,
            euclidean=False,
        )

        self.assertEqual(len(host.nodes), 6)
        self.assertLess(len(host.edges), pair_count(6))
        self.assertIn(host.root, host.nodes)
        for node in host.nodes:
            self.assertIsNone(node.x)
            self.assertIsNone(node.y)
            self.assertGreaterEqual(node.demand, 3)
            self.assertLessEqual(node.demand, 5)
        for edge in host.edges:
            self.assertGreaterEqual(edge.cost, 8)
            self.assertLessEqual(edge.cost, 12)
            self.assertIn(edge, edge.node_1.edges)
            self.assertIn(edge, edge.node_2.edges)
            self.assertIn(edge.node_1, host.nodes)
            self.assertIn(edge.node_2, host.nodes)
            self.assertIsNot(edge.node_1, edge.node_2)

    def test_complete_graph_links_every_pair_with_random_costs(self):
        random.seed(3)
        host = generate_graph(
            num_nodes=6,
            average_edge_cost=10,
            edge_cost_range=4,
            has_root=True,
            complete=True,
            euclidean=False,
        )

        self.assertEqual(len(host.edges), pair_count(6))
        self.assertIsNone(host.nodes[0].x)
        for i, left in enumerate(host.nodes):
            for right in host.nodes[i + 1 :]:
                cost = edge_cost(left, right)
                self.assertIsNotNone(cost)
                self.assertGreaterEqual(cost, 8)
                self.assertLessEqual(cost, 12)

    def test_euclidean_graph_is_complete_and_priced_by_distance(self):
        random.seed(4)
        host = generate_graph(
            num_nodes=5,
            average_node_demand=4,
            node_demand_range=2,
            has_root=True,
            euclidean=True,
            complete=False,
            width=10,
            height=20,
        )

        self.assertEqual(len(host.nodes), 5)
        self.assertEqual(len(host.edges), pair_count(5))
        self.assertEqual(host.root.demand, 0)
        self.assertEqual(sum(node.demand == 0 for node in host.nodes), 1)
        for node in host.nodes:
            self.assertGreaterEqual(node.x, 0)
            self.assertLessEqual(node.x, 10)
            self.assertGreaterEqual(node.y, 0)
            self.assertLessEqual(node.y, 20)
        for edge in host.edges:
            distance = math.hypot(
                edge.node_1.x - edge.node_2.x,
                edge.node_1.y - edge.node_2.y,
            )
            self.assertAlmostEqual(edge.cost, distance)

    def test_euclidean_without_a_root_keeps_every_demand(self):
        random.seed(5)
        host = generate_graph(
            num_nodes=3,
            average_node_demand=4,
            node_demand_range=2,
            has_root=False,
            euclidean=True,
        )

        self.assertIsNone(host.root)
        self.assertEqual(len(host.edges), pair_count(3))
        self.assertTrue(all(node.demand > 0 for node in host.nodes))
        self.assertTrue(all(node.x is not None and node.y is not None for node in host.nodes))

    def test_fleet_covers_the_scaled_demand(self):
        host = graph(0)
        host.nodes.append(graph_node(0, 10))
        random.seed(6)

        fleet = generate_fleet(
            host,
            average_fleet_size=3,
            fleet_size_range=0,
            fleet_capacity_average_multiplier=2,
            fleet_capacity_multiplier_range=0,
        )

        self.assertEqual(len(fleet), 3)
        self.assertTrue(all(capacity >= 0 for capacity in fleet))
        self.assertEqual(sum(fleet), int(10 * 2))

    def test_fleet_multiplier_stays_at_least_one_and_a_half(self):
        host = graph(0)
        host.nodes.append(graph_node(0, 10))
        random.seed(7)

        fleet = generate_fleet(
            host,
            average_fleet_size=1,
            fleet_size_range=0,
            fleet_capacity_average_multiplier=1,
            fleet_capacity_multiplier_range=0,
        )

        self.assertEqual(fleet, [int(10 * 1.5)])

    def test_fleet_size_stays_at_least_one(self):
        host = graph(0)
        host.nodes.append(graph_node(0, 0))

        fleet = generate_fleet(
            host,
            average_fleet_size=0,
            fleet_size_range=0,
            fleet_capacity_average_multiplier=1.5,
            fleet_capacity_multiplier_range=0,
        )

        self.assertEqual(fleet, [0])


if __name__ == "__main__":
    unittest.main()
