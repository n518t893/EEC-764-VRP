"""Draw one Euclidean graph and the route each solver picks.

    python -m srcs.visualize

Opens a window on a random Euclidean graph. Vehicle count and total
capacity are settings. The seed only splits that capacity across the
vehicles. Branch and bound stops at 20 seconds. Brute force does too unless that
cap is turned off, and it is not run above 10 nodes. A brute force run
that hits the cap is left off the time chart and is not used as a cost
comparison. Each line is labeled with its real length. Spreading the
nodes is only a drawing aid. Partial links keeps two paths
through every node. Extra links, as a percent, adds further short
links, and adds none at 0. Shape and arrow size changes only those
marks on the graph. Show paths by default applies only after a run.
Off hides every path at the start. On lets each solver box decide,
without changing those boxes.
"""

import math
import random
import threading
import time
import tkinter as tk

from srcs import branch_and_bound, brute_force, clarke_wright, nearest_neighbor, sweep
from srcs.compare_runtime import EXACT_TIME_LIMIT, GRAPH
from srcs.generator import generate_graph

SOLVERS = (
    ("Brute force", brute_force.solve, True),
    ("Branch and bound", branch_and_bound.solve, True),
    ("Nearest Neighbor", nearest_neighbor.solve, False),
    ("Clarke-Wright", clarke_wright.solve, False),
    ("Sweep", sweep.solve, False),
)

SOLVER_COLORS = {
    "Brute force": "#2176e0",
    "Branch and bound": "#e02318",
    "Nearest Neighbor": "#14a044",
    "Clarke-Wright": "#e09600",
    "Sweep": "#922ed4",
}

# Same cutoff as the runtime comparison: brute force is only practical through 10 nodes.
BRUTE_FORCE_MAX_NODES = 10

# Every checkbox starts here, including each route toggle.
CHECKBOX_STARTS_CHECKED = True

PAPER = "#f6f4ef"
INK = "#1c1c1c"
MUTED = "#5c564c"


def node_record(node, depot):
    return {
        "id": node.id,
        "x": node.x,
        "y": node.y,
        "demand": node.demand,
        "depot": node is depot,
    }


def run_solver(name, solve, limited, host, fleet):
    started = time.perf_counter()
    try:
        if limited:
            result = solve(host, fleet, time_limit=EXACT_TIME_LIMIT)
        else:
            result = solve(host, fleet)
    except TimeoutError:
        elapsed = (time.perf_counter() - started) * 1000
        return {"name": name, "ms": elapsed, "cost": None, "routes": None, "status": "timeout"}
    elapsed = (time.perf_counter() - started) * 1000
    if result is None:
        return {"name": name, "ms": elapsed, "cost": None, "routes": None, "status": "none"}
    cost, routes = result
    return {
        "name": name,
        "ms": elapsed,
        "cost": cost,
        "routes": [[node.id for node in route] for route in routes],
        "status": "ok",
    }


def visual_fleet(graph, fleet_size, capacity_percent):
    # Count and total capacity are the settings. The seeded generator only
    # decides how that total is split from one vehicle to the next.
    demand = graph.total_node_demand()
    remaining = int(round(demand * capacity_percent / 100.0))
    if remaining < 0:
        remaining = 0
    fleet = []
    for index in range(fleet_size):
        if index == fleet_size - 1:
            fleet.append(remaining)
            break
        if remaining <= 0:
            fleet.append(0)
            continue
        high = random.randint(0, remaining)
        low = random.randint(0, high)
        cap_high = random.randint(low, remaining)
        vehicle_capacity = random.randint(low, cap_high)
        remaining -= vehicle_capacity
        fleet.append(vehicle_capacity)
    return fleet


def edge_key(node_a, node_b):
    left = node_a.id
    right = node_b.id
    if left > right:
        left, right = right, left
    return (left, right)


def edge_list(host):
    return [edge_key(edge.node_1, edge.node_2) for edge in host.edges]


def node_distance(left, right):
    return math.hypot(left.x - right.x, left.y - right.y)


def nearest_visit(nodes, start):
    # Walk to the nearest node not yet visited, so the path stays local.
    remaining = [node for node in nodes if node is not start]
    order = [start]
    while remaining:
        current = order[-1]
        nearest = remaining[0]
        nearest_distance = node_distance(current, nearest)
        for candidate in remaining[1:]:
            distance = node_distance(current, candidate)
            if distance < nearest_distance:
                nearest = candidate
                nearest_distance = distance
        order.append(nearest)
        remaining.remove(nearest)
    return order


def angular_visit(nodes):
    center_x = sum(node.x for node in nodes) / len(nodes)
    center_y = sum(node.y for node in nodes) / len(nodes)
    ordered = list(nodes)
    ordered.sort(key=lambda node: math.atan2(node.y - center_y, node.x - center_x))
    return ordered


def visit_keys(order):
    keys = []
    for index in range(len(order) - 1):
        keys.append(edge_key(order[index], order[index + 1]))
    return keys


def second_visit(nodes, first):
    # A second walk through every node, using different edges when it can.
    used = set(visit_keys(first))
    orders = [angular_visit(nodes)]
    by_x = sorted(nodes, key=lambda node: (node.x, node.y))
    by_y = sorted(nodes, key=lambda node: (node.y, node.x))
    for start in (by_x[-1], by_y[0], by_y[-1], by_x[len(by_x) // 2]):
        orders.append(nearest_visit(nodes, start))
    for order in orders:
        if set(visit_keys(order)) != used:
            return order
    shift = max(1, len(nodes) // 2)
    rotated = first[shift:] + first[:shift]
    if set(visit_keys(rotated)) != used:
        return rotated
    return first


def keep_some_edges(host, extra_percent):
    # Two different paths through every node, both preferring nearby nodes.
    # extra_percent is how many further short links to add. Zero adds none.
    nodes = list(host.nodes)
    if len(nodes) < 2:
        return
    by_x = sorted(nodes, key=lambda node: (node.x, node.y))
    first = nearest_visit(nodes, by_x[0])
    keep_keys = set(visit_keys(first))
    if len(nodes) > 2:
        second = second_visit(nodes, first)
        for key in visit_keys(second):
            keep_keys.add(key)
    if extra_percent > 0 and len(nodes) > 2:
        # Shortest links not already on the two paths. The percent is how many to keep.
        spare = []
        for index, left in enumerate(nodes):
            for right in nodes[index + 1:]:
                key = edge_key(left, right)
                if key in keep_keys:
                    continue
                spare.append((node_distance(left, right), key))
        spare.sort(key=lambda item: item[0])
        extra_count = int(round(len(spare) * extra_percent / 100.0))
        # Shuffle the shorter half of that budget so the same percent is not one fixed set.
        band = spare[:max(extra_count, min(len(spare), extra_count + max(1, len(spare) // 5)))]
        random.shuffle(band)
        for _distance, key in band[:extra_count]:
            keep_keys.add(key)
    kept = []
    for edge in host.edges:
        if edge_key(edge.node_1, edge.node_2) in keep_keys:
            kept.append(edge)
    kept_ids = {edge.id for edge in kept}
    host.edges = kept
    for node in host.nodes:
        node.edges = [edge for edge in node.edges if edge.id in kept_ids]


def solve_payload(num_nodes, seed, fleet_size, capacity_percent, cap_brute_force=True, some_edges=False, extra_percent=40):
    random.seed(seed)
    host = generate_graph(num_nodes=num_nodes, **GRAPH)
    if host is None or host.root is None:
        raise ValueError("generator did not return a rooted graph")
    if some_edges:
        keep_some_edges(host, extra_percent)
    fleet = visual_fleet(host, fleet_size, capacity_percent)
    skip_brute_force = num_nodes > BRUTE_FORCE_MAX_NODES
    solvers = []
    for name, solve, limited in SOLVERS:
        if name == "Brute force" and skip_brute_force:
            continue
        if name == "Brute force":
            limited = cap_brute_force
        solvers.append(run_solver(name, solve, limited, host, fleet))
    return {
        "num_nodes": num_nodes,
        "seed": seed,
        "fleet": list(fleet),
        "nodes": [node_record(node, host.root) for node in host.nodes],
        "edges": edge_list(host),
        "solvers": solvers,
        "compare_brute_force": (not cap_brute_force) and not skip_brute_force,
        "brute_force_skipped": skip_brute_force,
    }


def true_edge_cost(left, right):
    return math.hypot(left["true_x"] - right["true_x"], left["true_y"] - right["true_y"])


def settle_positions(nodes, edges):
    # Push every node away from the others, then hold the cloud together.
    # A pair with no edge is pushed farther than a linked pair.
    # The result is only for drawing. Costs stay on the real coordinates.
    linked = set()
    for left_id, right_id in edges:
        if left_id > right_id:
            left_id, right_id = right_id, left_id
        linked.add((left_id, right_id))
    ids = [node["id"] for node in nodes]
    pos = {node["id"]: [float(node["x"]), float(node["y"])] for node in nodes}
    count = len(ids)
    if count < 2:
        return {node["id"]: (node["x"], node["y"]) for node in nodes}
    ideal_linked = 48.0
    ideal_apart = 84.0
    temperature = 16.0
    for _ in range(90):
        disp = {node_id: [0.0, 0.0] for node_id in ids}
        for index, left_id in enumerate(ids):
            for right_id in ids[index + 1:]:
                dx = pos[left_id][0] - pos[right_id][0]
                dy = pos[left_id][1] - pos[right_id][1]
                dist = math.hypot(dx, dy) or 0.01
                key = (left_id, right_id) if left_id < right_id else (right_id, left_id)
                ideal = ideal_linked if key in linked else ideal_apart
                force = (ideal * ideal) / dist
                ux = dx / dist
                uy = dy / dist
                disp[left_id][0] += ux * force
                disp[left_id][1] += uy * force
                disp[right_id][0] -= ux * force
                disp[right_id][1] -= uy * force
        center_x = sum(pos[node_id][0] for node_id in ids) / count
        center_y = sum(pos[node_id][1] for node_id in ids) / count
        for node_id in ids:
            dx = disp[node_id][0] + (center_x - pos[node_id][0]) * 0.04
            dy = disp[node_id][1] + (center_y - pos[node_id][1]) * 0.04
            dist = math.hypot(dx, dy) or 0.01
            step = min(dist, temperature)
            pos[node_id][0] += dx / dist * step
            pos[node_id][1] += dy / dist * step
        temperature *= 0.97
    xs = [pos[node_id][0] for node_id in ids]
    ys = [pos[node_id][1] for node_id in ids]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1)
    gap_linked = span * 0.34
    gap_apart = span * 0.62
    for _ in range(40):
        for index, left_id in enumerate(ids):
            for right_id in ids[index + 1:]:
                dx = pos[right_id][0] - pos[left_id][0]
                dy = pos[right_id][1] - pos[left_id][1]
                dist = math.hypot(dx, dy) or 0.01
                key = (left_id, right_id) if left_id < right_id else (right_id, left_id)
                gap = gap_linked if key in linked else gap_apart
                if dist >= gap:
                    continue
                push = (gap - dist) / 2
                ux = dx / dist
                uy = dy / dist
                pos[left_id][0] -= ux * push
                pos[left_id][1] -= uy * push
                pos[right_id][0] += ux * push
                pos[right_id][1] += uy * push
    return {node_id: (pos[node_id][0], pos[node_id][1]) for node_id in ids}


def drawing_nodes(nodes, spread, edges):
    if spread:
        placed = settle_positions(nodes, edges)
    else:
        placed = {node["id"]: (node["x"], node["y"]) for node in nodes}
    drawn = []
    for node in nodes:
        copy = dict(node)
        copy["true_x"] = node["x"]
        copy["true_y"] = node["y"]
        copy["x"], copy["y"] = placed[node["id"]]
        drawn.append(copy)
    return drawn


def draw_edge_costs(canvas, labels, zoom=1.0):
    # Nudge labels that land on each other, but keep each one near its line.
    gap = 15 * zoom
    drift = 16 * zoom
    placed = [[x, y] for x, y, _text in labels]
    for _ in range(14):
        for index in range(len(placed)):
            for other in range(index + 1, len(placed)):
                dx = placed[other][0] - placed[index][0]
                dy = placed[other][1] - placed[index][1]
                dist = math.hypot(dx, dy) or 0.01
                if dist >= gap:
                    continue
                push = (gap - dist) / 2
                ux = dx / dist
                uy = dy / dist
                placed[index][0] -= ux * push
                placed[index][1] -= uy * push
                placed[other][0] += ux * push
                placed[other][1] += uy * push
        for index, (anchor_x, anchor_y, _text) in enumerate(labels):
            placed[index][0] += (anchor_x - placed[index][0]) * 0.4
            placed[index][1] += (anchor_y - placed[index][1]) * 0.4
            dx = placed[index][0] - anchor_x
            dy = placed[index][1] - anchor_y
            dist = math.hypot(dx, dy)
            if dist > drift:
                placed[index][0] = anchor_x + dx / dist * drift
                placed[index][1] = anchor_y + dy / dist * drift
    items = []
    for (x, y), (_anchor_x, _anchor_y, text) in zip(placed, labels):
        item = canvas.create_text(x, y, text=text, fill=MUTED, font=("Segoe UI", max(7, round(8 * zoom))))
        box = canvas.bbox(item)
        if box is not None:
            canvas.create_rectangle(box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1, fill="#fbfaf7", outline="")
        items.append(item)
    for item in items:
        canvas.tag_raise(item)


def shortest_edge(nodes, edges):
    by_id = {node["id"]: node for node in nodes}
    shortest = math.inf
    for left_id, right_id in edges:
        left = by_id[left_id]
        right = by_id[right_id]
        length = math.hypot(left["x"] - right["x"], left["y"] - right["y"])
        if length > 0:
            shortest = min(shortest, length)
    return shortest


def dash_pattern(nodes, slots, edges):
    period = min(shortest_edge(nodes, edges), slots * 5)
    pitch = period / slots
    return pitch, pitch, 1.0


def edge_dots(start_node, end_node, slot, slots, pitch, dot):
    if start_node["id"] > end_node["id"]:
        start_node, end_node = end_node, start_node
    dx = end_node["x"] - start_node["x"]
    dy = end_node["y"] - start_node["y"]
    length = math.hypot(dx, dy)
    if length == 0:
        return []
    unit_x = dx / length
    unit_y = dy / length
    period = pitch * slots
    marks = []
    traveled = slot * pitch
    while traveled < length - 1e-6:
        stop = min(traveled + dot, length)
        marks.append((
            start_node["x"] + unit_x * traveled,
            start_node["y"] + unit_y * traveled,
            start_node["x"] + unit_x * stop,
            start_node["y"] + unit_y * stop,
        ))
        traveled += period
    return marks


def placed(cx, cy, ux, uy, px, py, local):
    flat = []
    for along, aside in local:
        flat.append(cx + ux * along + px * aside)
        flat.append(cy + uy * along + py * aside)
    return flat


def regular_mark(cx, cy, ux, uy, px, py, radius, sides):
    local = []
    for step in range(sides):
        theta = 2 * math.pi * step / sides
        local.append((radius * math.cos(theta), radius * math.sin(theta)))
    return placed(cx, cy, ux, uy, px, py, local)


def oval_mark(cx, cy, ux, uy, px, py, along_r, aside_r):
    local = []
    for step in range(12):
        theta = 2 * math.pi * step / 12
        local.append((along_r * math.cos(theta), aside_r * math.sin(theta)))
    return placed(cx, cy, ux, uy, px, py, local)


def color_channels(color):
    red = int(color[1:3], 16) / 255
    green = int(color[3:5], 16) / 255
    blue = int(color[5:7], 16) / 255
    return red, green, blue


def hsl_of(red, green, blue):
    high = max(red, green, blue)
    low = min(red, green, blue)
    light = (high + low) / 2
    if high == low:
        return 0.0, 0.0, light
    span = high - low
    if light > 0.5:
        sat = span / (2 - high - low)
    else:
        sat = span / (high + low)
    if high == red:
        hue = (green - blue) / span
        if green < blue:
            hue += 6
    elif high == green:
        hue = (blue - red) / span + 2
    else:
        hue = (red - green) / span + 4
    return hue / 6, sat, light


def channel_from_hsl(p, q, t):
    if t < 0:
        t += 1
    if t > 1:
        t -= 1
    if t < 1 / 6:
        return p + (q - p) * 6 * t
    if t < 0.5:
        return q
    if t < 2 / 3:
        return p + (q - p) * (2 / 3 - t) * 6
    return p


def rgb_from_hsl(hue, sat, light):
    if sat == 0:
        value = int(round(light * 255))
        return value, value, value
    if light < 0.5:
        q = light * (1 + sat)
    else:
        q = light + sat - light * sat
    p = 2 * light - q
    red = channel_from_hsl(p, q, hue + 1 / 3)
    green = channel_from_hsl(p, q, hue)
    blue = channel_from_hsl(p, q, hue - 1 / 3)
    return int(round(red * 255)), int(round(green * 255)), int(round(blue * 255))


def darker(color, steps):
    # Same hue, deeper rather than grayer. Lightness drops and saturation stays high.
    if steps <= 0:
        return color
    hue, sat, light = hsl_of(*color_channels(color))
    sat = min(1.0, sat + 0.06 * steps)
    light = max(0.24, light - 0.11 * steps)
    red, green, blue = rgb_from_hsl(hue, sat, light)
    return f"#{red:02x}{green:02x}{blue:02x}"


def draw_vehicle_mark(canvas, ax, ay, bx, by, vehicle, color, scale=1.0, zoom=1.0):
    # 1 rectangle, 2 circle, 3 pentagon, 4 diamond, 5 two ovals,
    # 6 thin squiggle, 7 or more a hexagon. Color stays the solver.
    mx = (ax + bx) / 2
    my = (ay + by) / 2
    dx = bx - ax
    dy = by - ay
    span = math.hypot(dx, dy) or 1
    ux = dx / span
    uy = dy / span
    px = -uy
    py = ux
    # Screen size, so spreading or relinking the graph does not resize the mark.
    reach = 8 * zoom * scale
    number = vehicle if vehicle < 7 else 7
    if number == 1:
        half_l = reach
        half_w = reach * 0.62
        pts = placed(mx, my, ux, uy, px, py, (
            (-half_l, -half_w), (half_l, -half_w), (half_l, half_w), (-half_l, half_w),
        ))
        canvas.create_polygon(*pts, fill=color, outline=INK, width=1)
    elif number == 2:
        radius = reach * 0.72
        canvas.create_oval(mx - radius, my - radius, mx + radius, my + radius, fill=color, outline=INK, width=1)
    elif number == 3:
        pts = regular_mark(mx, my, ux, uy, px, py, reach * 0.9, 5)
        canvas.create_polygon(*pts, fill=color, outline=INK, width=1)
    elif number == 4:
        half = reach * 0.85
        pts = placed(mx, my, ux, uy, px, py, (
            (half, 0), (0, half * 0.75), (-half, 0), (0, -half * 0.75),
        ))
        canvas.create_polygon(*pts, fill=color, outline=INK, width=1)
    elif number == 5:
        for sign in (-1, 1):
            pts = oval_mark(
                mx + ux * sign * reach * 0.48,
                my + uy * sign * reach * 0.48,
                ux, uy, px, py,
                reach * 0.34,
                reach * 0.26,
            )
            canvas.create_polygon(*pts, fill=color, outline=INK, width=1)
    elif number == 6:
        pts = []
        steps = 10
        for step in range(steps + 1):
            along = (step / steps - 0.5) * reach * 2
            aside = math.sin(step / steps * math.pi * 4) * reach * 0.22
            pts.append(mx + ux * along + px * aside)
            pts.append(my + uy * along + py * aside)
        canvas.create_line(*pts, fill=color, width=max(1, reach * 0.16), smooth=True, capstyle=tk.ROUND)
    else:
        pts = regular_mark(mx, my, ux, uy, px, py, reach * 0.85, 6)
        canvas.create_polygon(*pts, fill=color, outline=INK, width=1)


def first_mark(marks, start, end):
    # The mark met first while walking from start toward end.
    dx = end["x"] - start["x"]
    dy = end["y"] - start["y"]
    chosen = None
    closest = None
    for mark in marks:
        center_x = (mark[0] + mark[2]) / 2
        center_y = (mark[1] + mark[3]) / 2
        along = (center_x - start["x"]) * dx + (center_y - start["y"]) * dy
        if closest is None or along < closest:
            closest = along
            chosen = mark
    return chosen


def draw_travel_arrow(canvas, cx, cy, ux, uy, color, offset, zoom=1.0):
    # Shaft and head, like "->", just left of travel beside the first mark.
    left_x = uy
    left_y = -ux
    mid_x = cx + left_x * offset
    mid_y = cy + left_y * offset
    # Same screen size after a re-layout, kept in step with the route marks.
    tail = 9.1 * zoom
    neck = 1.7 * zoom
    tip = 9.4 * zoom
    shaft = 1.7 * zoom
    wing = 4.7 * zoom
    points = (
        (-tail, shaft),
        (neck, shaft),
        (neck, wing),
        (tip, 0),
        (neck, -wing),
        (neck, -shaft),
        (-tail, -shaft),
    )
    flat = []
    for along, across in points:
        flat.append(mid_x + ux * along + left_x * across)
        flat.append(mid_y + uy * along + left_y * across)
    canvas.create_polygon(*flat, fill=color, outline=INK, width=1)


def chrome_scale(width, height):
    # One screen size for dots, paths, and arrows. Spreading or relinking
    # the nodes does not change it. A larger window grows it only gently.
    pane = min(width, height)
    return math.sqrt(max(pane, 240) / 620)


def view_of(nodes, width, height):
    min_x = min(node["x"] for node in nodes)
    min_y = min(node["y"] for node in nodes)
    max_x = max(node["x"] for node in nodes)
    max_y = max(node["y"] for node in nodes)
    span_x = max(max_x - min_x, 1)
    span_y = max(max_y - min_y, 1)
    pad_left = span_x * 0.08
    pad_right = span_x * 0.16
    pad_top = span_y * 0.12
    pad_bottom = span_y * 0.08
    world_w = span_x + pad_left + pad_right
    world_h = span_y + pad_top + pad_bottom
    origin_x = min_x - pad_left
    origin_y = min_y - pad_top
    scale = min(width / world_w, height / world_h)
    offset_x = (width - world_w * scale) / 2
    offset_y = (height - world_h * scale) / 2

    def locate(x, y):
        return offset_x + (x - origin_x) * scale, offset_y + (y - origin_y) * scale

    return locate, scale


def format_time(ms):
    # Use the unit the duration fits: microseconds, milliseconds, seconds, or minutes.
    if ms < 1:
        return f"{ms * 1000:.1f} us"
    if ms < 1000:
        return f"{ms:.2f} ms" if ms < 10 else f"{ms:.1f} ms"
    seconds = ms / 1000
    if seconds < 60:
        return f"{seconds:.2f} s" if seconds < 10 else f"{seconds:.1f} s"
    return f"{seconds / 60:.1f} min"


def solver_line(solver):
    if solver["status"] == "timeout":
        return "Stopped at 20 seconds."
    if solver["cost"] is None:
        text = "No route"
    else:
        text = f"Cost {solver['cost']:.2f}"
    text += " · " + format_time(solver["ms"])
    return text


def cost_gap(solver, baseline):
    if solver["name"] == baseline["name"] or solver["cost"] is None or not baseline["cost"]:
        return None
    return 100 * (solver["cost"] / baseline["cost"] - 1)


def gap_phrase(gap):
    if abs(gap) < 0.05:
        return "matches"
    if gap > 0:
        return f"{gap:.1f}% above"
    return f"{-gap:.1f}% below"


def gap_line(solver, baseline):
    gap = cost_gap(solver, baseline)
    if gap is None:
        return None
    return f"{solver['name']}: {gap_phrase(gap)}"


def path_cost(depot, by_id, route):
    # Euclidean length of depot, customers, depot. Same geometry the solvers price.
    stops = [depot, *[by_id[node_id] for node_id in route], depot]
    total = 0.0
    for hop in range(len(stops) - 1):
        total += math.hypot(
            stops[hop + 1]["x"] - stops[hop]["x"],
            stops[hop + 1]["y"] - stops[hop]["y"],
        )
    return total


def finished_lines(solvers, baseline):
    lines = []
    for solver in solvers:
        line = gap_line(solver, baseline)
        if line:
            lines.append(line)
    return lines or ["No other finished route."]


def comparison_blocks(solvers, include_brute_force):
    by_name = {solver["name"]: solver for solver in solvers}
    blocks = []
    bound = by_name.get("Branch and bound")
    if bound and bound["cost"] is not None:
        blocks.append(("Against branch and bound", finished_lines(solvers, bound)))
    else:
        blocks.append(("Against branch and bound", ["Branch and bound did not finish."]))
    # A capped brute force has no finished cost, so it is not a baseline.
    if not include_brute_force:
        return blocks
    brute = by_name.get("Brute force")
    if brute and brute["status"] == "timeout":
        return blocks
    if brute and brute["cost"] is not None:
        blocks.append(("Against brute force", finished_lines(solvers, brute)))
    else:
        blocks.append(("Against brute force", ["Brute force did not return a route."]))
    return blocks


def chart_solvers(solvers):
    # The 20 second brute force bar would span the whole chart and hide
    # the solvers that finished.
    shown = []
    for solver in solvers:
        if solver["name"] == "Brute force" and solver["status"] == "timeout":
            continue
        shown.append(solver)
    return shown


class App:
    def __init__(self, root):
        self.root = root
        self.payload = None
        self.solved_key = None
        self.pending_key = None
        self.drawn_size = None
        self.route_on = {}
        root.title("Route choices on one graph")
        root.configure(bg=PAPER)
        root.geometry("1080x720")
        root.minsize(860, 560)

        header = tk.Frame(root, bg=PAPER)
        header.pack(fill="x", padx=16, pady=(12, 8))
        tk.Label(header, text="Route choices on one graph", bg=PAPER, fg=INK, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(
            header,
            text="Euclidean 100 by 100, demand about 3. Vehicles and total capacity are the numbers you set. Capacity is a percent of total demand, split across the fleet by the seed. Partial links keeps two paths through every node. Extra links, as a percent, adds that share of further short links, and adds none at 0. Show paths by default applies only when a run finishes. If it is off, every path starts hidden. If it is on, each solver box decides, and the master does not change those boxes. The route boxes in the key hide or show paths on the current graph. Shape and arrow size changes only those marks, and leaves the nodes as they are. Branch and bound stops at 20 seconds. Brute force does too, unless that cap is turned off, and it is not run above 10 nodes.",
            bg=PAPER,
            fg=INK,
            font=("Segoe UI", 10),
            wraplength=1000,
            justify="left",
        ).pack(anchor="w")

        controls = tk.Frame(header, bg=PAPER)
        controls.pack(anchor="w", pady=(10, 0))
        self.nodes_var = tk.StringVar(value="8")
        self.seed_var = tk.StringVar(value=str(random.randrange(1000000)))
        self.vehicles_var = tk.StringVar(value="3")
        self.capacity_var = tk.StringVar(value="150")
        self.random_buttons = []
        self.add_number(controls, 0, "Nodes, depot included", lambda parent: tk.Spinbox(parent, from_=2, to=16, textvariable=self.nodes_var, width=6, font=("Segoe UI", 11)).pack(side="left"), self.randomize_nodes)
        self.add_number(controls, 1, "Seed", lambda parent: tk.Entry(parent, textvariable=self.seed_var, width=10, font=("Segoe UI", 11)).pack(side="left"), self.randomize_seed)
        self.add_number(controls, 2, "Vehicles", lambda parent: tk.Spinbox(parent, from_=1, to=8, textvariable=self.vehicles_var, width=6, font=("Segoe UI", 11)).pack(side="left"), self.randomize_vehicles)
        self.add_number(controls, 3, "Capacity, % of demand", lambda parent: tk.Spinbox(parent, from_=50, to=400, increment=10, textvariable=self.capacity_var, width=6, font=("Segoe UI", 11)).pack(side="left"), self.randomize_capacity)
        self.run_button = tk.Button(controls, text="Run solvers", command=self.start_solve, bg=INK, fg="white", font=("Segoe UI", 10), padx=10, pady=4)
        self.run_button.grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.new_seed_button = tk.Button(controls, text="Run with new seed", command=self.run_with_new_seed, bg="white", fg=INK, font=("Segoe UI", 10), padx=10, pady=4)
        self.new_seed_button.grid(row=2, column=1, sticky="w", padx=(12, 0), pady=(8, 0))
        self.cap_brute = tk.BooleanVar(value=CHECKBOX_STARTS_CHECKED)
        self.cap_check = tk.Checkbutton(
            controls,
            text="Cap brute force at 20 seconds",
            variable=self.cap_brute,
            bg=PAPER,
            fg=INK,
            activebackground=PAPER,
            font=("Segoe UI", 9),
        )
        self.cap_check.grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        self.spread = tk.BooleanVar(value=CHECKBOX_STARTS_CHECKED)
        self.spread_check = tk.Checkbutton(
            controls,
            text="Spread nodes apart for reading",
            variable=self.spread,
            command=self.hide_or_show_route,
            bg=PAPER,
            fg=INK,
            activebackground=PAPER,
            font=("Segoe UI", 9),
        )
        self.spread_check.grid(row=4, column=0, columnspan=4, sticky="w")
        self.mark_percent = tk.IntVar(value=100)
        size_box = tk.Frame(controls, bg=PAPER)
        size_box.grid(row=5, column=0, columnspan=4, sticky="w")
        tk.Label(size_box, text="Shape and arrow size", bg=PAPER, fg=INK, font=("Segoe UI", 9)).pack(side="left")
        tk.Scale(
            size_box,
            from_=40,
            to=240,
            resolution=5,
            orient="horizontal",
            variable=self.mark_percent,
            command=self.on_mark_size,
            length=160,
            showvalue=False,
            bg=PAPER,
            fg=INK,
            activebackground=PAPER,
            highlightthickness=0,
            troughcolor="#e4e0d8",
            font=("Segoe UI", 8),
        ).pack(side="left", padx=(8, 0))
        self.mark_percent_label = tk.Label(size_box, text="100%", bg=PAPER, fg=INK, font=("Segoe UI", 9))
        self.mark_percent_label.pack(side="left", padx=(4, 0))
        self.some_edges = tk.BooleanVar(value=CHECKBOX_STARTS_CHECKED)
        self.link_check = tk.Checkbutton(
            controls,
            text="Partial links",
            variable=self.some_edges,
            bg=PAPER,
            fg=INK,
            activebackground=PAPER,
            font=("Segoe UI", 9),
        )
        self.link_check.grid(row=6, column=0, sticky="w")
        self.extra_var = tk.StringVar(value="40")
        extra_box = tk.Frame(controls, bg=PAPER)
        extra_box.grid(row=6, column=1, columnspan=3, sticky="w", padx=(16, 0))
        tk.Label(extra_box, text="Extra links, %", bg=PAPER, fg=INK, font=("Segoe UI", 9)).pack(side="left")
        tk.Spinbox(extra_box, from_=0, to=100, increment=10, textvariable=self.extra_var, width=6, font=("Segoe UI", 11)).pack(side="left", padx=(6, 0))
        extra_button = tk.Button(extra_box, text="Random", command=self.randomize_extra, bg="white", fg=INK, font=("Segoe UI", 9), padx=6, pady=2)
        extra_button.pack(side="left", padx=(4, 0))
        self.random_buttons.append(extra_button)
        self.paths_master = tk.BooleanVar(value=True)
        self.algo_show = {}
        for name, _solve, _limited in SOLVERS:
            self.algo_show[name] = tk.BooleanVar(value=True)
        tk.Checkbutton(
            controls,
            text="Show paths by default",
            variable=self.paths_master,
            bg=PAPER,
            fg=INK,
            activebackground=PAPER,
            font=("Segoe UI", 9),
        ).grid(row=7, column=0, columnspan=4, sticky="w", pady=(6, 0))
        algo_row = tk.Frame(controls, bg=PAPER)
        algo_row.grid(row=8, column=0, columnspan=4, sticky="w")
        for name, _solve, _limited in SOLVERS:
            tk.Checkbutton(
                algo_row,
                text=name,
                variable=self.algo_show[name],
                bg=PAPER,
                fg=INK,
                activebackground=PAPER,
                font=("Segoe UI", 9),
            ).pack(side="left", padx=(0, 8))
        self.status = tk.Label(header, text="", bg=PAPER, fg=MUTED, font=("Segoe UI", 9))
        self.status.pack(anchor="w", pady=(8, 0))

        body = tk.Frame(root, bg=PAPER)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        self.graph = tk.Canvas(body, bg="#fbfaf7", highlightthickness=1, highlightbackground="#e4e0d8")
        self.graph.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.graph.bind("<Configure>", self.on_resize)

        side_wrap = tk.Frame(body, bg="white", highlightthickness=1, highlightbackground="#d9d3c7")
        side_wrap.grid(row=0, column=1, sticky="nsew")
        side_wrap.rowconfigure(0, weight=1)
        side_wrap.columnconfigure(0, weight=1)
        side_canvas = tk.Canvas(side_wrap, bg="white", highlightthickness=0)
        side_scroll = tk.Scrollbar(side_wrap, orient="vertical", command=side_canvas.yview)
        side_canvas.configure(yscrollcommand=side_scroll.set)
        side_canvas.grid(row=0, column=0, sticky="nsew")
        side_scroll.grid(row=0, column=1, sticky="ns")
        side = tk.Frame(side_canvas, bg="white")
        side_id = side_canvas.create_window((0, 0), window=side, anchor="nw")
        side.bind("<Configure>", lambda _event: side_canvas.configure(scrollregion=side_canvas.bbox("all")))
        side_canvas.bind("<Configure>", lambda event: side_canvas.itemconfigure(side_id, width=event.width))

        self.key = tk.Frame(side, bg="white")
        self.key.grid(row=0, column=0, sticky="ew", padx=10, pady=8)
        self.chart = tk.Frame(side, bg="white")
        self.chart.grid(row=1, column=0, sticky="new", padx=10, pady=(0, 8))
        self.costs = tk.Frame(side, bg="white")
        self.costs.grid(row=2, column=0, sticky="new", padx=10, pady=(0, 12))
        side.columnconfigure(0, weight=1)

        def wheel(event):
            current = event.widget
            while current is not None:
                if current is side:
                    side_canvas.yview_scroll(int(-event.delta / 120), "units")
                    return "break"
                current = current.master

        root.bind_all("<MouseWheel>", wheel)

        self.open_job = root.after(50, self.start_solve)

    def read_controls(self):
        try:
            num_nodes = int(self.nodes_var.get())
            seed = int(self.seed_var.get())
            fleet_size = int(self.vehicles_var.get())
            capacity_percent = int(self.capacity_var.get())
            extra_percent = int(self.extra_var.get())
        except ValueError as error:
            raise ValueError("Nodes, seed, vehicles, capacity, and extra links must be whole numbers.") from error
        if num_nodes < 2 or num_nodes > 16:
            raise ValueError("Nodes must be from 2 through 16.")
        if fleet_size < 1 or fleet_size > 8:
            raise ValueError("Vehicles must be from 1 through 8.")
        if capacity_percent < 50 or capacity_percent > 400:
            raise ValueError("Capacity must be from 50 through 400 percent of demand.")
        if extra_percent < 0 or extra_percent > 100:
            raise ValueError("Extra links must be from 0 through 100 percent.")
        return num_nodes, seed, fleet_size, capacity_percent, extra_percent

    def set_busy(self, busy, message):
        state = tk.DISABLED if busy else tk.NORMAL
        self.run_button.configure(state=state)
        self.new_seed_button.configure(state=state)
        for button in self.random_buttons:
            button.configure(state=state)
        self.cap_check.configure(state=state)
        self.spread_check.configure(state=state)
        self.link_check.configure(state=state)
        self.status.configure(text=message)

    def add_number(self, controls, column, label, build, command):
        pad = (0, 0) if column == 0 else (12, 0)
        tk.Label(controls, text=label, bg=PAPER, fg=INK, font=("Segoe UI", 9)).grid(row=0, column=column, sticky="w", padx=pad)
        box = tk.Frame(controls, bg=PAPER)
        box.grid(row=1, column=column, sticky="w", padx=pad)
        build(box)
        button = tk.Button(box, text="Random", command=command, bg="white", fg=INK, font=("Segoe UI", 9), padx=6, pady=2)
        button.pack(side="left", padx=(4, 0))
        self.random_buttons.append(button)

    def randomize_nodes(self):
        self.nodes_var.set(str(random.Random().randint(2, 16)))

    def randomize_seed(self):
        self.seed_var.set(str(random.Random().randrange(1000000)))

    def run_with_new_seed(self):
        self.randomize_seed()
        self.start_solve()

    def randomize_vehicles(self):
        self.vehicles_var.set(str(random.Random().randint(1, 8)))

    def randomize_capacity(self):
        self.capacity_var.set(str(random.Random().randrange(50, 401, 10)))

    def randomize_extra(self):
        self.extra_var.set(str(random.Random().randrange(0, 101, 10)))

    def on_mark_size(self, value):
        self.mark_percent_label.configure(text=f"{int(float(value))}%")
        self.hide_or_show_route()

    def start_solve(self):
        try:
            num_nodes, seed, fleet_size, capacity_percent, extra_percent = self.read_controls()
        except ValueError as error:
            self.status.configure(text=str(error))
            return
        cap_brute_force = bool(self.cap_brute.get())
        some_edges = bool(self.some_edges.get())
        key = (num_nodes, seed, fleet_size, capacity_percent, extra_percent, cap_brute_force, some_edges)
        if key == self.solved_key:
            self.status.configure(text="These numbers are already solved.")
            return
        self.pending_key = key
        if num_nodes > BRUTE_FORCE_MAX_NODES:
            self.set_busy(True, "Running solvers… brute force is skipped above 10 nodes.")
        elif cap_brute_force:
            self.set_busy(True, "Running solvers…")
        else:
            self.set_busy(True, "Running solvers… brute force has no time limit.")

        def work():
            try:
                payload = solve_payload(
                    num_nodes,
                    seed,
                    fleet_size,
                    capacity_percent,
                    cap_brute_force=cap_brute_force,
                    some_edges=some_edges,
                    extra_percent=extra_percent,
                )
            except Exception as error:
                self.root.after(0, lambda error=error: self.finish_error(error))
                return
            self.root.after(0, lambda payload=payload: self.finish_solve(payload))

        threading.Thread(target=work, daemon=True).start()

    def finish_solve(self, payload):
        self.solved_key = self.pending_key
        self.show(payload)
        self.set_busy(False, "Showing the latest run.")

    def finish_error(self, error):
        self.set_busy(False, str(error))

    def on_resize(self, event):
        if self.payload is None or event.widget is not self.graph:
            return
        size = (event.width, event.height)
        if size == self.drawn_size or event.width < 20 or event.height < 20:
            return
        self.draw_graph()

    def show(self, payload):
        self.payload = payload
        self.route_on = {}
        for solver in payload["solvers"]:
            shown = self.paths_master.get() and self.algo_show[solver["name"]].get()
            for index, route in enumerate(solver["routes"] or []):
                if route:
                    self.route_on[(solver["name"], index)] = tk.BooleanVar(value=shown)
        self.root.update_idletasks()
        self.draw_graph()
        self.fill_key(payload)
        self.fill_chart(payload)
        self.fill_costs(payload)

    def hide_or_show_route(self):
        if self.payload is not None:
            self.draw_graph()

    def draw_graph(self):
        payload = self.payload
        width = max(self.graph.winfo_width(), 2)
        height = max(self.graph.winfo_height(), 2)
        self.drawn_size = (width, height)
        self.graph.delete("all")
        nodes = drawing_nodes(payload["nodes"], bool(self.spread.get()), payload["edges"])
        locate, _scale = view_of(nodes, width, height)
        zoom = chrome_scale(width, height)
        mark_zoom = zoom * self.mark_percent.get() / 100
        by_id = {node["id"]: node for node in nodes}
        depot = next(node for node in nodes if node["depot"])
        for left_id, right_id in payload["edges"]:
            left = by_id[left_id]
            right = by_id[right_id]
            x1, y1 = locate(left["x"], left["y"])
            x2, y2 = locate(right["x"], right["y"])
            self.graph.create_line(x1, y1, x2, y2, fill=INK, width=max(1, 1.6 * zoom), capstyle=tk.BUTT)
        cost_labels = []
        for left_id, right_id in payload["edges"]:
            left = by_id[left_id]
            right = by_id[right_id]
            x1, y1 = locate(left["x"], left["y"])
            x2, y2 = locate(right["x"], right["y"])
            span = math.hypot(x2 - x1, y2 - y1) or 1
            if left["id"] < right["id"]:
                side_x, side_y = (y2 - y1) / span, -(x2 - x1) / span
            else:
                side_x, side_y = (y1 - y2) / span, -(x1 - x2) / span
            cost_labels.append((
                (x1 + x2) / 2 + side_x * 8 * zoom,
                (y1 + y2) / 2 + side_y * 8 * zoom,
                f"{true_edge_cost(left, right):.1f}",
            ))
        slots = len(payload["solvers"])
        pitch, dot, _stroke = dash_pattern(nodes, slots, payload["edges"])
        for solver_index, solver in enumerate(payload["solvers"]):
            if not solver["routes"]:
                continue
            color = SOLVER_COLORS.get(solver["name"], INK)
            place = next(i for i, (name, _, _) in enumerate(SOLVERS) if name == solver["name"])
            farther = 3.2 * mark_zoom if place % 2 == 0 else 0
            visible = []
            for route_index, route in enumerate(solver["routes"]):
                shown = self.route_on.get((solver["name"], route_index))
                if route and (shown is None or shown.get()):
                    visible.append(route_index)
            arrows = []
            seen_dirs = set()
            for route_index in visible:
                route = solver["routes"][route_index]
                stops = [depot, *[by_id[node_id] for node_id in route], depot]
                mark_color = darker(color, route_index)
                mark_scale = 0.78 ** route_index
                for hop in range(len(stops) - 1):
                    marks = edge_dots(stops[hop], stops[hop + 1], solver_index, slots, pitch, dot)
                    for x1, y1, x2, y2 in marks:
                        ax, ay = locate(x1, y1)
                        bx, by = locate(x2, y2)
                        draw_vehicle_mark(
                            self.graph,
                            ax,
                            ay,
                            bx,
                            by,
                            route_index + 1,
                            mark_color,
                            mark_scale,
                            mark_zoom,
                        )
                    direction = (stops[hop]["id"], stops[hop + 1]["id"])
                    if direction in seen_dirs:
                        continue
                    seen_dirs.add(direction)
                    first = first_mark(marks, stops[hop], stops[hop + 1])
                    if first is None:
                        continue
                    ax, ay = locate(first[0], first[1])
                    bx, by = locate(first[2], first[3])
                    start_x, start_y = locate(stops[hop]["x"], stops[hop]["y"])
                    end_x, end_y = locate(stops[hop + 1]["x"], stops[hop + 1]["y"])
                    travel = math.hypot(end_x - start_x, end_y - start_y) or 1
                    arrows.append((
                        (ax + bx) / 2,
                        (ay + by) / 2,
                        (end_x - start_x) / travel,
                        (end_y - start_y) / travel,
                        mark_color,
                        8 * mark_zoom * 0.78 + 4.2 * mark_zoom + farther,
                    ))
            for cx, cy, ux, uy, arrow_color, offset in arrows:
                draw_travel_arrow(self.graph, cx, cy, ux, uy, arrow_color, offset, mark_zoom)
        draw_edge_costs(self.graph, cost_labels, zoom)
        for node in nodes:
            x, y = locate(node["x"], node["y"])
            radius = (11 if node["depot"] else 8.5) * zoom
            self.graph.create_oval(
                x - radius,
                y - radius,
                x + radius,
                y + radius,
                fill=INK if node["depot"] else "white",
                outline=INK,
                width=max(1, 1.3 * zoom),
            )
            label = "depot" if node["depot"] else f"{node['id']} d{node['demand']}"
            self.graph.create_text(
                x + 8 * zoom,
                y - 6 * zoom,
                text=label,
                anchor="sw",
                fill=INK,
                font=("Segoe UI", max(8, round(10 * zoom))),
            )

    def fill_key(self, payload):
        for child in self.key.winfo_children():
            child.destroy()
        tk.Label(self.key, text="Key", bg="white", fg=INK, font=("Segoe UI", 12, "bold")).pack(anchor="w")
        tk.Label(
            self.key,
            text="Black lines are the edges that exist. Partial links keeps two paths through every node. Extra links, as a percent, keeps that share of further short links, and keeps none at 0. The number beside a line is its real length. Spread nodes apart moves the dots so those numbers fit, and then the picture is not the true map. Nodes with no edge between them are pushed farther apart than linked ones. Color is the solver. Vehicle 1 is a rectangle, 2 a circle, 3 a pentagon, 4 a diamond, 5 two ovals, 6 a squiggle, and 7 or more a hexagon. Each later vehicle is a smaller, darker copy of that color. A small arrow sits just left of the first mark of that color, pointing from the start of that hop toward the end. An edge used both ways has an arrow on each side. Shape and arrow size changes only those marks on this graph. Show paths by default applies after a run: off starts every path hidden, and on uses each solver box without changing it. Uncheck a route here to hide it on this graph.",
            bg="white",
            fg=INK,
            font=("Segoe UI", 9),
            wraplength=320,
            justify="left",
        ).pack(anchor="w", pady=(2, 6))
        for solver in payload["solvers"]:
            title = tk.Frame(self.key, bg="white")
            title.pack(anchor="w", pady=(6, 0))
            swatch = tk.Canvas(title, width=12, height=12, bg="white", highlightthickness=0)
            swatch.create_rectangle(0, 0, 12, 12, fill=SOLVER_COLORS.get(solver["name"], INK), outline="")
            swatch.pack(side="left")
            tk.Label(title, text=solver["name"], bg="white", fg=INK, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(6, 0))
            tk.Label(self.key, text=solver_line(solver), bg="white", fg=INK, font=("Segoe UI", 9), wraplength=320, justify="left").pack(anchor="w")
            if solver["routes"]:
                for index, route in enumerate(solver["routes"]):
                    if route:
                        route_text = f"Vehicle {index + 1}: " + " – ".join(str(node_id) for node_id in route)
                        row = tk.Frame(self.key, bg="white")
                        row.pack(anchor="w")
                        tk.Checkbutton(
                            row,
                            variable=self.route_on[(solver["name"], index)],
                            command=self.hide_or_show_route,
                            bg="white",
                            activebackground="white",
                        ).pack(side="left")
                        sample = tk.Canvas(row, width=36, height=24, bg="white", highlightthickness=0)
                        sample_color = SOLVER_COLORS.get(solver["name"], INK)
                        draw_vehicle_mark(
                            sample, 6, 12, 30, 12, index + 1,
                            darker(sample_color, index), 0.78 ** index,
                        )
                        sample.pack(side="left", padx=(0, 4))
                        tk.Label(row, text=route_text, bg="white", fg=INK, font=("Segoe UI", 9), wraplength=250, justify="left").pack(side="left")
                    else:
                        tk.Label(self.key, text=f"Vehicle {index + 1}: unused", bg="white", fg=INK, font=("Segoe UI", 9), wraplength=320, justify="left").pack(anchor="w")
        tk.Label(self.key, text="Cost comparisons", bg="white", fg=INK, font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(10, 0))
        if payload.get("brute_force_skipped"):
            tk.Label(
                self.key,
                text="Brute force is not run above 10 nodes.",
                bg="white",
                fg=MUTED,
                font=("Segoe UI", 9),
                wraplength=320,
                justify="left",
            ).pack(anchor="w")
        elif not payload.get("compare_brute_force"):
            tk.Label(
                self.key,
                text="Brute force percentages stay off while its 20 second cap is on.",
                bg="white",
                fg=MUTED,
                font=("Segoe UI", 9),
                wraplength=320,
                justify="left",
            ).pack(anchor="w")
        for heading, lines in comparison_blocks(payload["solvers"], payload.get("compare_brute_force", False)):
            tk.Label(self.key, text=heading, bg="white", fg=INK, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(4, 0))
            for line in lines:
                tk.Label(self.key, text=line, bg="white", fg=INK, font=("Segoe UI", 9), wraplength=320, justify="left").pack(anchor="w")

    def fill_chart(self, payload):
        for child in self.chart.winfo_children():
            child.destroy()
        tk.Label(self.chart, text="Solve time on this graph", bg="white", fg=INK, font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(8, 0))
        tk.Label(
            self.chart,
            text="Bar length is solve time. Source: one run of the solvers on the graph above.",
            bg="white",
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=320,
            justify="left",
        ).pack(anchor="w")
        shown = chart_solvers(payload["solvers"])
        longest = max((solver["ms"] for solver in shown), default=0.001)
        longest = max(longest, 0.001)
        for solver in shown:
            self.add_bar(
                self.chart,
                solver["name"],
                max(0.015, solver["ms"] / longest),
                SOLVER_COLORS.get(solver["name"], "#4da3ff"),
                format_time(solver["ms"]),
            )
        fleet = ", ".join(str(capacity) for capacity in payload["fleet"])
        note = f"Fleet capacities {fleet}. Seed {payload['seed']}, {payload['num_nodes']} nodes including the depot."
        brute = next((solver for solver in payload["solvers"] if solver["name"] == "Brute force"), None)
        if brute and brute["status"] == "timeout":
            note += " Brute force stopped at 20 seconds, so it is left off this chart."
        tk.Label(
            self.chart,
            text=note,
            bg="white",
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=320,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

    def add_bar(self, parent, name, fraction, color, label):
        row = tk.Frame(parent, bg="white")
        row.pack(fill="x", pady=2)
        tk.Label(row, text=name, bg="white", fg=INK, font=("Segoe UI", 9), width=16, anchor="w").pack(side="left")
        track = tk.Canvas(row, height=12, bg="#eeeae3", highlightthickness=0)
        track.pack(side="left", fill="x", expand=True, padx=6)
        tk.Label(row, text=label, bg="white", fg=INK, font=("Segoe UI", 9), width=12, anchor="e").pack(side="right")

        def paint(width, track=track, fraction=fraction, color=color):
            track.delete("all")
            track.create_rectangle(0, 1, max(2, width * fraction), 11, fill=color, outline="")

        track.bind("<Configure>", lambda event, paint=paint: paint(event.width))
        track.after_idle(lambda track=track, paint=paint: paint(max(track.winfo_width(), 2)))

    def fill_costs(self, payload):
        for child in self.costs.winfo_children():
            child.destroy()
        priced = [solver for solver in payload["solvers"] if solver["cost"] is not None]
        tk.Label(self.costs, text="Path cost on this graph", bg="white", fg=INK, font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(8, 0))
        tk.Label(
            self.costs,
            text="Bar length is total route cost. The percent charts use the same runs.",
            bg="white",
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=320,
            justify="left",
        ).pack(anchor="w")
        if not priced:
            tk.Label(self.costs, text="No finished route to price.", bg="white", fg=INK, font=("Segoe UI", 9)).pack(anchor="w")
            return
        highest = max(solver["cost"] for solver in priced)
        highest = max(highest, 0.001)
        for solver in priced:
            self.add_bar(
                self.costs,
                solver["name"],
                max(0.015, solver["cost"] / highest),
                SOLVER_COLORS.get(solver["name"], "#4da3ff"),
                f"{solver['cost']:.1f}",
            )
        cheapest = min(priced, key=lambda solver: solver["cost"])
        cheapest_cost = cheapest["cost"] or 0.001
        tk.Label(self.costs, text="Percent cost between solvers", bg="white", fg=INK, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(8, 0))
        tk.Label(
            self.costs,
            text=f"100% is {cheapest['name']}, the lowest finished cost. A longer bar costs more.",
            bg="white",
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=320,
            justify="left",
        ).pack(anchor="w")
        for solver in priced:
            percent = 100 * solver["cost"] / cheapest_cost
            if abs(percent - 100) < 0.05:
                percent_label = "100%"
            else:
                percent_label = f"{percent:.1f}%"
            self.add_bar(
                self.costs,
                solver["name"],
                max(0.015, solver["cost"] / highest),
                SOLVER_COLORS.get(solver["name"], "#4da3ff"),
                percent_label,
            )
        by_name = {solver["name"]: solver for solver in payload["solvers"]}
        baselines = []
        bound = by_name.get("Branch and bound")
        if bound and bound["cost"] is not None:
            baselines.append(bound)
        if payload.get("compare_brute_force"):
            brute = by_name.get("Brute force")
            if brute and brute["status"] != "timeout" and brute["cost"] is not None:
                baselines.append(brute)
        for baseline in baselines:
            tk.Label(
                self.costs,
                text=f"Percent from {baseline['name']}",
                bg="white",
                fg=INK,
                font=("Segoe UI", 11, "bold"),
            ).pack(anchor="w", pady=(8, 0))
            rows = []
            for solver in payload["solvers"]:
                gap = cost_gap(solver, baseline)
                if gap is not None:
                    rows.append((solver, gap))
            span = max((abs(gap) for _solver, gap in rows), default=1.0)
            span = max(span, 0.05)
            for solver, gap in rows:
                self.add_bar(
                    self.costs,
                    solver["name"],
                    max(0.015, abs(gap) / span),
                    SOLVER_COLORS.get(solver["name"], "#4da3ff"),
                    gap_phrase(gap),
                )
        tk.Label(self.costs, text="Cost of each path", bg="white", fg=INK, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(8, 0))
        depot = next(node for node in payload["nodes"] if node["depot"])
        by_id = {node["id"]: node for node in payload["nodes"]}
        for solver in payload["solvers"]:
            if not solver["routes"] or solver["cost"] is None:
                continue
            used = [(index, route) for index, route in enumerate(solver["routes"]) if route]
            if not used:
                continue
            tk.Label(self.costs, text=solver["name"], bg="white", fg=INK, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(4, 0))
            for index, route in used:
                length = path_cost(depot, by_id, route)
                share = 100 * length / solver["cost"] if solver["cost"] else 0
                tk.Label(
                    self.costs,
                    text=f"Vehicle {index + 1}: {length:.1f} ({share:.0f}% of this solver)",
                    bg="white",
                    fg=INK,
                    font=("Segoe UI", 9),
                    wraplength=320,
                    justify="left",
                ).pack(anchor="w")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
