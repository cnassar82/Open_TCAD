"""Process wizards without a user interface: their fields and the deck cards they write.

The Tk wizards (process_wizard, setup_wizard) and the browser wizard of the wafer fab (fabapi) both
build their forms from these field lists and their cards with these functions, so the two always
write the same deck for the same choices. Fields come from the SUPREM4 command catalog of the build
the workbench runs (suprem_cards.catalog), so they list exactly the parameters that build accepts.

A field is a dict:
    {"name", "label", "hint", "kind": "text" | "choice" | "bool" | "points", "default",
     "choices": [{"value", "label"}, ...] (choice and bool), "free": True (a choice one may type)}
Values are passed as {name: text}: a choice's value is the parameter name ("dryo2"), a bool is
"On", "Off" or "", and "points" holds polygon vertices, one "x, y" pair per line.
"""

from __future__ import annotations

from math import isfinite
from pathlib import Path
import json
import re
from shlex import quote

from layout import fmt
from suprem_cards import BOOLEAN, CHOICE, numeric_literal, parameter_token, polygon_cards

OPERATIONS = ("Deposit", "Implant", "Diffuse", "Oxidize", "Etch")
NO_MODEL_OPERATIONS = frozenset(OPERATIONS)
IMPLANT_PARAMS = ("impurity", "dose", "energy", "model", "angle", "rotation", "mult.rot")
MODEL_CARDS = (
    "method", "oxide", "material", "vacancy", "interstitia", "arsenic",
    "phosphorus", "antimony", "boron", "gold", "cesium", "trap", "beryllium",
    "carbon", "germanium", "magnesium", "selenium", "isilicon", "tin", "zinc", "generic",
)
ETCH_MODES = {
    "all": "Remove all", "mask": "Mask (GDS layer)", "dry": "Directional depth",
    "isotropic": "Isotropic (wet) depth", "cmp": "CMP planarize",
    "left": "Left of a line", "right": "Right of a line",
    "physical": "Material rates", "polygon": "Polygon",
}
LABELS = {
    "material": "Material",
    "thick": "Thickness (µm)", "concentrati": "Dopant concentration (cm⁻³)",
    "divisions": "Mesh divisions", "space": "Surface spacing (µm)", "spacing": "Spacing (µm)",
    "square": "Square film edges", "temp": "Temperature (°C)", "time": "Time",
    "pressure": "Pressure", "ambient": "Ambient", "solid.sol": "Solid solubility",
    "gas.conc": "Gas concentration", "defectm": "Diffusion model",
    "oxidem": "Oxidation model", "preconditio": "Preconditioner", "blkmeth": "Block solver",
    "mater": "Second material", "orient": "Crystal orientation", "dryo2": "Dry O₂",
    "weto2": "Wet O₂", "ammonia": "Ammonia (inert in this build)",
    "impurity": "Impurity", "dose": "Dose (cm⁻²)", "energy": "Energy (keV)",
    "angle": "Angle from vertical (°)", "rotation": "Rotation (°)", "mult.rot": "Mult. rotations",
    "model": "Distribution", "range": "Projected range (µm)",
}
MODEL_LABELS = {
    "fermi": "Fermi level", "two.dim": "Full 2D", "steady": "2D steady state",
    "full.cpl": "Fully coupled", "vertical": "Vertical growth", "compress": "Compressible oxide",
    "viscous": "Viscous oxide", "erfc": "Analytic ERFC",
}
MASK_OPTIONS = ("grow", "shrink", "shift", "shift.left", "shift.right", "bias", "top", "bottom")
FACTOR_VALUE = re.compile(r"\{\{[A-Za-z_][A-Za-z_0-9]*=[^}]+\}\}")


def card_name(operation: str) -> str:
    return "diffuse" if operation == "Oxidize" else operation.lower()


def choice_label(name: str) -> str:
    """The text shown for a choice: the parameter name, and what it means where that helps."""
    label = MODEL_LABELS.get(name) or (LABELS.get(name) if name in {"dryo2", "weto2", "ammonia"} else None)
    return f"{name} · {label}" if label else name


def field(name, label, hint="", *, choices=None, default="", kind=None, free=False) -> dict:
    out = {"name": name, "label": label, "hint": hint, "default": default,
           "kind": kind or ("text" if choices is None else "choice")}
    if choices is not None:
        out["choices"] = [c if isinstance(c, dict) else {"value": c, "label": c} for c in choices]
    if free:
        out["free"] = True
    return out


def parameter_field(item, *, label=None, hint=None, options=None, default="") -> dict:
    label = label or LABELS.get(item.name, item.name)
    hint = item.description if hint is None else hint
    if item.kind == CHOICE:
        children = [child for child in item.children if options is None or child.name in options]
        return field(item.name, label, hint, default=default,
                     choices=[{"value": "", "label": ""}] + [{"value": c.name, "label": choice_label(c.name)}
                                                             for c in children])
    if item.kind == BOOLEAN:
        return field(item.name, label, hint, choices=("", "On", "Off"), default=default, kind="bool")
    return field(item.name, label, hint, default=default)


def check_positive(value, label, allow_zero=False):
    number = numeric_literal(value)
    if number is not None and (number < 0 or (number == 0 and not allow_zero)):
        qualifier = "nonnegative" if allow_zero else "positive"
        raise ValueError(f"{label} must be {qualifier}.")


def tokens(parameters, values: dict) -> list[str]:
    """The `name=value` words of the filled-in parameters, recursing into chosen options."""
    get = lambda name: str(values.get(name, "")).strip()   # noqa: E731
    out = []
    for item in parameters:
        if item.kind == CHOICE:
            picked = get(item.name)
            if picked:
                out.append(picked)
                out.extend(tokens(item[picked].children, values))
        elif value := get(item.name):
            out.append(parameter_token(item, value))
            if item.kind == BOOLEAN and value == "On":
                out.extend(tokens(item.children, values))
    return out


# ---- process steps

def step_fields(cards: dict, operation: str, *, mode: str = "all", deck_text: str = "") -> list[dict]:
    """The fields of a process step. For Etch they depend on the etch mode (ETCH_MODES)."""
    card = cards[card_name(operation)]
    if operation == "Etch":
        return etch_fields(card, mode, deck_text)
    out = []
    if operation == "Deposit":
        defaults = {"material": "oxide", "thick": "0.1", "divisions": "3"}
        return [parameter_field(card[name], default=value) for name, value in defaults.items()]
    if operation == "Implant":
        defaults = {"impurity": "boron", "dose": "3e12", "energy": "30", "model": "pearson"}
        return [parameter_field(card[name], default=defaults.get(name, "")) for name in IMPLANT_PARAMS]
    out.append(parameter_field(card["temp"], hint="Furnace temperature in °C.", default="900"))
    out.append(parameter_field(card["time"], label="Time (min)", default="10"))
    oxidants = {"dryo2", "weto2"}
    options = oxidants if operation == "Oxidize" else {item.name for item in card["ambient"].children} - oxidants
    out.append(parameter_field(card["ambient"], options=options,
                               default="dryo2" if operation == "Oxidize" else "nitrogen"))
    method = cards["method"]
    out.append(parameter_field(method["defectm"],
                               hint="Defect diffusion model (optional; writes a method card when set)."))
    out.append(parameter_field(method["oxidem"],
                               hint="Oxidation growth model (optional; writes a method card when set)."))
    for item in card.children:
        if item.name not in {"temp", "time", "ambient"}:
            hint = None
            if item.name in {"ramp", "start", "stop"}:
                hint = "Legacy card field. Use successive fixed-temperature steps to model a ramp."
            out.append(parameter_field(item, hint=hint))
    return out


def deck_masks(deck_text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"(?im)^\s*mask\b.*?\bname\s*=\s*([A-Za-z0-9_]+)", deck_text)))


def _etch_parameters(card, mode: str) -> list:
    """The catalog parameters an etch mode writes (material first, when the mode has one)."""
    params = []
    if mode != "physical":
        params.append(card["material"])
    extra = {
        "dry": ["thick"], "isotropic": ["thick"], "cmp": ["y", "overpolish", "selectivity"],
        "left": ["p1.x", "p1.y", "p2.x", "p2.y", "spacing"],
        "right": ["p1.x", "p1.y", "p2.x", "p2.y", "spacing"], "polygon": ["spacing"],
    }
    if mode == "mask":
        return params
    for item in card["type_etch"].children:
        if item.name == mode:
            params.extend(item.children)
    seen = {item.name for item in params}
    available = {item.name for item in card.children}
    params.extend(card[name] for name in extra.get(mode, ()) if name not in seen and name in available)
    return params


def etch_fields(card, mode: str, deck_text: str = "") -> list[dict]:
    if mode not in ETCH_MODES:
        raise ValueError(f"Unknown etch mode `{mode}`.")
    out = []
    if mode != "physical":
        options = {item.name for item in card["material"].children}
        if mode == "all":
            options.discard("gaas")  # The validated key rejects GaAs with the all flag.
        out.append(parameter_field(
            card["material"], options=options,
            default="" if mode == "cmp" else ("photoresist" if mode == "mask" else "oxide"),
            label="Stop material (optional)" if mode == "cmp" else None,
            hint="Stop on the top of this material, or leave blank and enter Y (µm)." if mode == "cmp" else None))
    if mode == "mask":
        masks = deck_masks(deck_text)
        out.append(field("mask", "Mask name", "GDS mask name defined by a `mask name=...` card.",
                         choices=masks if masks else None, default=masks[0] if masks else "", free=bool(masks)))
        out.append(field("invert", "Invert mask", "Etch where the mask layer is NOT drawn.",
                         choices=("Off", "On"), default="Off", kind="bool"))
        hints = {
            "grow": ("Grow (µm, optional)", "Expand drawn mask edges outward per side (or DOE factor {{name=0}})."),
            "shrink": ("Shrink (µm, optional)", "Shrink drawn mask edges inward per side (or DOE factor {{name=0}})."),
            "shift": ("Shift X (µm, optional)", "Shift drawn mask horizontally (+ right, - left; or {{name=0}})."),
            "shift.left": ("Shift left (µm, optional)", "Shift drawn mask left by this distance (or {{name=0}})."),
            "shift.right": ("Shift right (µm, optional)", "Shift drawn mask right by this distance (or {{name=0}})."),
            "bias": ("Opening bias (µm, optional)", "Move each opening edge outward after invert (negative shrinks)."),
            "top": ("Top Y (µm, optional)", "Upper Y of interior etch boxes (default -5)."),
            "bottom": ("Bottom Y (µm, optional)", "Lower Y of interior etch boxes (default 1)."),
        }
        out += [field(name, *hints[name]) for name in MASK_OPTIONS]
        return out
    if mode == "polygon":
        out.append(field("points", "Vertices (µm)", "Enter one X, Y pair per line. SUPREM4 closes the polygon.",
                         kind="points"))
    for item in _etch_parameters(card, mode):
        if item.name == "material":
            continue
        hint = item.description
        if item.name == "time":
            hint = "Duration in the time units used by the etch rates."
        elif item.name.startswith("r."):
            hint = f"{hint} (µm per unit time)"
        out.append(parameter_field(item, label="Depth (µm)" if item.name == "thick" else None, hint=hint))
    return out


def step_command(cards: dict, operation: str, values: dict, *, mode: str = "all") -> str:
    """The deck card(s) of a process step, or ValueError saying what is missing or wrong."""
    if operation not in OPERATIONS:
        raise ValueError(f"Unknown process step `{operation}`.")
    card = cards[card_name(operation)]
    get = lambda name: str(values.get(name, "")).strip()   # noqa: E731
    if operation == "Deposit":
        if not get("material"):
            raise ValueError("Choose a material to deposit.")
        if not get("thick"):
            raise ValueError("Enter a thickness.")
        check_positive(get("thick"), "Thickness")
        check_positive(get("divisions"), "Mesh divisions")
        params = [card[name] for name in ("material", "thick", "divisions")]
    elif operation == "Implant":
        if not get("impurity") or not get("dose") or not get("energy"):
            raise ValueError("Choose an implant species and enter dose and energy.")
        check_positive(get("dose"), "Implant dose")
        check_positive(get("energy"), "Implant energy")
        check_positive(get("mult.rot"), "Mult. rotations")
        params = [item for item in card.children if item.name in IMPLANT_PARAMS]
    elif operation == "Etch":
        if mode not in ETCH_MODES:
            raise ValueError(f"Unknown etch mode `{mode}`.")
        material = get("material") if mode != "physical" else ""
        required = {"dry": "thick", "isotropic": "thick", "physical": "time",
                    "left": "p1.x", "right": "p1.x"}
        if mode == "all" and not material:
            raise ValueError("Choose which material to remove.")
        if mode == "cmp" and not material and not get("y"):
            raise ValueError("Choose a stop material or enter the polish plane y (µm).")
        if mode in required and not get(required[mode]):
            raise ValueError(f"Enter {required[mode]} for this etch.")
        if mode == "mask":
            mask_name = get("mask")
            if not material:
                raise ValueError("Choose which material to etch.")
            if not mask_name or not re.fullmatch(r"[A-Za-z0-9_]+", mask_name):
                raise ValueError("Enter a valid mask name (letters, digits, or '_').")
            parts = ["etch", material, f"mask={mask_name}"]
            if get("invert") == "On":
                parts.append("invert")
            for opt in MASK_OPTIONS:
                if val := get(opt):
                    if not FACTOR_VALUE.fullmatch(val) and numeric_literal(val) is None:
                        raise ValueError(f"Enter a number or DOE factor ({{{{name=0}}}}) for {opt}.")
                    parts.append(f"{opt}={val}")
            return " ".join(parts)
        if mode == "polygon":
            return polygon_cards(material, str(values.get("points", "")), get("spacing"))
        etch_params = _etch_parameters(card, mode)
        out = tokens(etch_params, {**values, "material": material})
        if mode == "physical":
            check_positive(get("time"), "Etch time")
            rates = [get(item.name) for item in etch_params if item.name.startswith("r.")]
            if not any(value and numeric_literal(value) != 0 for value in rates):
                raise ValueError("Enter at least one positive material etch rate.")
            for value in rates:
                check_positive(value, "Etch rate", allow_zero=True)
        elif mode in {"dry", "isotropic"}:
            check_positive(get("thick"), "Etch depth")
        elif mode == "cmp":
            check_positive(get("overpolish"), "Over-polish", allow_zero=True)
            check_positive(get("selectivity"), "Selectivity", allow_zero=True)
        return " ".join(("etch", mode, *out))
    else:
        for name in ("temp", "time"):
            if not get(name):
                raise ValueError("Enter both furnace temperature and time.")
        if not get("ambient"):
            raise ValueError("Choose the furnace ambient.")
        check_positive(get("time"), "Furnace time")
        check_positive(get("pressure"), "Furnace pressure")
        method = cards["method"]
        method_words = tokens([method["defectm"], method["oxidem"]], values)
        line = " ".join((card.name, *tokens(card.children, values)))
        return f"method {' '.join(method_words)}\n{line}" if method_words else line
    return " ".join((card.name, *tokens(params, values)))


# ---- model and coefficient cards

def model_cards(cards: dict) -> list[str]:
    return [name for name in MODEL_CARDS if name in cards]


_INTERFACE_CHOICES = ("", "/oxide", "/gas", "/silicon", "/poly", "/nitride")


def model_fields(cards: dict, name: str) -> list[dict]:
    if name not in cards or name not in MODEL_CARDS:
        raise ValueError(f"`{name}` is not a model card of this SUPREM4 build.")
    out = []
    if name not in {"method", "oxide", "material"}:
        out.append(field("interface", "Interface (optional)",
                         "Material interface qualifier (e.g. /oxide for segregation, /gas for evaporation).",
                         choices=_INTERFACE_CHOICES))
    for item in cards[name].children:
        out.append(parameter_field(item))
        for child in item.children if item.kind == BOOLEAN else ():
            out.append(parameter_field(child))
    out.append(field("extra", "Extra parameters",
                     "Optional additional key=value terms (e.g. act.poly=1.35e+19 or trap.max=1e14)."))
    return out


def model_command(cards: dict, name: str, values: dict) -> str:
    """A model card, or "" when nothing is filled in."""
    if name not in cards or name not in MODEL_CARDS:
        raise ValueError(f"`{name}` is not a model card of this SUPREM4 build.")
    words = tokens(cards[name].children, values)
    iface = (values.get("interface") or "").strip()
    if iface:
        # Place interface qualifier right after the host material token when present, else first
        mats = {"silicon", "oxide", "nitride", "poly", "aluminum", "oxni", "gaas", "photoresist", "titanium", "tisi2"}
        pos = next((i + 1 for i, w in enumerate(words) if w.lower() in mats), 0)
        words.insert(pos, iface)
    extra = (values.get("extra") or "").strip()
    if extra:
        words.extend(extra.split())
    return " ".join((name, *words)) if words else ""


# ---- regrid, checkpoint, and mask/grid helpers

def regrid_fields() -> list[dict]:
    return [
        field("decades", "Decades per element", "Refine where doping changes by this many decades (e.g. 0.5).", default="0.5"),
        field("hmin", "Min edge length (µm)", "Smallest allowed triangle edge length (e.g. 0.005).", default="0.005"),
        field("impurity", "Impurity (optional)", "Restrict refinement to one species (leave empty for net doping)."),
        field("extra", "Extra options", "Optional extra SUPREM-IV regrid tokens."),
    ]


def regrid_command(values: dict) -> str:
    words = ["regrid"]
    dec = (values.get("decades") or "").strip()
    if dec:
        words.append(f"decades={dec}")
    hmin = (values.get("hmin") or "").strip()
    if hmin:
        words.append(f"hmin={hmin}")
    imp = (values.get("impurity") or "").strip()
    if imp:
        words.append(imp)
    extra = (values.get("extra") or "").strip()
    if extra:
        words.extend(extra.split())
    if len(words) == 1:
        raise ValueError("Enter at least one regrid parameter (e.g. decades=0.5 hmin=0.005).")
    return " ".join(words)


def checkpoint_fields() -> list[dict]:
    return [
        field("outfile", "Checkpoint filename", "Structure file name (e.g. gate_oxide.str) for @structure / @check.", default="checkpoint.str"),
    ]


def checkpoint_command(values: dict) -> str:
    name = (values.get("outfile") or "").strip()
    if not name or any(ch in name for ch in " \t\n/\\"):
        raise ValueError("Enter a valid checkpoint filename (no spaces or slashes).")
    if not name.endswith(".str"):
        name += ".str"
    return f"structure outfile={name}"


MASK_GRID_MODES = {
    "mask": "Mask layer (mask name=... gds=... edge.spac=...)",
    "maskgrid": "Mask X-grid spacing (maskgrid spac=...)",
    "line_y": "Y-grid line (line y loc=... spac=...)",
}


def mask_grid_fields(mode: str) -> list[dict]:
    if mode == "maskgrid":
        return [
            field("spac", "Base X spacing (µm)", "Default lateral mesh spacing across the cut.", default="0.1"),
        ]
    if mode == "line_y":
        return [
            field("loc", "Depth Y (µm)", "Vertical coordinate (0 = top surface, positive into substrate).", default="0.3"),
            field("spac", "Y spacing (µm)", "Vertical mesh spacing at this depth.", default="0.03"),
            field("tag", "Tag (optional)", "Optional line tag (e.g. top or bottom)."),
        ]
    return [
        field("name", "Mask name", "Name referenced by etch ... mask=<name> (e.g. POLY, ACTIVE).", default="POLY"),
        field("gds", "GDS layer/datatype", "Layer/datatype in the GDS file (e.g. 4/0).", default="4/0"),
        field("edge_spac", "Edge spacing (µm)", "Optional fine X-mesh spacing at mask edges (e.g. 0.02).", default="0.02"),
    ]


def mask_grid_command(mode: str, values: dict) -> str:
    if mode == "maskgrid":
        spac = (values.get("spac") or "").strip()
        if not spac:
            raise ValueError("Enter Base X spacing (µm).")
        return f"maskgrid spac={spac}"
    if mode == "line_y":
        loc = (values.get("loc") or "").strip()
        spac = (values.get("spac") or "").strip()
        if not loc or not spac:
            raise ValueError("Enter both Depth Y and Y spacing.")
        tag = (values.get("tag") or "").strip()
        return f"line y loc={loc} spac={spac}" + (f" tag={tag}" if tag else "")
    name = (values.get("name") or "").strip()
    gds = (values.get("gds") or "").strip()
    if not name or not gds:
        raise ValueError("Enter both Mask name and GDS layer/datatype.")
    es = (values.get("edge_spac") or "").strip()
    return f"mask name={name} gds={gds}" + (f" edge.spac={es}" if es else "")


# ---- cards of the 3D simulator (process3d)

FILM_3D_MODES = {
    "epitaxy": "Epitaxy: crystal on exposed silicon (epitaxy ...)",
    "stress": "Mechanical stress of the wafer (stress ...)",
    "undercut": "Sideways etch: recess or release a layer (etch ... undercut)",
}


def film_3d_fields(mode: str) -> list[dict]:
    if mode == "undercut":
        return [
            field("material", "Material to etch", "Only this material is removed.", default="sige",
                  choices=("sige", "silicon", "oxide", "nitride", "poly", "teos", "psg", "sicn", "photoresist")),
            field("thick", "Etch depth (µm)", "From every exposed face: up, down and sideways, under masks and in gaps. "
                  "More than half the width sets a layer's neighbours free.", default="0.005"),
        ]
    if mode == "stress":
        return [
            field("channel", "Crystal direction of X", "On a (100) wafer; the usual channel is <110>.", choices=("110", "100"), default="110"),
            field("material", "Film with its own stress (optional)", "A film deposited since the last stress card.",
                  choices=("", "nitride", "oxide", "poly", "tungsten", "hfo2")),
            field("value", "Film stress (GPa)", "Biaxial; tension positive, compression negative."),
            field("relax", "Relaxed share of the misfit (optional)", "0 to 1: what dislocations took from new SiGe or Si:C, from a measurement. Empty: none."),
        ]
    return [
        field("material", "Crystal", choices=("silicon", "sige", "sic"), default="silicon"),
        field("thick", "Thickness (µm)", "Growth on a flat (100) surface.", default="0.02"),
        field("fraction", "Ge or C mole fraction", "SiGe and Si:C only, e.g. 0.3 (Ge) or 0.02 (C)."),
        field("dopant", "Dopant", "In-situ doping.", choices=("", "boron", "phosphorus", "arsenic", "antimony")),
        field("conc", "Doping (cm⁻³)", "e.g. 2e20"),
        field("r111", "{111} facet rate (optional)", "Relative to (100), e.g. 0.4 for a diamond shape; empty: conformal."),
        field("time", "Growth time (min, optional)", "With a temperature: dopants diffuse while the film grows."),
        field("temp", "Growth temperature (°C, optional)"),
    ]


def film_3d_command(mode: str, values: dict) -> str:
    get = lambda name: str(values.get(name) or "").strip()
    if mode == "undercut":
        number("Etch depth", get("thick"), positive=True)
        return f"etch {get('material') or 'sige'} isotropic thick={get('thick')} undercut"
    if mode == "stress":
        if bool(get("material")) != bool(get("value")):
            raise ValueError("Give both the film and its stress, or neither.")
        film = f" {get('material')}={number('Film stress', get('value')) * 1e9:g}" if get("material") else ""
        if get("relax"):
            if not 0 <= number("The relaxed share", get("relax")) <= 1:
                raise ValueError("The relaxed share is between 0 and 1.")
            film += f" relax={get('relax')}"
        return f"stress channel={get('channel') or '110'}{film}"
    material = get("material") or "silicon"
    number("Thickness", get("thick"), positive=True)
    card = f"epitaxy {material} thick={get('thick')}"
    if material != "silicon":
        if not 0 < number("The mole fraction", get("fraction"), positive=True) <= 1:
            raise ValueError("The mole fraction is between 0 and 1.")
        card += f" {'ge' if material == 'sige' else 'c'}={get('fraction')}"
    elif get("fraction"):
        raise ValueError("Silicon has no mole fraction; choose sige or sic.")
    if bool(get("dopant")) != bool(get("conc")):
        raise ValueError("Give both the dopant and its concentration, or neither.")
    if bool(get("time")) != bool(get("temp")):
        raise ValueError("Give both the growth time and temperature, or neither.")
    for name, label, key in (("conc", "Doping", get("dopant")), ("r111", "Facet rate", "r111"), ("time", "Time", "time"), ("temp", "Temperature", "temp")):
        if get(name):
            number(label, get(name), positive=True)
            card += f" {key}={get(name)}"
    return card


# ---- starting structure

# Model sets for a new deck: SUPREM-IV's own defaults, or the calibrated set
# (suprem4/data/models/calibrated_2026.mod, suprem4/doc/ucb_cmos161_benchmark.md)
MODEL_FILE = Path(__file__).resolve().parents[1] / "suprem4" / "data" / "models" / "calibrated_2026.mod"
MODEL_SETS = ("SUPREM-IV defaults", "Calibrated 2026 (CMOS161)")


def number(label, value, positive=False):
    parsed = numeric_literal(value)
    if parsed is None or "{{" in value or (positive and parsed <= 0):
        raise ValueError(f"{label} requires a {'positive ' if positive else ''}number.")
    return parsed


def structure_fields(cards: dict) -> list[dict]:
    materials = [item.name for item in cards["region"]["mater"].children]
    dopants = [item.name for item in cards["initialize"]["impurity"].children]
    boundary = [item.name for item in cards["boundary"]["type"].children]
    out = [field(name, label, hint, default=default) for name, label, default, hint in (
        ("origin", "Left X (µm)", "0", "Use the same X origin for the GDS cross-section."),
        ("width", "Width (µm)", "3", "Lateral extent of the simulation window."),
        ("depth", "Depth (µm)", "5", "Depth below the surface, which is at Y = 0."),
        ("dx", "Lateral spacing (µm)", "0.1", ""),
        ("surface", "Surface spacing (µm)", "0.02", ""),
        ("bulk", "Backside spacing (µm)", "0.25", ""),
        ("ratio", "Mesh growth ratio", "1.5", "Maximum ratio between adjacent mesh intervals."),
    )]
    out += [
        field("material", "Substrate material", choices=materials, default="silicon"),
        field("orientation", "Crystal orientation", choices=("100", "110", "111"), default="100"),
        field("dopant", "Background dopant", choices=("", *dopants), default="boron"),
        field("conc", "Concentration (cm⁻³)", default="1e15"),
        field("surface_bc", "Top boundary", choices=("", *boundary), default="exposed"),
        field("back_bc", "Bottom boundary", choices=("", *boundary), default="backside"),
        field("models", "Model set", "Calibrated: OED, Fair-Tsai P vacancy split, boron segregation, "
              "activation kinetics, poly activation limits (calibrated_2026.mod).",
              choices=MODEL_SETS, default=MODEL_SETS[1]),
    ]
    return out


def structure_cards(values: dict) -> str:
    def get(key, label, positive=False):
        return number(label, values[key], positive)

    left = get("origin", "Left X")
    width = get("width", "Width", True)
    depth = get("depth", "Depth", True)
    sx = get("dx", "Lateral spacing", True)
    surface = get("surface", "Surface spacing", True)
    bulk = get("bulk", "Backside spacing", True)
    ratio = get("ratio", "Mesh growth ratio", True)
    if ratio <= 1:
        raise ValueError("Mesh growth ratio must be greater than 1.")
    right = left + width
    if not isfinite(right) or right <= left:
        raise ValueError("Choose a width with a distinct, finite right edge.")

    def mesh_line(axis, location, spacing, tag=""):
        return f"line {axis} loc={fmt(location)} spac={fmt(spacing)}" + (f" tag={tag}" if tag else "")

    commands = ["mode two.dim", mesh_line("x", left, sx, "left"), mesh_line("x", right, sx, "right"),
                mesh_line("y", 0, surface, "surf"), mesh_line("y", depth, bulk, "back"),
                f"region {values['material']} xlo=left xhi=right ylo=surf yhi=back"]
    for boundary, tag in (("surface_bc", "surf"), ("back_bc", "back")):
        if selected := values[boundary]:
            commands.append(f"boundary {selected} xlo=left xhi=right ylo={tag} yhi={tag}")
    initialize = f"initialize orient={values['orientation']} interval.r={fmt(ratio)}"
    if dopant := values["dopant"]:
        concentration = get("conc", "Background concentration", True)
        initialize += f" {dopant} conc={fmt(concentration)}"
    commands.append(initialize)
    if values.get("models", MODEL_SETS[0]) != MODEL_SETS[0]:
        # the calibrated set, written into the deck (self-contained; same cards as 'source <file>')
        commands += ["", *MODEL_FILE.read_text().strip().splitlines()]
    return "\n".join(commands)


# ---- extraction and report wizards (#| @measure, #| @check, #| @structure, ...)

DOPING_FIELDS = ("NetDoping", "Boron", "Phosphorus", "Arsenic", "Antimony",
                 "BoronActive", "PhosphorusActive", "ArsenicActive")
STRUCTURE_MATERIALS = ("SiO2", "Si", "Poly", "SiNi", "Al", "OxNi", "PhRs", "GaAs", "Ti", "TiSi2", "Mo")

EXTRACT_MODES = {
    "Film thickness": "Film thickness",
    "Junction depth": "Junction depth",
    "Sheet resistance": "Sheet resistance",
    "Doping point": "Doping point",
    "Doping cutline": "Doping profile (cutline)",
    "VT": "Threshold voltage (VT)",
    "BVDSS": "Breakdown voltage (BVDSS)",
    "Transfer metric": "Transfer metric (ID–VGS)",
    "Bipolar metric": "Bipolar metric (Gummel / IC–VCE)",
}
_EXTRACT_ELECTRICAL = frozenset({"VT", "BVDSS", "Transfer metric", "Bipolar metric"})
_EXTRACT_LABELS = {
    "Film thickness": "Oxide thickness",
    "Junction depth": "Junction depth",
    "Sheet resistance": "Sheet resistance",
    "Doping point": "Doping",
    "Doping cutline": "Doping profile",
    "VT": "VT",
    "BVDSS": "BVDSS",
    "Transfer metric": "Transfer metric",
    "Bipolar metric": "Bipolar metric",
}
_EXTRACT_UNITS = {
    "Film thickness": "µm",
    "Junction depth": "µm",
    "Sheet resistance": "Ω/sq",
    "Doping point": "cm⁻³",
    "VT": "V",
    "BVDSS": "V",
    "Transfer metric": "",
    "Bipolar metric": "",
}
_EXTRACT_ARTIFACTS = {
    "VT": "id_vgs.measurement.json",
    "BVDSS": "bvdss.measurement.json",
    "Transfer metric": "id_vgs.measurement.json",
    "Bipolar metric": "gummel.measurement.json",
}

REPORT_MODES = {
    "structure": "Structure image",
    "profile": "Doping profile",
    "point": "Point measurement",
    "value": "Extracted value",
    "image": "Image file",
    "factor": "DOE factor",
    "markdown": "Markdown note",
}
_REPORT_SPECS = {
    "structure": (
        ("file", "Structure file", "final.str"),
        ("field", "Field", "Material"),
        ("scale", "Scale", "linear"),
        ("xmin", "X min (µm, optional)", ""),
        ("xmax", "X max (µm, optional)", ""),
        ("ymin", "Y min (µm, optional)", ""),
        ("ymax", "Y max (µm, optional)", ""),
    ),
    "profile": (
        ("file", "Structure file", "final.str"),
        ("x0", "Start X (µm)", "1"),
        ("y0", "Start Y (µm)", "0"),
        ("x1", "End X (µm)", "1"),
        ("y1", "End Y (µm)", "1"),
        ("field", "Field", "NetDoping"),
        ("scale", "Scale", "linear"),
        ("csv", "Compare CSV (optional)", ""),
    ),
    "point": (
        ("file", "Structure file", "final.str"),
        ("x", "X (µm)", "1"),
        ("y", "Y (µm)", "0.1"),
        ("field", "Field", "NetDoping"),
    ),
    "value": (
        ("file", "Measurement JSON", "id_vgs.measurement.json"),
        ("key", "Value path", "result.VT_V"),
        ("unit", "Unit (optional)", "V"),
    ),
    "image": (("file", "Image file", ""),),
    "factor": (("name", "Factor name", "dose"), ("unit", "Unit (optional)", "")),
}
_REPORT_OPTIONS = frozenset({"field", "scale", "unit", "title", "xmin", "xmax", "ymin", "ymax", "csv"})


def deck_checkpoints(deck_text: str) -> list[str]:
    """Checkpoint .str filenames written by `structure outfile=...` cards in the deck."""
    raw = re.findall(r"(?im)^\s*structure\b.*?\boutfile\s*=\s*([^\s#!;]+)", deck_text)
    return list(dict.fromkeys(item.strip("\"'") for item in raw if item.strip("\"'")))


def deck_factors(deck_text: str) -> list[str]:
    """DOE factor names defined by `{{name=value}}` in the deck."""
    return list(dict.fromkeys(re.findall(r"\{\{([A-Za-z_][A-Za-z_0-9]*)=[^}]+\}\}", deck_text)))


def extract_fields(mode: str, deck_text: str = "") -> list[dict]:
    """Fields of the Extract wizard: writes `#| @measure` or `#| @check` for reports and DOE tables."""
    if mode not in EXTRACT_MODES:
        raise ValueError(f"Unknown extraction `{mode}`.")
    from measurements import BIPOLAR_METRICS, FIELDS as MEAS_FIELDS, TRANSFER_METRICS

    checkpoints = deck_checkpoints(deck_text)
    out = [field("label", "Label", "Column name in the DOE results table and caption in the report.",
                 default=_EXTRACT_LABELS[mode])]
    if mode in _EXTRACT_ELECTRICAL:
        out.append(field("artifact", "Measurement JSON", "Case-relative electrical measurement JSON file.",
                         default=_EXTRACT_ARTIFACTS[mode]))
    else:
        default_str = checkpoints[-1] if checkpoints else "final.str"
        out.append(field("artifact", "Structure file", "Checkpoint .str saved by a `structure outfile=...` card.",
                         choices=checkpoints or None, default=default_str, free=bool(checkpoints)))
    for i, (label, default) in enumerate(MEAS_FIELDS[mode]):
        name = f"s{i}"
        if mode == "Film thickness" and i == 1:
            out.append(field(name, label, "Material layer to measure along the vertical line at X.",
                             choices=STRUCTURE_MATERIALS, default=default, free=True))
        elif mode == "Sheet resistance" and i == 1:
            out.append(field(name, "Material", "Silicon substrate or polysilicon layer.",
                             choices=("Si", "Poly"), default=default))
        elif mode == "Sheet resistance" and i == 2:
            out.append(field(name, "Carrier type", "Majority carrier type of the layer.",
                             choices=("n", "p"), default=default))
        elif (mode == "Doping point" and i == 2) or (mode == "Doping cutline" and i == 4):
            out.append(field(name, label, "Doping or field to extract.",
                             choices=DOPING_FIELDS, default=default, free=True))
        elif mode == "Doping cutline" and i == 6:
            out.append(field(name, label, "Plot Y-axis scale in the report.",
                             choices=("linear", "log"), default=default))
        elif mode == "Transfer metric" and i == 0:
            out.append(field(name, label, "Scalar metric from an ID–VGS transfer measurement JSON.",
                             choices=TRANSFER_METRICS, default=default))
        elif mode == "Bipolar metric" and i == 0:
            out.append(field(name, label, "Scalar metric from a Gummel or IC–VCE measurement JSON.",
                             choices=BIPOLAR_METRICS, default=default))
        else:
            out.append(field(name, label, default=default))
    if mode != "Doping cutline":
        out.append(field("unit", "Unit (optional)", "Shown in the DOE results table and report.",
                         default=_EXTRACT_UNITS[mode]))
        out.append(field("nominal", "Target / nominal (optional)",
                         "If set, writes a @check scorecard row with this target value."))
    out.append(field("device", "Device (optional)",
                     "Limit this extraction to one device name in a multi-device mask deck."))
    return out


def extract_cards(mode: str, values: dict) -> str:
    """The `#| @measure` or `#| @check` line of a filled-in Extract wizard."""
    if mode not in EXTRACT_MODES:
        raise ValueError(f"Unknown extraction `{mode}`.")
    from measurements import FIELDS as MEAS_FIELDS, Measurement

    get = lambda name: str(values.get(name, "")).strip()   # noqa: E731
    artifact = get("artifact")
    if not artifact or "\n" in artifact or Path(artifact).is_absolute() or ".." in Path(artifact).parts:
        raise ValueError("Enter a case-relative output file name (for example final.str).")
    settings = tuple(get(f"s{i}") for i in range(len(MEAS_FIELDS[mode])))
    spec = Measurement(mode, settings)
    spec.validate()
    recipe = json.dumps(spec.as_dict(), separators=(",", ":"), ensure_ascii=False)
    label = get("label")
    unit = get("unit") if mode != "Doping cutline" else ""
    nominal = get("nominal") if mode != "Doping cutline" else ""
    device = get("device")
    for text in (label, unit, device):
        if "\n" in text:
            raise ValueError("Fields must be single-line.")
    if nominal:
        if not label:
            raise ValueError("Enter a label for the @check target.")
        number("Target / nominal", nominal)
        parts = ["#| @check", quote(label), quote(artifact), quote(recipe), f"nominal={quote(nominal)}"]
        if unit:
            parts.append(f"unit={quote(unit)}")
        if device:
            parts.append(f"device={quote(device)}")
        return " ".join(parts)
    parts = ["#| @measure", quote(artifact), quote(recipe)]
    if label:
        parts.append(f"title={quote(label)}")
    if unit:
        parts.append(f"unit={quote(unit)}")
    if device:
        parts.append(f"device={quote(device)}")
    return " ".join(parts)


def report_fields(mode: str, deck_text: str = "") -> list[dict]:
    """Fields of the Report wizard: writes `#| @...` report directives or `#|` Markdown notes."""
    if mode not in REPORT_MODES:
        raise ValueError(f"Unknown report item `{mode}`.")
    if mode == "markdown":
        return [
            field("text", "Markdown", "Headings, paragraphs, lists, tables, or fenced code blocks.",
                  kind="textarea"),
            field("new_slide", "Start a new slide", "Insert `#| @slide` before this note.",
                  choices=("Off", "On"), default="Off", kind="bool"),
        ]
    checkpoints = deck_checkpoints(deck_text)
    factors_list = deck_factors(deck_text)
    out = []
    for name, label, default in _REPORT_SPECS[mode]:
        if name == "file" and mode in {"structure", "profile", "point"}:
            default_str = checkpoints[-1] if checkpoints else default
            out.append(field(name, label, "Checkpoint .str saved by a `structure outfile=...` card.",
                             choices=checkpoints or None, default=default_str, free=bool(checkpoints)))
        elif name == "name" and mode == "factor":
            default_fac = factors_list[0] if factors_list else default
            out.append(field(name, label, "DOE factor name defined with `{{name=value}}` in the deck.",
                             choices=factors_list or None, default=default_fac, free=bool(factors_list)))
        elif name == "field":
            choices = ("Material", *DOPING_FIELDS) if mode == "structure" else DOPING_FIELDS
            out.append(field(name, label, "Structure field to plot or sample.",
                             choices=choices, default=default, free=True))
        elif name == "scale":
            out.append(field(name, label, "Linear or logarithmic colour/axis scale.",
                             choices=("linear", "log"), default=default))
        else:
            out.append(field(name, label, default=default))
    out.append(field("title", "Caption (optional)", "Heading or figure caption in the report."))
    return out


def report_cards(mode: str, values: dict) -> str:
    """The `#|` lines of a filled-in Report wizard."""
    if mode not in REPORT_MODES:
        raise ValueError(f"Unknown report item `{mode}`.")
    if mode == "markdown":
        text = str(values.get("text", ""))
        if not text.strip():
            raise ValueError("Enter some Markdown text.")
        if str(values.get("new_slide", "")).strip() == "On":
            text = "@slide\n" + text
        return "\n".join("#| " + line if line else "#|" for line in text.splitlines())
    parts = [f"@{mode}"]
    for name, label, _ in (*_REPORT_SPECS[mode], ("title", "Caption", "")):
        value = str(values.get(name, "")).strip()
        if "\n" in value:
            raise ValueError(f"{label} must be a single line.")
        if name in _REPORT_OPTIONS:
            if value:
                parts.append(f"{name}={quote(value)}")
        elif not value:
            raise ValueError(f"Enter {label}.")
        else:
            parts.append(quote(value))
    return "#| " + " ".join(parts)
