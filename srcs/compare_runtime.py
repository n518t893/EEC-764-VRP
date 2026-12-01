"""Compare the brute force runtime with the runtime of clerk-wright.
    python -m srcs.compare_runtime

The second table times the heuristics alone on bigger random complete graphs.
"""

import random
import statistics
import time

from srcs import brute_force, clarke_wright, sweep
from srcs.generator import generate_fleet, generate_graph


HEURISTICS = {
    "Clarke-Wright": clarke_wright.solve,
    "Sweep": sweep.solve,
}

SEED = 581
TRIALS = 30  # random instances per size
BRUTE_FORCE_SIZES = range(
    3, 9
)  # node counts, depot included; the brute force slows down fast past 8
HEURISTIC_SIZES = (10, 20, 50, 100, 200)


def timed(solve, host, fleet):
    start = time.perf_counter()
    result = solve(host, fleet)
    return result, (time.perf_counter() - start) * 1000


def instances(num_nodes):
    for _ in range(TRIALS):
        host = generate_graph(num_nodes=num_nodes, euclidean=True)
        yield host, generate_fleet(host)


def times(x):
    return f"{x:.1f}x" if x < 10 else f"{x:.0f}x"


def against_brute_force():
    print(f"Brute force vs heuristics on {TRIALS} random complete graphs per size")
    print("(mean ms per instance; nodes include the depot)")
    header = f"{'nodes':>5} | {'brute force ms':>14}"
    for name in HEURISTICS:
        header += f" | {name + ' ms':>17} {'speedup':>8} {'above optimal':>13} {'matched optimum':>15} {'no result':>9}"
    print(header)
    for num_nodes in BRUTE_FORCE_SIZES:
        bf_ms = []
        stats = {
            name: {"ms": [], "gaps": [], "solved": 0, "optimal": 0, "none": 0}
            for name in HEURISTICS
        }
        skipped = 0
        for host, fleet in instances(num_nodes):
            want, ms = timed(brute_force.solve, host, fleet)
            if want is None:
                skipped += 1
                continue
            bf_ms.append(ms)
            for name, solve in HEURISTICS.items():
                got, ms = timed(solve, host, fleet)
                s = stats[name]
                s["ms"].append(ms)
                if got is None:
                    s["none"] += 1
                    continue
                s["solved"] += 1
                s["optimal"] += got[0] <= want[0] + 1e-9
                if want[0] > 0:
                    s["gaps"].append(got[0] / want[0] - 1)
        bf = statistics.mean(bf_ms)
        row = f"{num_nodes:>5} | {bf:>14.3f}"
        for s in stats.values():
            h = statistics.mean(s["ms"])
            gap = f"{100 * statistics.mean(s['gaps']):.1f}%" if s["gaps"] else "-"
            opt = f"{100 * s['optimal'] / s['solved']:.0f}%" if s["solved"] else "-"
            row += (
                f" | {h:>17.3f} {times(bf / h):>8} {gap:>13} {opt:>15} {s['none']:>9}"
            )
        if skipped:
            row += f"   ({skipped} with no feasible routing skipped)"
        print(row)


def heuristics_alone():
    print(f"Heuristics alone on bigger random complete graphs, {TRIALS} per size")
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


def main():
    random.seed(SEED)
    against_brute_force()
    print()
    heuristics_alone()


if __name__ == "__main__":
    main()
