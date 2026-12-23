"""Checks of a saved SUPREM-IV structure's mesh, shared by the mesh regressions: finite values, unique triangles of
positive area, mutual neighbours, and no overlapping horizontal or vertical boundary edges.

These functions were part of run_oxidation_perturbations.py, whose own deck is gone.
"""
from collections import defaultdict
import math


def audit(path):
    coordinates, regions, triangles = {}, set(), {}
    for line in path.read_text().splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "c":
            coordinates[int(p[1])] = tuple(map(float, p[2:4]))
        elif p[0] == "r":
            regions.add(int(p[1]))
        elif p[0] == "n":
            if not all(math.isfinite(float(x)) for x in p[3:]):
                raise ValueError(f"nonfinite solution at node record {p[1]}")
        elif p[0] == "t":
            tid = int(p[1])
            if tid in triangles:
                raise ValueError(f"duplicate triangle ID {tid}")
            triangles[tid] = (int(p[2]), tuple(map(int, p[3:6])),
                              tuple(map(int, p[6:9])))
    if not triangles:
        raise ValueError("no triangles")
    seen, edges, areas = set(), defaultdict(list), defaultdict(float)
    for tid, (region, vertices, neighbors) in triangles.items():
        if region not in regions or len(set(vertices)) != 3 or len(neighbors) != 3:
            raise ValueError(f"invalid triangle {tid}")
        key = tuple(sorted(vertices))
        if key in seen:
            raise ValueError(f"duplicate triangle {tid}")
        seen.add(key)
        a, b, c = [coordinates[v] for v in vertices]
        if not all(math.isfinite(x) for point in (a, b, c) for x in point):
            raise ValueError(f"nonfinite coordinates at {tid}")
        area = ((b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])) / 2
        if area <= 0:
            raise ValueError(f"nonpositive area at triangle {tid}: {area}")
        areas[region] += area
        for i in range(3):
            edge = tuple(sorted((vertices[(i+1) % 3], vertices[(i+2) % 3])))
            edges[edge].append((tid, neighbors[i]))
    for edge, owners in edges.items():
        if len(owners) == 2:
            (t, n), (u, m) = owners
            valid = n == u and m == t
        else:
            valid = len(owners) == 1 and owners[0][1] < 0
        if not valid:
            raise ValueError(f"invalid edge ownership/neighbors: {edge}: {owners}")
    # Distinct vertex IDs can describe overlapping exposed edges.  Topological
    # ownership and positive triangle areas do not catch that malformed surface.
    boundary_axis_overlap(coordinates, [edge for edge, owners in edges.items()
                                        if len(owners) == 1])
    return {"triangles": len(triangles), "area_by_region_um2": dict(areas)}


def boundary_axis_overlap(coordinates, boundary_edges):
    """Reject exactly collinear horizontal/vertical boundary edge overlap."""
    horizontal, vertical = defaultdict(list), defaultdict(list)
    for a, b in boundary_edges:
        x0, y0 = coordinates[a]
        x1, y1 = coordinates[b]
        if y0 == y1:
            horizontal[y0].append((min(x0, x1), max(x0, x1), a, b))
        if x0 == x1:
            vertical[x0].append((min(y0, y1), max(y0, y1), a, b))
    for axis, groups in (("horizontal", horizontal), ("vertical", vertical)):
        for ordinate, segments in groups.items():
            segments.sort()
            for i, first in enumerate(segments):
                for second in segments[i + 1:]:
                    if second[0] >= first[1]:
                        break
                    if min(first[1], second[1]) > second[0]:
                        raise ValueError(
                            f"overlapping {axis} boundary edges at {ordinate}: "
                            f"{first[2:]} and {second[2:]}")
