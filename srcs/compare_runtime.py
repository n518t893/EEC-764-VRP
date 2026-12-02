"""Compare solver runtimes on the same random Euclidean graphs.

    python -m srcs.compare_runtime
    python -m srcs.compare_runtime --branch-and-bound-size

Brute force is the optimal baseline through 10 nodes. Branch and bound is the
optimal baseline from there through 16. Larger graphs time the heuristics only.
--branch-and-bound-size grows the graphs until branch and bound takes about
BRANCH_AND_BOUND_TIME_TARGET seconds, which shows a size to test it at.
"""

import sys
import random
import statistics
import time

from srcs import branch_and_bound, brute_force, clarke_wright, nearest_neighbor, sweep
from srcs.generator import generate_fleet, generate_graph


# Exact solvers. Each value is solve(graph, fleet) -> (cost, routes) or None.
EXACT = {
    "brute force": brute_force.solve,
    "branch and bound": branch_and_bound.solve,
}

# Heuristics. Each value is solve(graph, fleet) -> (cost, routes) or None.
HEURISTICS = {
    "Nearest Neighbor": nearest_neighbor.solve,
    "Clarke-Wright": clarke_wright.solve,
    "Sweep": sweep.solve,
}

SEED = 581
TRIALS = 30  # random instances per size
# Brute force: 9 nodes averaged 0.9s and 10 nodes averaged 12-16s.
# Branch and bound stayed within 15s through 16 nodes; one 17-node trial did not.
# 20s is the cutoff: an exact solve that reaches it is dropped.
EXACT_TIME_LIMIT = 20
BRUTE_FORCE_SIZES = (8, 9, 10)
BRANCH_AND_BOUND_COMPARE_SIZES = (12, 14, 16)
HEURISTIC_SIZES = (20, 50, 100, 200)

# python -m srcs.compare_runtime --branch-and-bound-size
FIND_BRANCH_AND_BOUND_SIZE = False
BRANCH_AND_BOUND_TIME_TARGET = 15  # seconds; 16 nodes was the last size under this
BRANCH_AND_BOUND_SIZES = range(10, 22)  # node counts, depot included
BRANCH_AND_BOUND_TRIALS = 3

# Euclidean box, so every pair has a coordinate distance and a route can be priced.
# Demand stays in the generator's small band. Two vehicles at 1.5x demand is enough
# to cover the customers without the fleet size that blew up the search.
GRAPH = {
    "euclidean": True,
    "width": 100,
    "height": 100,
    "has_root": True,
    "average_node_demand": 3,
    "node_demand_range": 2,
}
FLEET = {
    "average_fleet_size": 2,
    "fleet_size_range": 0,
    "fleet_capacity_average_multiplier": 1.5,
    "fleet_capacity_multiplier_range": 0,
}


def timed(solve, host, fleet, time_limit=None):
    start = time.perf_counter()
    try:
        if time_limit is None:
            result = solve(host, fleet)
        else:
            result = solve(host, fleet, time_limit=time_limit)
    except TimeoutError:
        return None, (time.perf_counter() - start) * 1000
    return result, (time.perf_counter() - start) * 1000


def instances(num_nodes):
    for _ in range(TRIALS):
        host = generate_graph(num_nodes=num_nodes, **GRAPH)
        yield host, generate_fleet(host, **FLEET)


def times(x):
    return f"{x:.1f}x" if x < 10 else f"{x:.0f}x"


def compared():
    # On brute-force sizes, branch and bound is another exact solver in the table.
    others = {name: fn for name, fn in EXACT.items() if name != "brute force"}
    others.update(HEURISTICS)
    return others


def score_against(baseline_name, sizes, solvers):
    baseline = EXACT[baseline_name]
    print(f"{baseline_name} vs the other solvers on {TRIALS} random Euclidean graphs per size")
    print("(mean ms per instance; nodes include the depot)")
    header = f"{'nodes':>5} | {baseline_name + ' ms':>18}"
    for name in solvers:
        header += f" | {name + ' ms':>17} {'speedup':>8} {'above optimal':>13} {'matched optimum':>15} {'no result':>9}"
    print(header)
    for num_nodes in sizes:
        base_ms = []
        stats = {
            name: {"ms": [], "gaps": [], "solved": 0, "optimal": 0, "none": 0}
            for name in solvers
        }
        skipped = 0
        for host, fleet in instances(num_nodes):
            want, ms = timed(baseline, host, fleet, EXACT_TIME_LIMIT)
            if want is None:
                skipped += 1
                continue
            base_ms.append(ms)
            for name, solve in solvers.items():
                limit = EXACT_TIME_LIMIT if name in EXACT else None
                got, ms = timed(solve, host, fleet, limit)
                s = stats[name]
                s["ms"].append(ms)
                if got is None:
                    s["none"] += 1
                    continue
                s["solved"] += 1
                s["optimal"] += got[0] <= want[0] + 1e-9
                if want[0] > 0:
                    s["gaps"].append(got[0] / want[0] - 1)
        if not base_ms:
            print(f"{num_nodes:>5} | no {baseline_name} result within {EXACT_TIME_LIMIT:g}s")
            continue
        base = statistics.mean(base_ms)
        row = f"{num_nodes:>5} | {base:>18.3f}"
        for s in stats.values():
            h = statistics.mean(s["ms"]) if s["ms"] else 0
            gap = f"{100 * statistics.mean(s['gaps']):.1f}%" if s["gaps"] else "-"
            opt = f"{100 * s['optimal'] / s['solved']:.0f}%" if s["solved"] else "-"
            row += (
                f" | {h:>17.3f} {times(base / h) if h else '-':>8} {gap:>13} {opt:>15} {s['none']:>9}"
            )
        if skipped:
            row += f"   ({skipped} with no feasible routing skipped)"
        print(row)


def heuristics_alone():
    if not HEURISTICS:
        print("No heuristics are wired in yet.")
        return
    print(f"Heuristics alone on bigger random Euclidean graphs, {TRIALS} per size")
    print("(mean ms per instance)")
    print(
        f"{'nodes':>5}"
        + "".join(f" | {name + ' ms':>17} {'no result':>9}" for name in HEURISTICS)
    )
    for num_nodes in HEURISTIC_SIZES:
        stats = {name: {"ms": [], "none": 0} for name in HEURISTICS}
        for host, fleet in instances(num_nodes):
            for name, solve in HEURISTICS.items():
                got, ms = timed(solve, host, fleet)
                stats[name]["ms"].append(ms)
                stats[name]["none"] += got is None
        print(
            f"{num_nodes:>5}"
            + "".join(
                f" | {statistics.mean(s['ms']):>17.3f} {s['none']:>9}"
                for s in stats.values()
            )
        )


def branch_and_bound_size():
    print(
        "Branch and bound size probe: "
        f"stop near {BRANCH_AND_BOUND_TIME_TARGET:g}s, "
        f"{BRANCH_AND_BOUND_TRIALS} trials per size"
    )
    print(
        "Graphs: Euclidean "
        f"{GRAPH['width']}x{GRAPH['height']}, "
        f"demand {GRAPH['average_node_demand']} ± {GRAPH['node_demand_range'] / 2:g}"
    )
    print(
        "Fleet: "
        f"{FLEET['average_fleet_size']} vehicles, "
        f"capacity {FLEET['fleet_capacity_average_multiplier']}x total demand"
    )
    reached = None
    for num_nodes in BRANCH_AND_BOUND_SIZES:
        samples = []
        hit = False
        for trial in range(BRANCH_AND_BOUND_TRIALS):
            host = generate_graph(num_nodes=num_nodes, **GRAPH)
            fleet = generate_fleet(host, **FLEET)
            result, ms = timed(
                branch_and_bound.solve,
                host,
                fleet,
                BRANCH_AND_BOUND_TIME_TARGET,
            )
            seconds = ms / 1000
            samples.append(seconds)
            print(
                f"nodes {num_nodes} trial {trial} {seconds:.3f}s "
                f"result {'yes' if result is not None else 'no'}",
                flush=True,
            )
            if seconds >= BRANCH_AND_BOUND_TIME_TARGET:
                hit = True
                break
        mean = statistics.mean(samples)
        print(f"nodes {num_nodes} mean {mean:.3f}s", flush=True)
        if hit or mean >= BRANCH_AND_BOUND_TIME_TARGET:
            reached = num_nodes
            break
    if reached is None:
        print(
            f"No size through {BRANCH_AND_BOUND_SIZES[-1]} nodes "
            f"reached {BRANCH_AND_BOUND_TIME_TARGET:g}s."
        )
        return
    print(
        f"Branch and bound reaches about {BRANCH_AND_BOUND_TIME_TARGET:g}s "
        f"at {reached} nodes."
    )


def main():
    if FIND_BRANCH_AND_BOUND_SIZE or "--branch-and-bound-size" in sys.argv[1:]:
        random.seed(SEED)
        branch_and_bound_size()
        return
    random.seed(SEED)
    print(
        "Graphs: Euclidean "
        f"{GRAPH['width']}x{GRAPH['height']}, "
        f"demand {GRAPH['average_node_demand']} ± {GRAPH['node_demand_range'] / 2:g}"
    )
    print(
        "Fleet: "
        f"{FLEET['average_fleet_size']} vehicles, "
        f"capacity {FLEET['fleet_capacity_average_multiplier']}x total demand"
    )
    print(
        "Sizes: brute force "
        + ", ".join(str(n) for n in BRUTE_FORCE_SIZES)
        + "; branch and bound "
        + ", ".join(str(n) for n in BRANCH_AND_BOUND_COMPARE_SIZES)
        + "; heuristics "
        + ", ".join(str(n) for n in HEURISTIC_SIZES)
    )
    print()
    score_against("brute force", BRUTE_FORCE_SIZES, compared())
    print()
    score_against("branch and bound", BRANCH_AND_BOUND_COMPARE_SIZES, HEURISTICS)
    print()
    heuristics_alone()


if __name__ == "__main__":
    main()
