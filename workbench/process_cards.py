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
import re

from layout import fmt
from suprem_cards import BOOLEAN, CHOICE, numeric_literal, parameter_token, polygon_cards

OPERATIONS = ("Deposit", "Implant", "Diffuse", "Oxidize", "Etch")
MODEL_CARDS = (
    "method", "oxide", "material", "vacancy", "interstitia", "arsenic",
    "phosphorus", "antimony", "boron", "gold", "cesium", "trap", "beryllium",
    "carbon", "germanium", "magnesium", "selenium", "isilicon", "tin", "zinc", "generic",
)
ETCH_MODES = {
    "all": "Remove all", "mask": "Mask (GDS layer)", "dry": "Directional depth",
    "isotropic": "Isotropic (wet) depth", "cmp": "CMP planarize",
    "left": "Left of a line", "right": "Right of a line",
    "physical": "Material rates", "polygon": "Polygon", "file": "Contour file",
}
LABELS = {
    "thick": "Thickness (µm)", "concentrati": "Dopant concentration (cm⁻³)",
    "divisions": "Mesh divisions", "space": "Surface spacing (µm)", "spacing": "Spacing (µm)",
    "square": "Square film edges", "temp": "Temperature (°C)", "time": "Time",
    "pressure": "Pressure", "ambient": "Ambient", "solid.sol": "Solid solubility",
    "gas.conc": "Gas concentration", "file": "Contour file", "defectm": "Diffusion model",
    "oxidem": "Oxidation model", "preconditio": "Preconditioner", "blkmeth": "Block solver",
    "mater": "Second material", "orient": "Crystal orientation", "dryo2": "Dry O₂",
    "weto2": "Wet O₂", "ammonia": "Ammonia (inert in this build)",
    "dose": "Dose (cm⁻²)", "energy": "Energy (keV)", "angle": "Angle from vertical (°)",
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
    if operation in {"Deposit", "Implant"}:
        defaults = ({"material": "oxide", "thick": "0.1", "divisions": "3"} if operation == "Deposit" else
                    {"impurity": "boron", "dose": "3e12", "energy": "30", "model": "pearson"})
        out += [parameter_field(card[name], default=value) for name, value in defaults.items()]
        out += [parameter_field(item) for item in card.children if item.name not in defaults]
        return out
    out.append(parameter_field(card["temp"], hint="Furnace temperature in °C.", default="900"))
    out.append(parameter_field(card["time"], label="Time (min)", default="10"))
    oxidants = {"dryo2", "weto2"}
    options = oxidants if operation == "Oxidize" else {item.name for item in card["ambient"].children} - oxidants
    out.append(parameter_field(card["ambient"], options=options,
                               default="dryo2" if operation == "Oxidize" else "nitrogen"))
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
        "file": ["file"], "left": ["p1.x", "p1.y", "p2.x", "p2.y", "spacing"],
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
        if not get("thick") and not get("file"):
            raise ValueError("Enter a thickness or a contour file.")
        if not get("file"):
            check_positive(get("thick"), "Thickness")
        check_positive(get("divisions"), "Mesh divisions")
        params = [item for item in card.children if item.name != "thick" or not get("file")]
    elif operation == "Implant":
        if not get("impurity") or not get("dose") or not get("energy"):
            raise ValueError("Choose an implant species and enter dose and energy.")
        check_positive(get("dose"), "Implant dose")
        check_positive(get("energy"), "Implant energy")
        params = card.children
    elif operation == "Etch":
        if mode not in ETCH_MODES:
            raise ValueError(f"Unknown etch mode `{mode}`.")
        material = get("material") if mode != "physical" else ""
        required = {"dry": "thick", "isotropic": "thick", "physical": "time",
                    "left": "p1.x", "right": "p1.x", "file": "file"}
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
        return " ".join(("etch", *((mode,) if mode != "file" else ()), *out))
    else:
        for name in ("temp", "time"):
            if not get(name):
                raise ValueError("Enter both furnace temperature and time.")
        if not get("ambient"):
            raise ValueError("Choose the furnace ambient.")
        check_positive(get("time"), "Furnace time")
        check_positive(get("pressure"), "Furnace pressure")
        params = card.children
    return " ".join((card.name, *tokens(params, values)))


# ---- model and coefficient cards

def model_cards(cards: dict) -> list[str]:
    return [name for name in MODEL_CARDS if name in cards]


def model_fields(cards: dict, name: str) -> list[dict]:
    if name not in cards or name not in MODEL_CARDS:
        raise ValueError(f"`{name}` is not a model card of this SUPREM4 build.")
    out = []
    for item in cards[name].children:
        out.append(parameter_field(item))
        for child in item.children if item.kind == BOOLEAN else ():
            out.append(parameter_field(child))
    return out


def model_command(cards: dict, name: str, values: dict) -> str:
    """A model card, or "" when nothing is filled in."""
    if name not in cards or name not in MODEL_CARDS:
        raise ValueError(f"`{name}` is not a model card of this SUPREM4 build.")
    words = tokens(cards[name].children, values)
    return " ".join((name, *words)) if words else ""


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
