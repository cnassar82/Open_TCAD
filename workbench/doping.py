"""Material-aware point sampling of doping in a saved TCAD structure."""

import sys

from runner import ROOT

# As in the viewer: Donor, Acceptor and Net doping count all dopant (chemical concentrations, so an
# implant shows before an anneal activates it); Net active doping counts the active part only, what
# electrical extractions (junction depth, sheet resistance) use. A file that stores its own doping
# (Genius) gives that for both.
DOPING_COLUMNS = {
    "Donor": ("Nd[cm-3]", "Donor", "donor"),
    "Acceptor": ("Na[cm-3]", "Acceptor", "acceptor"),
    "Net doping": ("net_doping[cm-3]", "NetDoping", "net_doping"),
    "Net active doping": ("net_doping[cm-3]", "NetActive", "net_doping"),
}
NET_FIELDS = ("Net doping", "Net active doping")
DONORS = ("Arsenic", "Phosphorus", "Antimony", "Germanium", "Silicon", "Selenium", "Tin")
ACCEPTORS = ("Boron", "Aluminum", "Beryllium", "Carbon", "Magnesium", "Zinc")


def load_structure(path):
    viewer_path = str(ROOT / "suprem_viewer")
    if viewer_path not in sys.path:
        sys.path.insert(0, viewer_path)
    from suprem_viewer import read_structure

    return read_structure(path)


def sample_doping(structure, points, field):
    import numpy as np

    triangles = structure.triangles
    coords = structure.points[triangles]
    start = coords[:, 0]
    leg1 = coords[:, 1] - start
    leg2 = coords[:, 2] - start
    denominator = leg1[:, 0] * leg2[:, 1] - leg1[:, 1] * leg2[:, 0]
    valid = np.abs(denominator) > 1e-30
    point_fields = structure.point_fields or {}
    cell_fields = structure.cell_fields or {}
    columns = DOPING_COLUMNS.get(field, (field,))
    species = {name: i for i, name in enumerate(structure.solution_names)}

    def species_indices(names, active):
        first, second = ("Active", "") if active else ("", "Active")
        return [species.get(name + first, species.get(name + second)) for name in names
                if name + "Active" in species or name in species]

    active = field == "Net active doping"
    donor = species_indices(DONORS, active)
    acceptor = species_indices(ACCEPTORS, active)

    def weighted(values, weights):
        return float(np.dot(values, weights)) if np.all(np.isfinite(values)) else None

    def concentration(index, region, weights):
        for name in columns:
            if name in point_fields:
                return weighted(point_fields[name][triangles[index]], weights)
            if name in cell_fields:
                value = float(cell_fields[name][index])
                return value if np.isfinite(value) else None
        if field in NET_FIELDS and "Nd[cm-3]" in point_fields and "Na[cm-3]" in point_fields:
            nd, na = (point_fields[name][triangles[index]] for name in ("Nd[cm-3]", "Na[cm-3]"))
            return weighted(nd - na, weights)
        if region is None:
            return None
        nodes = [structure.solutions.get((int(node), region.material_id)) for node in triangles[index]]
        if any(value is None for value in nodes):
            return None
        signs = []
        if field == "Donor" or field in NET_FIELDS:
            signs.extend((i, 1) for i in donor)
        if field == "Acceptor" or field in NET_FIELDS:
            signs.extend((i, -1 if field in NET_FIELDS else 1) for i in acceptor)
        if field not in DOPING_COLUMNS and field in species:
            signs = [(species[field], 1)]
        if not signs and (field not in DOPING_COLUMNS or not (donor or acceptor)):
            return None
        return weighted([sum(node[i] * sign for i, sign in signs) for node in nodes], weights)

    rows = []
    for x, y in points:
        delta = np.array((x, y)) - start
        with np.errstate(divide="ignore", invalid="ignore"):
            u = (delta[:, 0] * leg2[:, 1] - delta[:, 1] * leg2[:, 0]) / denominator
            v = (leg1[:, 0] * delta[:, 1] - leg1[:, 1] * delta[:, 0]) / denominator
        w = 1 - u - v
        hits = np.flatnonzero(valid & (u >= -1e-10) & (v >= -1e-10) & (w >= -1e-10))
        if not len(hits):
            rows.append((x, y, "", None, "Outside mesh"))
            continue
        best = {}
        for index in hits:
            region = structure.regions.get(int(structure.triangle_regions[index]))
            label = region.material if region else "Unknown"
            value = concentration(index, region, [w[index], u[index], v[index]])
            if label not in best or best[label] is None:
                best[label] = value
        for material, value in best.items():
            rows.append((x, y, material, value, "OK" if value is not None else "Field unavailable"))
    return rows
