# Clarke-Wright savings

How `srcs/clarke_wright.py` and the older savings-list version in `srcs/clarke_wright_list.py` work, how the runtime compares with the brute force, and where they stand.

## Current state

- `srcs/clarke_wright.py` makes the same merges as the Clarke-Wright pseudocode in [algorithms.md](algorithms.md), but it finds each merge by scanning instead of sorting a list of savings, so it needs only O(n) extra space. The time goes up to O(n · E).
- `srcs/clarke_wright_list.py` builds and sorts the savings list like the pseudocode. It gives the same routes in O(n² log n) time and O(n²) space, NOT implement in tests.
- `tests/test_clarke_wright.py` has 21 tests, and they pass with the rest of the suite (`python -m unittest discover -s tests -v`).
- `srcs/compare_runtime.py` runs the brute force and the heuristics on the same random graphs; [Runtime compared with the brute force](#runtime-compared-with-the-brute-force) has the results.
- Experiments should use `generate_graph(..., complete=True)`; [Limitations](#limitations).

## Complexity and space

With n customers, m vehicles, E edges, and at most d edges on any node:

| Part | Time | Extra space |
| --- | --- | --- |
| Depot legs | O(n) | O(n) |
| One scan for the next merge | O(E) | O(1) |
| All merges: at most n - 1, each after a scan, each relabelling at most n customers | O(n · E) | O(n) for the routes |
| Assigning routes to vehicles | O(n log n + m log m) | O(n + m) |
| Pricing the routes | O(n · d) | O(1) |

The time is O(n · E): O(n³) on fully connected graphs, and about O(n²) on the generator's sparse graphs.

### Savings-list version

`srcs/clarke_wright_list.py` finds merges differs:

1. Read every edge into a table that keeps the cheapest cost for each pair of nodes.
2. Compute the saving for every pair of customers whose three edges exist, and sort the list from largest to smallest; ties keep node order.
3. Go down the list once and merge each pair that passes the same checks as the scan: different routes, both customers at an end, combined demand fits in the biggest vehicle.
4. Assign and price the routes the same way.

| Part | Time | Extra space |
| --- | --- | --- |
| Cost table | O(E) | O(E) |
| Savings | O(n²) | O(n²) |
| Sort | O(n² log n) | |
| Merges | O(n²): one pass over the savings, plus at most n - 1 merges that each relabel at most n customers | O(n) |

O(n² log n) time and O(n² + E) extra space. Use when speed matters more than memory.

### Measured trade-off

`srcs/clarke_wright_list.py` (savings list) and `srcs/clarke_wright.py` (scan), timed on the same fully connected graphs (5 per size, default fleets), with memory measured as the peak Python allocation while solving:

| Nodes | Savings list: time (ms) | Scan: time (ms) | Savings list: peak memory (KB) | Scan: peak memory (KB) |
| --- | --- | --- | --- | --- |
| 10 | 0.039 | 0.124 | 7.0 | 2.1 |
| 20 | 0.157 | 0.944 | 27.4 | 4.0 |
| 50 | 1.066 | 13.374 | 132.2 | 12.2 |
| 100 | 5.159 | 121.943 | 1037.4 | 25.3 |
| 200 | 22.334 | 936.429 | 5028.9 | 54.5 |

Doubling the graph roughly doubles the scan's memory (linear growth) and multiplies its time by about 8 (cubic growth). The list version's memory grows 4 to 8 times per doubling. At 200 nodes the scan uses about 90 times less memory and is about 40 times slower. Both versions gave identical routes and costs on 3,000 random instances, including sparse graphs, decimal costs and duplicate edges.

## Runtime compared with the brute force

`python -m srcs.compare_runtime` from the repo root (under a minute). It seeds `random` with 581, builds 30 graphs per size with `generate_graph(num_nodes=n, complete=True)` and `generate_fleet(g)` with its defaults, and times every solver on the same graphs.

| Nodes | Brute force (ms) | Clarke-Wright (ms) | Speedup | Clarke-Wright above optimal (avg) | Matched the optimum | No result |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 0.016 | 0.009 | 1.7x | 0.0% | 100% | 0 |
| 4 | 0.084 | 0.018 | 4.7x | 0.0% | 100% | 0 |
| 5 | 0.220 | 0.021 | 10x | 0.0% | 100% | 0 |
| 6 | 1.460 | 0.038 | 39x | 0.6% | 93% | 0 |
| 7 | 10.963 | 0.065 | 168x | 0.3% | 97% | 0 |
| 8 | 254.220 | 0.140 | 1811x | 1.4% | 87% | 0 |

Too big for the brute force, Clarke-Wright alone:

| Nodes | Clarke-Wright (ms) | No result |
| --- | --- | --- |
| 10 | 0.185 | 0 |
| 20 | 1.357 | 0 |
| 50 | 23.861 | 0 |
| 100 | 163.565 | 0 |
| 200 | 990.553 | 0 |

- The brute force went from 0.016 ms to 254 ms between 3 and 8 nodes. Each extra node multiplied its time by 2.6 to 7.5 at first and by about 23 going from 7 to 8. Its time also swings with the fleet: it tries every assignment of customers to vehicles, so instances with 3 vehicles dominate the mean.
- Clarke-Wright stayed under 0.15 ms over the same sizes. On its own, going from 100 to 200 nodes multiplied its time by about 6, a bit under the 8 of full cubic growth, because the scan only covers route ends and there are fewer of them as routes grow.
- On these instances it always found a routing, averaged at most 1.4% above the optimum, and matched it on 87 to 100% of them.

To add another heuristic to the comparison, add its `solve` to `HEURISTICS` in `srcs/compare_runtime.py`. For the savings-list version, import `clarke_wright_list` there and add `"Clarke-Wright (list)": clarke_wright_list.solve`. `BRUTE_FORCE_SIZES` stops at 8 nodes to keep the run short; 9 nodes would add a couple of minutes.

## Limitations

- It is greedy. Taking the biggest saving first can block better pairings; `test_not_optimal` has a case where it costs 37 against an optimum of 30.
- The O(n) space costs time: about a second at 200 nodes on fully connected graphs. If speed matters more than memory, `srcs/clarke_wright_list.py` gives the same routes about 40 times faster there.
- The capacity check only looks at the biggest vehicle, so with many vehicles of different sizes it can end with routes that don't fit the fleet (`test_fleet_mismatch`). In one run with about four customers per vehicle, that happened on 2 of 10 graphs at 50 nodes and 3 of 10 at 200 nodes. It never happened with the generator's default fleets.
- On sparse generator graphs it rarely finds a routing, because routes can only join along existing edges. With 100 instances per size (`random.seed(12345)`), it found one on 48%, 15%, 7% and 0% of instances at 4 to 7 nodes, against 98%, 82%, 73% and 64% for the brute force.

## Tests

`tests/test_clarke_wright.py` checks the merges in savings order, the tie rule, that only route ends join, that routes get flipped to join, the capacity rule, the biggest route going to the biggest vehicle, the greedy and fleet cases above, missing edges, the same edge cases as the brute force tests, and that on small random graphs every answer is a valid routing that never costs less than the brute force optimum.

## Usage

```python
from srcs.clarke_wright import solve
from srcs.generator import generate_fleet, generate_graph

g = generate_graph(num_nodes=8, complete=True)
fleet = generate_fleet(g)
result = solve(g, fleet)  # (cost, routes), or None if no routing was found
```

`srcs.clarke_wright_list.solve` is used the same way and returns the same result.
