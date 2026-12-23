"""Reusable process and electrical measurements for comparison and reports."""

from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path

KINDS = ("Doping point", "Doping cutline", "Junction depth", "Film thickness", "VT", "BVDSS",
         "Sheet resistance", "Transfer metric", "Bipolar metric")
# Scalars an ID–VGS transfer result holds (electrical.transfer_result), offered by "Transfer metric".
TRANSFER_METRICS = ("VT_V", "VT_lin_V", "SS_mV_dec", "DIBL_mV_V", "beta_A_V2", "gm_max_S", "Ion_A", "Ioff_A",
                    "VT_high_V", "gamma_vbs1_V05", "gamma_vbs2_V05", "gamma_vbs3_V05")
# Scalars of a Gummel result (electrical.gummel_result) and an IC–VCE family (electrical.family_result).
BIPOLAR_METRICS = ("beta_max", "beta_max_IC_A", "NF", "IS_A", "NE", "ISE_A", "beta", "IC_A", "VA_V")


@dataclass(frozen=True)
class Measurement:
    kind: str
    settings: tuple[str, ...]

    @classmethod
    def from_dict(cls, value):
        kind = value["kind"]
        settings = tuple(str(item) for item in value["settings"])
        if kind not in KINDS or len(settings) != len(FIELDS[kind]):
            raise ValueError("Invalid measurement type or settings.")
        spec = cls(kind, settings)
        spec.validate()
        return spec

    def as_dict(self):
        return {"kind": self.kind, "settings": list(self.settings)}

    def validate(self):
        settings = self.settings
        try:
            numbers = {
                "Doping point": 2, "Doping cutline": 4, "Junction depth": 3,
                "Film thickness": 1, "VT": 1, "BVDSS": 1, "Sheet resistance": 1, "Transfer metric": 0,
                "Bipolar metric": 0,
            }[self.kind]
            if not all(isfinite(float(value)) for value in settings[:numbers]):
                raise ValueError
            if self.kind in {"VT", "BVDSS"} and float(settings[0]) <= 0:
                raise ValueError
            if self.kind == "Junction depth" and float(settings[1]) >= float(settings[2]):
                raise ValueError
            if self.kind == "Sheet resistance":
                if settings[1] not in {"Si", "Poly"} or settings[2] not in {"n", "p"}:
                    raise ValueError
                if settings[3].strip().casefold() not in {"junction", "buried"} and not 0 < float(settings[3]) < 1e3:
                    raise ValueError
            if self.kind == "Transfer metric" and settings[0] not in TRANSFER_METRICS:
                raise ValueError
            if self.kind == "Bipolar metric" and settings[0] not in BIPOLAR_METRICS:
                raise ValueError
            if self.kind == "Doping cutline":
                if tuple(map(float, settings[:2])) == tuple(map(float, settings[2:4])):
                    raise ValueError
                if not 2 <= int(settings[5]) <= 2000 or settings[6] not in {"linear", "log"}:
                    raise ValueError
            if any(not item.strip() or any(char in item for char in "\n\r\x00") for item in settings):
                raise ValueError
        except (ValueError, OverflowError):
            raise ValueError("Enter finite coordinates, a positive current criterion, a valid nonzero cut "
                             "(2–2000 samples and linear or log scale), a sheet-resistance layer (Si or Poly, "
                             "n or p, depth in µm or 'junction'), or a known transfer metric.") from None

# Each entry contains the field label and its initial value.
FIELDS = {
    "Doping point": (("X (µm)", "1"), ("Y (µm)", "0.1"), ("Field", "NetDoping")),
    "Doping cutline": (("X start (µm)", "1"), ("Y start (µm)", "0"), ("X end (µm)", "1"),
                       ("Y end (µm)", "1"), ("Field", "NetDoping"), ("Samples", "200"),
                       ("Scale", "linear")),
    "Junction depth": (("X (µm)", "1"), ("Depth search top Y (µm)", "0"),
                       ("Depth search bottom Y (µm)", "1")),
    "Film thickness": (("X (µm)", "1"), ("Material", "SiO2")),
    "VT": (("Threshold |ID| criterion (A)", "1e-7"),),
    "BVDSS": (("Breakdown |ID| criterion (A)", "2.5e-4"),),
    "Sheet resistance": (("X (µm)", "1"), ("Material (Si or Poly)", "Si"), ("Carrier type (n or p)", "n"),
                         ("Depth (µm, 'junction' or 'buried')", "junction")),
    "Transfer metric": (("Metric", "SS_mV_dec"),),
    "Bipolar metric": (("Metric", "beta_max"),),
}

Q = 1.602e-19


def caughey_thomas(total, electrons):
    """Bulk Si mobility (cm2/Vs, 300 K) at total ionized doping total (cm-3)."""
    if electrons:
        return 65 + 1265 / (1 + (total / 8.5e16) ** 0.72)
    return 47.7 + 447.3 / (1 + (total / 6.3e16) ** 0.76)


def vertical_spans(structure, x, material):
    """[(y_top, y_bottom)] where the vertical line at x crosses each triangle of the material.

    The material's top at x is the smallest of these, exactly on the line: the highest vertex of a
    triangle that merely spans x lies off the line, and an interface that is not perfectly flat
    (1e-5 um steps after a remesh) would put a sample "just below the top" in the layer above.
    """
    points, triangles = structure.points, structure.triangles
    spans = []
    for t, r in zip(triangles, structure.triangle_regions):
        if structure.regions[int(r)].material != material:
            continue
        corners = points[t]
        if not corners[:, 0].min() <= x <= corners[:, 0].max():
            continue
        ys = []
        for i in range(3):
            (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % 3]
            if x0 == x1:
                if x0 == x:
                    ys += [y0, y1]
            elif min(x0, x1) <= x <= max(x0, x1):
                ys.append(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
        if ys:
            spans.append((min(ys), max(ys)))
    return spans


def equilibrium_carriers(y_cm, net):
    """Electron and hole densities (cm-3) at zero bias on a 1D doping profile: Poisson's equation with
    Boltzmann carriers at 300 K (n_i 1e10 cm-3), charge neutral at both ends.  y in cm, net = N_D - N_A."""
    import numpy as np
    from scipy.linalg import solve_banded
    eps, vt, ni = 11.7 * 8.854e-14, 0.025852, 1.0e10
    h = np.diff(y_cm)
    keep = np.r_[True, h > 0]
    y_cm, net = y_cm[keep], net[keep]
    h = np.diff(y_cm)
    phi = vt * np.arcsinh(net / (2 * ni))
    half = 0.5 * (np.r_[h[0], h] + np.r_[h, h[-1]])
    band = np.zeros((3, len(phi)))
    for _ in range(200):
        u = np.clip(phi / vt, -80.0, 80.0)   # e^80 ~ 6e34: far above any doping, far below overflow
        n, p = ni * np.exp(u), ni * np.exp(-u)
        f = np.zeros_like(phi)
        f[1:-1] = eps * ((phi[2:] - phi[1:-1]) / h[1:] - (phi[1:-1] - phi[:-2]) / h[:-1]) \
            + Q * (p - n + net)[1:-1] * half[1:-1]
        band[1, 1:-1] = -eps * (1 / h[1:] + 1 / h[:-1]) - Q * (p + n)[1:-1] / vt * half[1:-1]
        band[0, 2:], band[2, :-2] = eps / h[1:], eps / h[:-1]
        band[1, 0] = band[1, -1] = 1.0
        step = np.clip(solve_banded((1, 1), band, -f), -0.2, 0.2)   # damped: at most 0.2 V a Newton step
        phi += step
        if np.abs(step).max() < 1e-9:
            break
    else:
        # an unconverged potential gives wrong carriers, so a wrong pinch Rs: report it, not a number
        if np.abs(step).max() >= 1e-6:
            raise ValueError(f"Zero-bias Poisson solve did not converge (last step {np.abs(step).max():.2g} V).")
    u = np.clip(phi / vt, -80.0, 80.0)
    n, p = ni * np.exp(u), ni * np.exp(-u)
    if not keep.all():
        n, p = np.interp(np.arange(len(keep)), np.flatnonzero(keep), n), np.interp(np.arange(len(keep)), np.flatnonzero(keep), p)
    return n, p


def sheet_resistance(structure, x, material, carrier, depth):
    """Rs (ohm/sq) = 1 / (q int N_net mu dy) of the layer of one carrier type at x, from the active doping.

    The layer starts at the top of the material at x and ends at depth (um below that top) or, with
    depth "junction", at the first sign change of the net active doping.  With depth "buried" it is
    the first layer of that carrier type below the top layer, between its two junctions (a bipolar
    base under the emitter: the pinch resistor), and it conducts with its mobile carriers at zero bias
    (equilibrium_carriers), as a pinch resistor is measured: both junctions deplete a lightly doped base,
    which the net doping alone would count.  Bulk Caughey-Thomas mobility, so for poly it is a lower
    bound (no grain-boundary scattering).
    """
    import numpy as np
    from suprem_viewer import sample_line_profile

    spans = vertical_spans(structure, x, material)
    if not spans:
        raise ValueError(f"No {material} at x = {x:g} um.")
    top, bottom = min(a for a, _ in spans), max(b for _, b in spans)
    if depth not in {"junction", "buried"}:
        bottom = min(bottom, top + float(depth))
    y = np.linspace(top + 1e-5, bottom - 1e-5, 4000)

    def field(name):
        if name not in structure.fields:
            return np.zeros_like(y)
        return np.nan_to_num(sample_line_profile(structure, name, False, x, y[0], x, y[-1], len(y))[1])

    donors = field("PhosphorusActive") + field("ArsenicActive") + field("AntimonyActive")
    acceptors = field("BoronActive")
    electrons = carrier == "n"
    net = donors - acceptors if electrons else acceptors - donors
    inside = net > 0
    if depth == "buried":
        start = np.where(~inside)[0]   # the top layer is the other type; the buried layer follows it
        start = np.where(inside[start[0]:])[0] + start[0] if len(start) else np.array([], dtype=int)
        if not len(start) or start[0] == 0:
            raise ValueError(f"No buried {carrier}-type layer in the {material} at x = {x:g} um.")
        inside[:start[0]] = False
        outside = np.where(~inside[start[0]:])[0] + start[0]
        if len(outside):
            inside[outside[0]:] = False
        layer_top = float(y[start[0]])
    elif depth == "junction":
        outside = np.where(~inside)[0]
        if len(outside):
            inside[outside[0]:] = False
    if not inside.any():
        raise ValueError(f"No {carrier}-type layer at the top of the {material} at x = {x:g} um.")
    carriers = net
    if depth == "buried":
        electrons_eq, holes_eq = equilibrium_carriers((y - top) * 1e-4, donors - acceptors)
        carriers = electrons_eq if electrons else holes_eq
    conductance = np.trapezoid(np.where(inside, Q * carriers * caughey_thomas(donors + acceptors, electrons), 0),
                               (y - top) * 1e-4)
    return float(1 / conductance), layer_top if depth == "buried" else float(top), float(y[inside][-1])


def evaluate(spec, path, *, structure=None):
    """Return column names and rows. Include status rows for unresolved metrics."""
    kind, values = spec.kind, spec.settings
    if kind in {"VT", "BVDSS"}:
        from curves import read_table
        from electrical import MEASUREMENTS, breakdown, threshold

        meta = json.loads(path.read_text(encoding="utf-8"))
        expected = MEASUREMENTS[1] if kind == "VT" else MEASUREMENTS[2]
        if meta.get("kind") != expected or len(meta.get("curves", [])) != 1:
            raise ValueError(f"Choose a {expected} measurement JSON with one saved curve.")
        filename = meta["curves"][0]["file"]
        if Path(filename).name != filename:
            raise ValueError("Invalid curve filename in measurement metadata.")
        meta["criterion_A"] = float(values[0])
        extract = threshold if kind == "VT" else breakdown
        result = extract(*read_table(path.parent / filename), meta)
        return (f"{kind} (V)", "Criterion (A)", "Status"), [
            (result.get(kind + "_V", ""), meta["criterion_A"], result["status"])
        ]

    if kind in {"Transfer metric", "Bipolar metric"}:
        from electrical import BIPOLAR, MEASUREMENTS

        meta = json.loads(path.read_text(encoding="utf-8"))
        accepted = (MEASUREMENTS[1],) if kind == "Transfer metric" else tuple(BIPOLAR)
        if meta.get("kind") not in accepted:
            raise ValueError(f"Choose a {' or '.join(accepted)} measurement JSON.")
        value = (meta.get("result") or {}).get(values[0])
        status = "OK" if isinstance(value, (int, float)) else "Not in this result"
        return (values[0], "Status"), [(value if status == "OK" else "", status)]

    from doping import load_structure, sample_doping
    if structure is None:
        structure = load_structure(path)
    if kind == "Sheet resistance":
        x, material, carrier, depth = values
        try:
            rs, top, end = sheet_resistance(structure, float(x), material, carrier, depth.strip().casefold())
        except ValueError as error:
            return ("Rs (ohm/sq)", "Layer top Y (µm)", "Layer bottom Y (µm)", "Status"), [("", "", "", str(error))]
        return ("Rs (ohm/sq)", "Layer top Y (µm)", "Layer bottom Y (µm)", "Status"), [(rs, top, end, "OK")]
    from suprem_viewer import material_thickness_rows, sample_line_profile
    if kind == "Doping point":
        x, y, field = values
        field = {"netdoping": "Net doping", "netactive": "Net active doping"}.get(field.casefold().replace(" ", ""), field)
        return ("X (µm)", "Y (µm)", "Material", field, "Status"), sample_doping(
            structure, [(float(x), float(y))], field
        )
    if kind == "Doping cutline":
        import numpy as np

        field = {"netdoping": "NetDoping", "netactive": "NetActive"}.get(values[4].casefold().replace(" ", ""), values[4])
        if field not in structure.fields or field == "Material":
            raise ValueError(f"{field} is not a saved scalar field.")
        distance, samples, _, _, label = sample_line_profile(
            structure, field, values[6] == "log", *map(float, values[:4]), int(values[5])
        )
        if not np.isfinite(samples).any():
            raise ValueError("The cutline has no finite samples at these coordinates.")
        return ("Distance (µm)", label), list(zip(distance.tolist(), samples.tolist()))

    x = float(values[0])
    layers = material_thickness_rows(structure, [x])
    if kind == "Film thickness":
        material = values[1]
        matches = [(row["material"], row["top_y_um"], row["bottom_y_um"], row["thickness_um"], "OK")
                   for row in layers if row["material"].casefold() == material.casefold()]
        return ("Material", "Top Y (µm)", "Bottom Y (µm)", "Thickness (µm)", "Status"), (
            matches or [(material, "", "", "", "No matching film at this X")]
        )

    import numpy as np

    # Follow crystalline-silicon intervals with the material-aware point sampler.
    search_top, search_bottom = map(float, values[1:3])
    crossings = []
    for layer in sorted(layers, key=lambda row: row["top_y_um"]):
        if layer["material_id"] != 3:
            continue
        surface = layer["top_y_um"]
        lo, hi = max(surface, search_top), min(layer["bottom_y_um"], search_bottom)
        if hi <= lo:
            continue

        def sample(points):
            rows = sample_doping(structure, [(x, float(y)) for y in points], "Net active doping")
            return {row[1]: row[3] for row in rows if row[2] == layer["material"] and row[3] is not None}

        ys = np.linspace(lo, hi, 201).tolist()
        dopants = sample(ys)
        previous = None
        for y in ys:
            net = dopants.get(y)
            if net is None:
                previous = None
            elif net != 0:
                if previous and (previous[1] < 0) != (net < 0):
                    previous_y, previous_net = previous
                    crossing = previous_y - previous_net * (y - previous_y) / (net - previous_net)
                    crossings.append((crossing, crossing - surface, "Estimated from a sampled sign change"))
                previous = y, net
    return ("Junction Y (µm)", "Depth below silicon surface (µm)", "Status"), (
        crossings or [("", "", "No silicon sign change resolved in the sampled interval")]
    )


def matches_artifact(spec, path):
    return path.name.endswith(".measurement.json") if spec.kind in {"VT", "BVDSS", "Transfer metric", "Bipolar metric"} else (
        path.suffix.lower() in {".str", ".vtu"}
    )


def cell(value):
    if isinstance(value, float):
        return f"{value:.8g}" if isfinite(value) else ""
    return str(value)


SCALAR_INDEX = {"Doping point": 3, "Film thickness": 3, "Junction depth": 1, "VT": 0, "BVDSS": 0,
                "Sheet resistance": 0, "Transfer metric": 0, "Bipolar metric": 0}


def response_recipe(entry):
    from electrical import PREFIX

    name = entry["name"]
    artifact = Path(entry["artifact"])
    spec = Measurement.from_dict(entry["recipe"])
    if not PREFIX.fullmatch(name):
        raise ValueError("Use a response name starting with a letter or underscore.")
    if not artifact.parts or artifact.is_absolute() or ".." in artifact.parts or not matches_artifact(spec, artifact):
        raise ValueError("Use a case-relative structure or electrical measurement JSON that matches the recipe.")
    if spec.kind not in SCALAR_INDEX:
        raise ValueError("Use the checkpoint measurement dialog to compare cutlines. DOE responses are scalar.")
    return name, artifact, spec


def evaluate_response(entry, directory):
    name, artifact, spec = response_recipe(entry)
    path = (directory / artifact).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise ValueError("The response output file must be inside the case directory.")
    columns, rows = evaluate(spec, path)
    values = [row[SCALAR_INDEX[spec.kind]] for row in rows if
              isinstance(row[SCALAR_INDEX[spec.kind]], (int, float)) and isfinite(row[SCALAR_INDEX[spec.kind]])]
    result = {"columns": columns, "rows": rows}
    if len(values) == 1:
        result.update(value=values[0], status="measured")
    else:
        result["status"] = "multiple_values" if values else (rows[0][-1] if rows else "no_data")
    return name, result
