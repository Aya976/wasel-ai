"""map_tools.py : distances on the Wasel road map.

WHAT IS IN HERE?
    find_place(text)                              -> which place on the map an address means
    get_route_distance_km(pickup, destination)    -> km along the SHORTEST road route

The map itself is in map_data.json (traced from map1.dwg). To change the map later,
edit that file, or rewrite get_route_distance_km to call a real routing service.
No other file needs to know how distances are found.

No database, no AI, no internet needed.
"""
import heapq
import json
import math
import re
from pathlib import Path

_MAP = json.loads((Path(__file__).parent / "map_data.json").read_text(encoding="utf-8"))
PLACES = _MAP["places"]
KM_PER_UNIT = _MAP["km_per_unit"]


def _build_graph() -> dict:
    graph = {name: {} for name in _MAP["points"]}
    for road in _MAP["roads"]:
        line = [_MAP["points"][road["from"]], *road.get("via", []), _MAP["points"][road["to"]]]
        length = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
        graph[road["from"]][road["to"]] = length   # roads work in both directions
        graph[road["to"]][road["from"]] = length
    return graph


_GRAPH = _build_graph()


def _normalize(text: str) -> str:
    text = text.lower().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    text = re.sub("[أإآ]", "ا", text)
    return " ".join(text.split())


def find_place(text) -> str | None:
    """Return the place id ("N1".."N6"), or None if the text matches no place, or more than one."""
    if not isinstance(text, str):
        return None
    wanted = _normalize(text)
    matches = set()
    for place_id, place in PLACES.items():
        for alias in place["aliases"]:
            # (?!\d) so that "node 1" does not match "node 12"
            if re.search(re.escape(_normalize(alias)) + r"(?!\d)", wanted):
                matches.add(place_id)
    return matches.pop() if len(matches) == 1 else None


def _shortest_units(start: str, goal: str) -> float | None:
    """Dijkstra's shortest path, in map units."""
    queue, done = [(0.0, start)], set()
    while queue:
        so_far, point = heapq.heappop(queue)
        if point == goal:
            return so_far
        if point in done:
            continue
        done.add(point)
        for neighbour, length in _GRAPH[point].items():
            if neighbour not in done:
                heapq.heappush(queue, (so_far + length, neighbour))
    return None


def get_route_distance_km(pickup, destination) -> float | None:
    """km by road between two addresses, or None if either one is not on the map."""
    start, goal = find_place(pickup), find_place(destination)
    if start is None or goal is None:
        return None
    units = _shortest_units(start, goal)
    return None if units is None else round(units * KM_PER_UNIT, 1)
