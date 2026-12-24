"""2.5D wafers of the wafer fab: 2D cuts of one cell joined into one 3D device before the tests.

A 2.5D device of layout/devices.json names the cuts it joins instead of a line or a rectangle:

    "nmos_25d": {"cell": "NMOS_2X2", "join": {"base": "nmos_xy", "cuts": ["nmos_zy", "nmos_sd_zy"]},
                 "width_um": 2.0}

The base cut runs along the channel (source, gate, drain): its device mesh is extruded across the
width (extrude_3d) and gives the contacts. Each width cut crosses it at right angles and shapes the
device across the width where it applies, relative to itself at the crossing, so that Z = 0 stays the
2D base device: it sits with its silicon surface at Z = 0 on the base's surface (align "surface"),
its oxide is carved into the silicon where its own surface has dropped by more than "recess" (LOCOS
bird's beak, field oxide under the poly), and its doping changes the base's as it changes from Z = 0
(blend "scale": a S/D that ends at the active edge falls off, the channel stop is added).

Everything the extruder needs follows from where the lines sit on the cell (plan_join):

- a width cut's Z axis starts at the base line and points to its far end (origin_shift, mirror);
- the device spans Z = 0 (the base line, a symmetry plane: the base cut runs down the middle of the
  channel) to the shortest width cut's end; the active edge is at half_width (width_um / 2);
- a width cut applies along the base where a width line drawn there crosses the same masks at the
  same places as the cut does (least mismatch, and better than no cut; ties to the nearest): the
  gate cut takes the poly span, the S/D cut both sides. Stretches no cut matches (field oxide at
  the ends) are extruded as they are.

"extrude" in the entry changes the defaults (EXTRUDE_KEYS). In the wafer fab a 2.5D wafer runs its
width cuts as wafers of their own with the same choices (inputs), and one assembly node below the
base cut's last node joins them: the handoff (regrid device) per cut, the export, the extrusion
(this file run as a script on the case folder's job.json), and the Genius header of the mesh.
Its tests then run as a 3D wafer's do (fab_3d.test_decks).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

ROW_ID = "assembly"
TITLE = "2.5D assembly"
KIND = "assembly"
DIM = 2.5
KEY_VERSION = 1
MESH_DIR = "device3d"              # as fab_3d: the 3D tests read device3d/device.inp and device.tif3d
MESH = "device.tif3d"
JOB = "job.json"
EXTRUDE_KEYS = {"half_width": float, "dy_step": float, "dz_max": float, "recess": float, "blend": str,
                "carve": bool, "crop_x": list, "y_max": float, "x_ranges": dict}
BLENDS = ("scale", "max", "add", "replace")
DEFAULTS = {"dy_step": 0.02, "dz_max": 0.5, "recess": 0.005, "blend": "scale", "carve": True}
SMALL = 1e-6
MERGE_DZ = 0.02                    # µm: Z planes of different width cuts closer than this become one


def is_joined(spec) -> bool:
    return isinstance(spec, dict) and isinstance(spec.get("join"), dict) and "cut" not in spec and "window" not in spec


def members(spec: dict) -> list[str]:
    """[base, *width cuts] of a 2.5D device entry."""
    join = spec.get("join") or {}
    return [join.get("base"), *(join.get("cuts") or [])]


def check_join(devices: dict, name: str, spec: dict) -> None:
    """ValueError when the join does not name a base cut and optional width cuts of the same cell."""
    join = spec.get("join")
    if not isinstance(join, dict) or not isinstance(join.get("base"), str) or not isinstance(join.get("cuts", []), list):
        raise ValueError(f"{name}: \"join\" needs a \"base\" cut and a list of width \"cuts\".")
    names = members(spec)
    if len(set(names)) != len(names):
        raise ValueError(f"{name}: a cut is named twice.")
    for member in names:
        entry = devices.get(member)
        if not isinstance(entry, dict) or "cut" not in entry:
            raise ValueError(f"{name}: {member!r} is not a 2D cut of this layout.")
        if entry.get("cell") != devices[names[0]].get("cell"):
            raise ValueError(f"{name}: {member} is on cell {entry.get('cell')}, the base cut on "
                             f"{devices[names[0]].get('cell')}: join cuts of one cell.")


def check_extrude(raw, device: str) -> dict:
    """An "extrude" entry, checked (ValueError says what is wrong)."""
    if not isinstance(raw, dict):
        raise ValueError(f"{device}: \"extrude\" must be an object.")
    out = {}
    for key, value in raw.items():
        kind = EXTRUDE_KEYS.get(key)
        if kind is None:
            raise ValueError(f"{device}: \"extrude\" has no setting {key!r} (settings: {', '.join(EXTRUDE_KEYS)}).")
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if kind is float and (not number or value <= 0):
            raise ValueError(f"{device}: extrude {key} must be a positive number (µm).")
        if kind is int and (not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 40):
            raise ValueError(f"{device}: extrude {key} must be a whole number from 1 to 40.")
        if kind is bool and not isinstance(value, bool):
            raise ValueError(f"{device}: extrude {key} must be true or false.")
        if key == "blend" and value not in BLENDS:
            raise ValueError(f"{device}: extrude blend must be one of {', '.join(BLENDS)}.")
        if kind is list and not _span(value):
            raise ValueError(f"{device}: extrude {key} must be [low, high] in µm (base cut X).")
        if key == "x_ranges" and not (isinstance(value, dict) and all(
                isinstance(v, list) and v and all(_span(r) for r in v) for v in value.values())):
            raise ValueError(f"{device}: extrude x_ranges must map a width cut to [[low, high], ...] in µm.")
        out[key] = value
    return out


def _span(value) -> bool:
    return (isinstance(value, list) and len(value) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value) and value[0] < value[1])


def extrude_options(layout: Path, device: str) -> dict:
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    return check_extrude(((data.get("devices") or {}).get(device) or {}).get("extrude") or {}, device)


# ---- where the cuts sit

def _cell(devices_file: Path, data: dict, name: str):
    """The GDS cell of a device (as maskdeck.layout_of finds it)."""
    from device_specs import library

    spec = data["devices"][name]
    gds = Path(devices_file).parent / (spec.get("gds") or data.get("gds") or "")
    if not gds.is_file():
        raise ValueError(f"GDS file not found for {name}: {gds}")
    lib = library(gds)
    cells = {cell.name: cell for cell in lib.cells}
    cell = spec.get("cell") or (lib.top_level()[0].name if lib.top_level() else None)
    if cell not in cells:
        raise ValueError(f"{gds.name}: no cell {cell!r}")
    return cells[cell]


def _profile(cell, layer_map: dict, start, direction, length: float) -> dict:
    """The masks along a line of the cell from `start` along `direction`: {mask: [(lo, hi)]}."""
    from runner import maskdeck

    end = (start[0] + direction[0] * length, start[1] + direction[1] * length)
    out = {}
    for mask, (layer, datatype) in layer_map.items():
        _, spans = maskdeck.section(cell.get_polygons(layer=layer, datatype=datatype), start, end)
        out[mask] = _merge([(max(0.0, float(lo)), min(length, float(hi))) for lo, hi in spans if hi > 0 and lo < length])
    return out


def _merge(spans):
    out = []
    for lo, hi in sorted(spans):
        if out and lo <= out[-1][1] + SMALL:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        elif hi - lo > SMALL:
            out.append((lo, hi))
    return out


def _covered(spans) -> float:
    return sum(hi - lo for lo, hi in spans)


def _mismatch(a: dict, b: dict) -> float:
    """µm of Z where two mask profiles differ, summed over the masks."""
    total = 0.0
    for mask in set(a) | set(b):
        x, y = a.get(mask, []), b.get(mask, [])
        both = _covered([(max(p, r), min(q, t)) for p, q in x for r, t in y if min(q, t) > max(p, r)])
        total += _covered(x) + _covered(y) - 2 * both
    return total


def _uniform(profile: dict, length: float) -> dict:
    """The profile the base cut alone gives: every mask as it is at Z = 0, all the way across."""
    return {m: [(0.0, length)] if spans and spans[0][0] <= SMALL else [] for m, spans in profile.items()}


def _at(x0, y0, ux, uy, s):
    return (x0 + ux * s, y0 + uy * s)


def plan_join(devices_file: Path, data: dict, device: str, layer_map: dict) -> dict:
    """Where the width cuts of a 2.5D device go on its base cut (module docstring): {base, origin,
    length, half_width, z_max, cuts: [{name, crossing, z_len, origin_shift, mirror, ranges, auto}],
    unmatched: [[lo, hi]], notes}. X values are base mesh coordinates (distance along the base cut
    plus its origin). ValueError says what does not fit."""
    from runner import maskdeck

    devices = data.get("devices") or {}
    spec = devices.get(device)
    if not is_joined(spec):
        raise ValueError(f"{device} is not a 2.5D device (no \"join\").")
    check_join(devices, device, spec)
    options = check_extrude(spec.get("extrude") or {}, device)
    base, *cuts = members(spec)
    (bx0, by0), (bx1, by1) = devices[base]["cut"]
    length = math.hypot(bx1 - bx0, by1 - by0)
    ux, uy = (bx1 - bx0) / length, (by1 - by0) / length
    base_layout = maskdeck.layout_of(devices_file, data, base, layer_map)
    origin = base_layout.origin
    notes = []
    placed = []
    for name in cuts:
        (cx0, cy0), (cx1, cy1) = devices[name]["cut"]
        clen = math.hypot(cx1 - cx0, cy1 - cy0)
        vx, vy = (cx1 - cx0) / clen, (cy1 - cy0) / clen
        if abs(ux * vx + uy * vy) > 1e-3:
            raise ValueError(f"{device}: the width cut {name} is not at right angles to the base cut {base}.")
        d0 = ux * (cy0 - by0) - uy * (cx0 - bx0)        # signed distances of its ends from the base line
        d1 = ux * (cy1 - by0) - uy * (cx1 - bx0)
        u0 = d0 / (d0 - d1) * clen if d0 != d1 else 0.0  # where it crosses, along the width cut
        crossing = ux * (cx0 + u0 * vx - bx0) + uy * (cy0 + u0 * vy - by0)
        if not -SMALL <= crossing <= length + SMALL:
            raise ValueError(f"{device}: the width cut {name} does not cross the base cut {base} "
                             f"(it meets its line {crossing:.3g} µm from the base cut's start).")
        far_end = abs(d1) >= abs(d0)
        if d0 * d1 < -SMALL * SMALL:
            notes.append(f"{name} crosses the base cut: its longer side ({max(abs(d0), abs(d1)):g} µm) is used.")
        cut_layout = maskdeck.layout_of(devices_file, data, name, layer_map)
        placed.append({"name": name, "crossing": origin + crossing, "s": crossing,
                       "z_len": abs(d1 if far_end else d0),
                       "origin_shift": cut_layout.origin + u0, "mirror": not far_end,
                       "side": 1 if (d1 if far_end else d0) > 0 else -1,
                       "dir": (vx, vy) if far_end else (-vx, -vy)})
    if not placed:
        overrides = options.get("x_ranges") or {}
        if overrides:
            raise ValueError(f"{device}: extrude x_ranges names {', '.join(sorted(overrides))}, which it does not join.")
        width = spec.get("width_um", devices[base].get("width_um"))
        half = options.get("half_width") or (float(width) / 2 if isinstance(width, (int, float)) and width > 0 else None)
        if not half:
            raise ValueError(f"{device}: give \"width_um\" (the drawn channel width) or extrude half_width.")
        return {"base": base, "origin": origin, "length": length, "half_width": half, "z_max": half,
                "cuts": [], "unmatched": [[origin, origin + length]],
                "contact_z": [[float(origin), float(origin + length), float(half)]],
                "notes": notes, "options": {**DEFAULTS, **options}}
    if len({p["side"] for p in placed}) > 1:
        notes.append("The width cuts go to both sides of the base cut: each is mapped to Z ≥ 0 "
                     "(the device is taken as mirror symmetric about the base cut).")
    # which width cut applies along the base: at each stretch between mask edges, the one whose masks
    # across the width match those of a width line drawn there best (or the base alone, if no cut
    # beats it); ties go to the nearest cut
    z_max = min(p["z_len"] for p in placed)
    cell = _cell(devices_file, data, base)
    for p in placed:
        p["profile"] = _profile(cell, layer_map, _at(bx0, by0, ux, uy, p["s"]), p["dir"], z_max)
    edges = sorted({0.0, length, *(min(max(v, 0.0), length) for spans in base_layout.layers.values()
                                   for lo, hi in spans for v in (lo, hi))})
    assigned, contact_z = [], []
    for a, b in zip(edges, edges[1:]):
        if b - a <= SMALL:
            continue
        mid = (a + b) / 2
        best, alone = None, None
        for p in placed:
            here = _profile(cell, layer_map, _at(bx0, by0, ux, uy, mid), p["dir"], z_max)
            if p is placed[0]:
                contact_z.append([float(origin + a), float(origin + b), float(_first_edge(here, z_max))])
            plain = _mismatch(here, _uniform(here, z_max))
            alone = plain if alone is None else min(alone, plain)
            score = (round(_mismatch(here, p["profile"]), 6), 0.0 if a <= p["s"] <= b else min(abs(p["s"] - a), abs(p["s"] - b)))
            if best is None or score < best[0]:
                best = (score, p["name"])
        name = best[1] if best and best[0][0] < alone - SMALL else None
        if assigned and assigned[-1][2] == name and abs(assigned[-1][1] - a) <= SMALL:
            assigned[-1][1] = b
        else:
            assigned.append([a, b, name])
    overrides = options.get("x_ranges") or {}
    unknown = sorted(set(overrides) - set(cuts))
    if unknown:
        raise ValueError(f"{device}: extrude x_ranges names {', '.join(unknown)}, which it does not join.")
    for p in placed:
        p["auto"] = p["name"] not in overrides
        p["ranges"] = ([[float(lo), float(hi)] for lo, hi in overrides[p["name"]]] if p["name"] in overrides else
                       [[origin + a, origin + b] for a, b, n in assigned if n == p["name"]])
        if not p["ranges"]:
            notes.append(f"{p['name']} matches no stretch of the base cut (its masks differ everywhere): unused. "
                         f"Set its X range under Advanced.")
        del p["profile"], p["s"], p["dir"]
    unmatched = [[origin + a, origin + b] for a, b, n in assigned if n is None]
    width = spec.get("width_um", devices[base].get("width_um"))
    half = options.get("half_width") or (float(width) / 2 if isinstance(width, (int, float)) and width > 0 else None)
    if not half:
        raise ValueError(f"{device}: give \"width_um\" (the drawn channel width) or extrude half_width.")
    if z_max <= half + SMALL:
        raise ValueError(f"{device}: the width cuts end {z_max:g} µm from the base cut, inside the active edge "
                         f"(half the width, {half:g} µm). Draw them out past the active area.")
    return {"base": base, "origin": origin, "length": length, "half_width": half, "z_max": z_max,
            "cuts": placed, "unmatched": unmatched, "contact_z": contact_z, "notes": notes,
            "options": {**DEFAULTS, **options}}


def _first_edge(profile: dict, z_max: float) -> float:
    """The first Z (> 0) where a mask begins or ends along a width line: how far across the width the
    base cut's masks, and so its contacts, hold."""
    edges = [v for spans in profile.values() for lo, hi in spans for v in (lo, hi) if SMALL < v < z_max - SMALL]
    return min(edges, default=z_max)


def z_planes(plan: dict, specs=(), contact_x=()) -> list[float]:
    """The Z planes of the joined mesh: those that follow each width cut's surface
    (extrude_3d.surface_planes: every dy_step of surface drop, more as it deepens), merged where
    closer than MERGE_DZ, one where each contact (on silicon, at X in contact_x) ends across the
    width, and gaps wider than dz_max split evenly."""
    from extrude_3d import surface_planes

    o, z_max = plan["options"], plan["z_max"]
    reach = contact_limit(plan)
    ends = {round(z, 6) for z in map(reach, contact_x) if SMALL < z < z_max - SMALL}
    found = {round(z, 6) for spec in specs for z in surface_planes(spec, z_max, o["dy_step"], math.inf)}
    merged = []
    for z in sorted({0.0, z_max, *found}):
        if not merged or z - merged[-1] >= MERGE_DZ:
            merged.append(z)
    merged[-1] = z_max
    merged = sorted({*(z for z in merged if all(abs(z - e) >= MERGE_DZ for e in ends) or z in (0.0, z_max)), *ends})
    planes = [0.0]
    for z in merged[1:]:                      # gaps wider than dz_max get evenly spaced planes
        n = max(1, math.ceil((z - planes[-1]) / o["dz_max"] - SMALL))
        planes += [planes[-1] + (z - planes[-1]) * i / n for i in range(1, n)] + [z]
    return planes


def contact_limit(plan: dict):
    """x -> how far across the width a contact on silicon reaches there (plan["contact_z"])."""
    spans = plan.get("contact_z") or []

    def limit(x: float) -> float:
        for lo, hi, z in spans:
            if lo - SMALL <= x <= hi + SMALL:
                return z
        return plan["z_max"]

    return limit


def plan_lines(plan: dict, device: str) -> list[str]:
    """The plan in words, for the Devices dialog preview."""
    o = plan["options"]
    lines = [f"{device}: 2.5D, base cut {plan['base']} (X {plan['origin']:g} to {plan['origin'] + plan['length']:g} µm), "
             f"width Z 0 to {plan['z_max']:g} µm, active edge at Z = {plan['half_width']:g} µm"]
    if not plan["cuts"]:
        lines.append(f"  uniform extrusion (no width cuts): base cut extruded across Z 0–{plan['z_max']:g} µm "
                     f"(planes at most {o['dz_max']:g} µm apart)")
    else:
        for cut in plan["cuts"]:
            spans = ", ".join(f"{lo:g}–{hi:g}" for lo, hi in cut["ranges"]) or "nowhere"
            lines.append(f"  {cut['name']:<14} crosses at X {cut['crossing']:g} · applies X {spans}"
                         + ("" if cut["auto"] else " (set by hand)"))
        for lo, hi in plan["unmatched"]:
            lines.append(f"  {'(base only)':<14} X {lo:g}–{hi:g}: no width cut matches, extruded as it is")
        lines.append(f"  Z planes follow the width cuts' silicon surface: one per {o['dy_step'] * 1000:g} nm of drop "
                     f"(more as it deepens), at most {o['dz_max']:g} µm apart; blend {o['blend']}, oxide carved: "
                     f"{'yes, ' + format(o['recess'] * 1000, 'g') + ' nm below the surface' if o['carve'] else 'no'}")
        holes = [f"X {lo:g}–{hi:g} to Z {z:g}" for lo, hi, z in plan.get("contact_z") or [] if z < plan["half_width"] - SMALL]
        lines.append("  contacts on silicon reach across the width as far as the masks under them hold: "
                     + (", ".join(holes) + " (contact holes), else the active edge" if holes else "the active edge"))
    if o.get("crop_x"):
        lines.append(f"  mesh cropped to X {o['crop_x'][0]:g}–{o['crop_x'][1]:g} µm")
    lines += [f"  note: {note}" for note in plan["notes"]]
    lines.append("")
    return lines


def layer_map_of(deck_text: str) -> dict:
    from runner import maskdeck
    return {n: layer.gds for n, layer in maskdeck.parse_layers(deck_text).items()}


def plan_for(layout: Path, deck_text: str, device: str) -> dict:
    layout = Path(layout)
    return plan_join(layout, json.loads(layout.read_text(encoding="utf-8")), device, layer_map_of(deck_text))


# ---- keys

def source_identity() -> str:
    """The code an assembly runs: this file, the extruder and the device meshing and contacts of its 2D cuts (a change
    re-runs assemblies)."""
    parts = []
    for name in ("fab_25d.py", "extrude_3d.py", "implant_study.py", "contact_export.py"):
        parts.append(hashlib.sha256((HERE / name).read_bytes()).hexdigest())
    return "\n".join(parts)


def assembly_key(base_key: str, member_keys: dict, plan: dict, genius_text: str | None) -> str:
    """The node key of one assembly: the members' last process nodes, the join as planned, the
    Genius file (its contacts and physics go into the mesh header) and the code."""
    payload = json.dumps([KEY_VERSION, ROW_ID, base_key, sorted(member_keys.items()), plan, genius_text or "",
                          source_identity()], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


# ---- the Genius header of the joined mesh

def touching(mesh: Path) -> set[tuple[int, int]]:
    """The pairs of region indices of a TIF3D prism mesh that share a face."""
    faces: dict[tuple, int] = {}
    pairs = set()
    with open(mesh, encoding="utf-8") as stream:
        for line in stream:
            if not line.startswith("p "):
                continue
            words = line.split()
            region, n = int(words[2]), words[3:9]
            for face in ((n[0], n[1], n[2]), (n[3], n[4], n[5]), (n[0], n[1], n[4], n[3]),
                         (n[1], n[2], n[5], n[4]), (n[2], n[0], n[3], n[5])):
                key = tuple(sorted(face))
                other = faces.pop(key, None)
                if other is None:
                    faces[key] = region
                elif other != region:
                    pairs.add((min(other, region), max(other, region)))
    return pairs


def header_3d(head: str, info: dict, half_width: float, pairs: set | None = None, stepped: bool = False) -> str:
    """The 2D export's Genius deck header (up to the equilibrium solve) made the joined mesh's:
    TIF3D import, contacts as boundary faces (2D contact resistance in ohm um becomes ohm per
    contact of half_width µm), an interface for each semiconductor/oxide pair of the 3D regions
    that touch (pairs of region indices, touching(); every pair when None: Genius refuses an
    interface the mesh does not have). stepped: the width cuts carve the silicon surface in steps,
    and Genius' surface-field treatment would take the sideways normal of a step wall: the vertical
    field then counts as a driving field and velocity saturation cuts the current (one 6 nm step:
    10 times at VG = 1.1 V). So it is off there, as on process3d's staircase meshes (device.py)."""
    contacts = set(info.get("contacts") or [])
    qf = None
    out = []
    for line in head.splitlines():
        words = line.split()
        if not words:
            out.append(line)
            continue
        card = words[0].upper()
        if card == "GLOBAL":
            line = re.sub(r"\s+Z\.Width=\S+", "", line, flags=re.I)
        elif card == "IMPORT":
            line = f'IMPORT TIF3DFile="{MESH}"'
        elif card == "MODEL" and stepped and not re.search(r"\bESurface=", line, flags=re.I):
            line = line.rstrip() + " ESurface=false"
        elif card in {"CONTACT", "BOUNDARY"}:
            params = dict(w.split("=", 1) for w in words[1:] if "=" in w)
            kind = params.get("Type", "")
            if kind.lower() == "insulatorinterface":
                qf = qf or params.get("QF")
                continue
            ident = params.get("ID", "")
            if ident not in contacts:
                raise ValueError(f"Contact {ident} has no face in the 2.5D mesh (a contact must sit on silicon or poly "
                                 f"of the base cut).")
            if card == "CONTACT" and "Res" in params:
                try:
                    params["Res"] = f"{float(params['Res']) / half_width:g}"
                except ValueError:
                    pass
            line = "BOUNDARY " + " ".join(f"{k}={v}" for k, v in params.items())
        out.append(line)
    regions = info.get("regions") or []
    semis = [(i, name) for i, mat, name in regions if mat in ("Silicon", "PolySi")]
    oxides = [(i, name) for i, mat, name in regions if mat == "SiO2"]
    interfaces = [f"BOUNDARY Type=InsulatorInterface ID={a}_to_{b} QF={qf or '1e10'}"
                  for si, s in semis for oi, o in oxides for a, b in [sorted([s, o])]
                  if pairs is None or (min(si, oi), max(si, oi)) in pairs]
    at = next((i for i, line in enumerate(out) if line.split()[:1] and line.split()[0].upper() in {"PMI", "MODEL", "METHOD"}),
              len(out))
    out[at:at] = interfaces
    return "\n".join(out).rstrip() + "\n"


# ---- the jobs fab_run runs

class AssemblyRun:
    """One assembly: the members' SUPREM-IV handoffs one after another, then this file as a script
    on job.json (the export and the extrusion). The job interface of fab_run (tick, done, cancel,
    batch["cases"][0])."""

    def __init__(self, case_dir: Path, handoffs: list, mesh_ok):
        self.case_dir = Path(case_dir)
        self.handoffs = list(handoffs)          # [(member, runner.Job, member case dir)]
        self.mesh_ok = mesh_ok
        self.batch = {"engine": "assembly", "cases": [{"name": self.case_dir.name, "status": "Running"}]}
        self.extrude = None
        self.canceled = False

    @property
    def done(self) -> bool:
        return self.batch["cases"][0]["status"] != "Running"

    def _fail(self, error: str):
        self.batch["cases"][0].update(status="Failed", error=error)

    def tick(self):
        if self.done:
            return
        case = self.batch["cases"][0]
        if self.canceled:
            if self.handoffs:
                _, job, _ = self.handoffs[0]
                job.tick()
                if not job.done:
                    return
                self.handoffs.clear()
            if self.extrude is not None:
                self.extrude.tick()
                if not self.extrude.done:
                    return
            case["status"] = "Canceled"
            return
        while self.handoffs:
            member, job, member_dir = self.handoffs[0]
            job.tick()
            if not job.done:
                return
            status = job.batch["cases"][0]
            if status["status"] != "Completed" or not self.mesh_ok(member_dir):
                self._fail(f"the handoff (regrid device) of {member} failed"
                           + (f": {status['error']}" if status.get("error") else "") + f"; log {member_dir / 'run.log'}")
                return
            self.handoffs.pop(0)
        if self.extrude is None:
            from fab_3d import Process3DJob
            self.extrude = Process3DJob(self.case_dir, None, None, argv=[str(Path(__file__).resolve()), JOB])
        self.extrude.tick()
        if not self.extrude.done:
            return
        result = self.extrude.batch["cases"][0]
        if result["status"] == "Completed":
            case["status"] = "Completed"
        else:
            self._fail(result.get("error", "").replace("process3d", "the extrusion") or "the extrusion failed")

    def cancel(self):
        self.canceled = True
        for _, job, _ in self.handoffs[:1]:
            job.cancel()
        if self.extrude is not None:
            self.extrude.cancel()


class ReadyJob:
    """The mesh step of a 2.5D wafer's tests, which the assembly has done: finished at its first tick."""

    def __init__(self, case_dir: Path):
        self.batch = {"engine": "assembly", "cases": [{"name": Path(case_dir).name, "status": "Running"}]}

    @property
    def done(self) -> bool:
        return self.batch["cases"][0]["status"] != "Running"

    def tick(self):
        self.batch["cases"][0]["status"] = "Completed"

    def cancel(self):
        self.batch["cases"][0]["status"] = "Canceled"


# ---- the assembly (run as a script in the case folder: python fab_25d.py job.json)

def assemble(case_dir: Path, job: dict) -> dict:
    """Export the members' device meshes (the base with its contacts), extrude and write the mesh
    and its Genius header into case_dir/device3d."""
    import implant_study
    from extrude_3d import CutSpec, extrude_tif2d_to_tif3d

    case_dir = Path(case_dir)
    plan = job["plan"]
    o = plan["options"]
    base_dir = case_dir / job["members"][plan["base"]]
    deck = Path(job["deck"])
    if not job.get("genius"):
        raise ValueError(f"2.5D assembly for {job['device']} needs a Genius device file (open Electrical to create one).")
    project = implant_study.deck_project(deck, job["deck_text"], Path(job["layout"]), [job["device"]],
                                         texts={Path(job["genius"]): job["genius_text"]})
    spec, header, base_tif = implant_study.device_export(project, base_dir, {**job["values"], "device": job["device"]})
    body = next((item["name"] for item in spec.contact_map["contacts"] if item.get("target") == "backside"), None)
    print(f"fab_25d: base {plan['base']} exported with contacts "
          f"{', '.join(item['name'] for item in spec.contact_map['contacts'])}", flush=True)
    specs = []
    for cut in plan["cuts"]:
        tif = cut_tif(case_dir / job["members"][cut["name"]])
        print(f"fab_25d: width cut {cut['name']} exported ({tif.name})", flush=True)
        for lo, hi in cut["ranges"]:
            specs.append(CutSpec(tif, orientation="Z-Y", blend=o["blend"], apply_material=o["carve"],
                                 x_range=(lo, hi), origin_shift=cut["origin_shift"], mirror=cut["mirror"],
                                 align="surface", recess_tol=o["recess"]))
    from extrude_3d import silicon_contact_centres
    zs = z_planes(plan, specs, silicon_contact_centres(base_tif).values())
    out = case_dir / MESH_DIR
    out.mkdir(exist_ok=True)
    info = extrude_tif2d_to_tif3d(base_tif, out / MESH, zs, x_range=tuple(o["crop_x"]) if o.get("crop_x") else None,
                                  y_max=o.get("y_max"), z_sti=None, body_contact_name=body, extra_cuts=specs,
                                  contact_z_max=contact_limit(plan))
    head, separator, _ = Path(header).read_text(encoding="utf-8").partition("SOLVE Type=EQUILIBRIUM")
    if not separator:
        raise ValueError("The exported base deck has no equilibrium stage.")
    (out / "device.inp").write_text(header_3d(head, info, plan["half_width"], touching(out / MESH),
                                              stepped=bool(specs) and bool(o["carve"]))
                                    + "SOLVE Type=EQUILIBRIUM\nEND\n", encoding="utf-8")
    (out / "assembly.json").write_text(json.dumps({**info, "plan": plan}, indent=2, default=str) + "\n", encoding="utf-8")
    print(f"fab_25d: wrote {MESH_DIR}/{MESH}: {info['n3d_nodes']:,} nodes, {info['n3d_prisms']:,} prisms, "
          f"{len(zs)} Z planes, contacts {', '.join(info['contacts'])}", flush=True)
    return info


def cut_tif(member_dir: Path) -> Path:
    """A width cut's device mesh as a 2D Genius TIF without contacts (only its regions and doping count)."""
    import contact_export   # puts the contact tools on the path
    from implant_study import DEVICE_MESH, OUTPUT
    from make_genius_contacts import parse_suprem

    checkpoint = member_dir / DEVICE_MESH if (member_dir / DEVICE_MESH).is_file() else member_dir / OUTPUT
    nodes, triangles, regions, codes, rows = parse_suprem(checkpoint, auto_name_electrodes=False)[:5]
    tif = member_dir / "width-cut.tif"
    contact_export.write_tif(tif, nodes, triangles, regions, codes, rows, body_tol=1e-6, contacts=[])
    return tif


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: fab_25d.py job.json  (run in the assembly's case folder)", file=sys.stderr)
        return 2
    job_file = Path(argv[0]).resolve()
    try:
        assemble(job_file.parent, json.loads(job_file.read_text(encoding="utf-8")))
    except Exception as error:   # the log says why; fab_run reads the exit code
        print(f"fab_25d: error: {type(error).__name__}: {error}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
