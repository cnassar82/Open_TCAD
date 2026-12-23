"""The electrical tests of a mask deck's devices: what the Wafer Fab page edits.

A device runs `genius/<device>.inp` or the file its devices.json entry names (device_deck). This module
gives the page

* the devices and their Genius files (device_files), and the GDS labels in each device's cut, which the
  CONTACT cards name (cut_labels);
* the forms of the `test` cards (TEST_FORMS: the fields and hints of the Electrical
  wizard, biases in the device's own polarity) and the card a form's values write (test_card,
  checked by device_deck's parser);
* the forms of the CONTACT and physics cards and the cards they write;
* a starter file for a device by its type (nmos, pmos, npn), with contacts on the labels of its cut;
* creating that file and linking it (create_file).
"""

from __future__ import annotations

from dataclasses import fields
import json
from pathlib import Path
import re

from contact_export import BBT_MODELS, QUANTUM_MODELS, MOBILITY_MODELS, DeviceModels
import device_deck
import device_specs

SHORT = {short: kind for short, kind in device_deck.KINDS.items()}
TITLES = {"transfer": "ID–VGS transfer (VT, gm, SS, DIBL, Idlin, Idsat, Ioff)",
          "output": "ID–VDS output family", "bvdss": "BVDSS (drain breakdown)", "cv": "C–V (quasi-static)",
          "gummel": "Gummel plot (IC, IB–VBE)", "icvce": "IC–VCE family (gain, Early voltage)",
          "custom": "Generic solve (Equilibrium / DC sweep → .vtu / .dat)"}
PMOS_LIKE = {"pmos", "pnp", "pfet"}
BIPOLAR = {"npn", "pnp"}


def _f(name, label, hint="", default="", choices=None):
    out = {"name": name, "label": label, "hint": hint, "default": default}
    if choices:
        out["choices"] = [{"value": c, "label": c} for c in choices]
    return out


# One form per test kind: field names are the measurement fields device_deck.test_card writes.
# Voltages are for an n-type device; negate() gives a p-type device's.
TEST_FORMS = {
    "transfer": [
        _f("drain_bias", "Fixed VDS (V)", "The linear-region drain bias: VT, gm, SS and Idlin.", "0.1"),
        _f("start", "VGS start (V)", "", "0"),
        _f("stop", "VGS stop (V)", "Usually the supply. Idlin is the current here at the fixed VDS.", "3.3"),
        _f("sweep_step", "VGS step (V)", "", "0.05"),
        _f("drain_bias_high", "High VDS (V)", "Optional. A second sweep at this VDS (the supply) gives DIBL, "
           "Idsat (Ion) and Ioff.", "3.3"),
        _f("criterion", "VT current criterion (A)", "Optional. Constant-current VT; leave empty for the "
           "linear extrapolation only. Per µm of width for a 2D device, the device's own current in 3D.", "1e-7"),
        _f("body_biases", "Body biases (V)", "Optional. One curve per VBS, for example 0, -1, -2 (start with 0).", ""),
        _f("phi_b", "2φF for body effect (V)", "Optional. With body biases, gives γ.", ""),
        _f("ramp_step", "Ramp step (V)", "Step of the bias ramps between sweeps.", "0.1"),
    ],
    "output": [
        _f("levels", "Gate biases (V)", "Fixed VGS values, separated by commas.", "1, 2, 3.3"),
        _f("stop", "VDS stop (V)", "The sweep starts at 0 V.", "3.3"),
        _f("sweep_step", "VDS step (V)", "", "0.1"),
        _f("ramp_step", "Ramp step (V)", "", "0.1"),
    ],
    "bvdss": [
        _f("stop", "VDS stop (V)", "VGS is held at 0 V. Breakdown is where |ID| reaches the criterion.", "20"),
        _f("sweep_step", "VDS step (V)", "", "0.1"),
        _f("criterion", "Drain current criterion (A)", "Current of the simulated mesh: per µm of width for a 2D device, the device's own in 3D.", "2.5e-4"),
        _f("impact", "Impact ionization", "", "Existing model", ["Existing model", "Local", "Nonlocal"]),
    ],
    "cv": [
        _f("start", "VG start (V)", "Accumulation end for an NMOS.", "-3"),
        _f("stop", "VG stop (V)", "", "3"),
        _f("sweep_step", "VG step (V)", "", "0.1"),
        _f("x_center", "Charge window centre x (µm)", "Optional. Default: the middle of the gate oxide.", ""),
        _f("half_width", "Charge window half-width (µm)", "", "0.2"),
    ],
    "gummel": [
        _f("collector_bias", "Fixed VCE (V)", "", "2"),
        _f("start", "VBE start (V)", "", "0"),
        _f("stop", "VBE stop (V)", "Gives peak gain, the ideality factors and IS.", "0.9"),
        _f("sweep_step", "VBE step (V)", "", "0.02"),
    ],
    "icvce": [
        _f("levels", "Base currents (A/µm)", "One IC–VCE curve per base current.", "1e-6, 2e-6, 3e-6, 4e-6"),
        _f("stop", "VCE stop (V)", "Gives the gain and the Early voltage.", "10"),
        _f("sweep_step", "VCE step (V)", "", "0.1"),
    ],
    "custom": [
        _f("mode", "Solve type", "Equilibrium solves at 0 V; DC sweep ramps an electrode to a target bias.",
           "Equilibrium", ["Equilibrium", "DC sweep"]),
        _f("scan_electrode", "Sweep electrode", "For DC sweep: electrode to sweep (CONTACT ID).", ""),
        _f("start", "Start voltage (V)", "For DC sweep.", "0"),
        _f("stop", "Stop voltage (V)", "For DC sweep: target bias on the sweep electrode.", "1.0"),
        _f("sweep_step", "Sweep step (V)", "For DC sweep.", "0.1"),
        _f("bias_electrode", "Fixed bias electrode", "Optional: hold a second electrode at a fixed bias before sweeping.", ""),
        _f("bias_voltage", "Fixed bias (V)", "Optional: voltage for the fixed bias electrode.", ""),
        _f("ramp_step", "Ramp step (V)", "Step for ramping to fixed bias / non-zero start.", "0.1"),
        _f("export_vtu", "Export .vtu", "Structure & field output for the viewer (current, E-field, depletion).",
           "Final state", ["Final state", "Every step", "None"]),
        _f("export_dat", "Export .dat", "Write terminal I–V table (<prefix>.dat) during DC sweep.",
           "Yes", ["Yes", "No"]),
    ],
}
TERMINALS = {"transfer": ("drain", "gate", "source", "body"), "output": ("drain", "gate", "source"),
             "bvdss": ("drain", "gate", "source"), "cv": ("gate", "body"),
             "gummel": ("emitter", "base", "collector"), "icvce": ("emitter", "base", "collector"),
             "custom": ()}
VOLTAGES = {"drain_bias", "drain_bias_high", "start", "stop", "levels", "body_biases", "collector_bias", "bias_voltage"}
KINDS_FOR = {
    "mos": ("transfer", "output", "bvdss", "cv", "custom"),
    "bipolar": ("gummel", "icvce", "custom"),
    "generic": ("custom", "transfer", "output", "bvdss", "cv", "gummel", "icvce"),
}


def negate(value: str) -> str:
    """A bias list in the other polarity: '0.1' -> '-0.1', '1, 2' -> '-1, -2', '' stays ''."""
    def flip(item):
        item = item.strip()
        if not item or item in {"0", "0.0"}:
            return item
        return item[1:] if item.startswith("-") else "-" + item
    return ", ".join(flip(item) for item in value.split(",")) if value.strip() else value


def test_form(kind: str, device_type: str = "nmos", contacts: list[str] | None = None) -> dict:
    """{kind, title, fields} of a test card, its biases in the device's polarity and its electrodes
    defaulting to the file's contacts of the same name."""
    if kind not in TEST_FORMS:
        raise ValueError(f"Unknown test {kind!r}.")
    p_type = device_type.casefold() in PMOS_LIKE
    names = [c for c in (contacts or [])]
    out = []
    for name in TERMINALS[kind]:
        match = next((c for c in names if c.casefold() == name), None) or next(
            (c for c in names if name in c.casefold()), None)
        default = "" if name == "body" and kind == "transfer" else (match or name)
        hint = "Needed only for body biases." if name == "body" and kind == "transfer" else "A CONTACT ID of this file."
        field = _f(name, f"{name.capitalize()} electrode", hint, default)
        if names:
            field["choices"] = [{"value": c, "label": c} for c in ([""] if name == "body" else []) + names]
            field["free"] = True
        out.append(field)
    for field in TEST_FORMS[kind]:
        field = dict(field)
        if kind == "custom" and field["name"] in {"scan_electrode", "bias_electrode"} and names:
            field["choices"] = [{"value": c, "label": c} for c in ["", *names]]
            field["free"] = True
            if field["name"] == "scan_electrode" and not field["default"]:
                field["default"] = names[0]
        if p_type and kind != "cv" and field["name"] in VOLTAGES:   # C-V sweeps both signs already
            field["default"] = negate(field["default"])
        out.append(field)
    default_prefix = "solve" if kind == "custom" else device_deck.DEFAULTS[kind]["prefix"]
    out.append(_f("prefix", "Output prefix", "Names its output files (.vtu / .dat); each test needs its own.",
                  default_prefix))
    return {"kind": kind, "title": TITLES[kind], "fields": out}


def _signed_step(start_s: str, stop_s: str, step_s: str) -> str:
    """Return `step_s` signed toward `stop_s - start_s` when numeric, or raw `step_s` for DOE factors."""
    step_s = step_s.strip()
    if "{{" in start_s or "{{" in stop_s or "{{" in step_s:
        return step_s
    try:
        a, b, s = float(start_s), float(stop_s), abs(float(step_s))
    except ValueError as exc:
        raise ValueError("Enter numeric voltages and a positive step.") from exc
    if s <= 0:
        raise ValueError("Step must be positive.")
    if a == b:
        return f"{s:g}"
    val = min(s, abs(b - a))
    return f"{(-val if b < a else val):g}"


def _custom_test_card(values: dict) -> str:
    prefix = (values.get("prefix") or "solve").strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", prefix):
        raise ValueError("Use an output prefix starting with a letter or underscore.")
    mode = (values.get("mode") or "Equilibrium").strip()
    export_vtu = (values.get("export_vtu") or "Final state").strip()
    export_dat = (values.get("export_dat") or "Yes").strip()
    lines = [f"test custom prefix={prefix}"]
    if mode == "Equilibrium":
        if export_vtu in {"Final state", "Every step"}:
            lines.append(f"EXPORT VTKFile={prefix}.vtu")
    else:
        scan = (values.get("scan_electrode") or "").strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]*", scan):
            raise ValueError("Enter the Sweep electrode (a CONTACT ID of this file).")
        start = (values.get("start") or "0").strip()
        stop = (values.get("stop") or "").strip()
        step = (values.get("sweep_step") or "0.1").strip()
        ramp = (values.get("ramp_step") or "0.1").strip()
        if not stop:
            raise ValueError("Enter Stop voltage (V).")
        if export_vtu == "Every step":
            lines.append("HOOK Load=vtk")
        bias_el = (values.get("bias_electrode") or "").strip()
        bias_v = (values.get("bias_voltage") or "").strip()
        if bias_el and bias_v:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]*", bias_el):
                raise ValueError("Enter a valid Fixed bias electrode name.")
            rstep = _signed_step("0", bias_v, ramp)
            dat = f" out.prefix={prefix}_bias" if export_dat == "Yes" else ""
            lines.append(f"SOLVE Type=DCSWEEP VScan={bias_el} VStart=0 VStep={rstep} VStop={bias_v}{dat}")
        elif bias_v and not bias_el:
            raise ValueError("Enter the Fixed bias electrode for the fixed bias voltage.")
        # Ramp to non-zero start voltage if needed
        need_start_ramp = "{{" in start
        if not need_start_ramp:
            try:
                need_start_ramp = float(start) != 0.0
            except ValueError:
                raise ValueError("Start voltage must be numeric (or a {{factor}}).") from None
        if need_start_ramp:
            rstep = _signed_step("0", start, ramp)
            dat = f" out.prefix={prefix}_start" if export_dat == "Yes" else ""
            lines.append(f"SOLVE Type=DCSWEEP VScan={scan} VStart=0 VStep={rstep} VStop={start}{dat}")
        sstep = _signed_step(start, stop, step)
        dat = f" out.prefix={prefix}" if export_dat == "Yes" else ""
        lines.append(f"SOLVE Type=DCSWEEP VScan={scan} VStart={start} VStep={sstep} VStop={stop}{dat}")
        if export_vtu == "Final state":
            lines.append(f"EXPORT VTKFile={prefix}.vtu")
    word, params = device_deck.tokens(lines[0])
    device_deck.test(params, 1)
    return "\n".join(lines)


def test_card(kind: str, values: dict) -> str:
    """The `test` card of a form's values, checked by the parser."""
    if kind not in TEST_FORMS:
        raise ValueError(f"Unknown test {kind!r}.")
    if kind == "custom":
        return _custom_test_card(values)
    merged = {**device_deck.DEFAULTS[kind], **{k: str(v) for k, v in values.items() if v is not None}}
    card = device_deck.test_card(SHORT[kind], merged)
    for key in device_deck.REQUIRED[kind]:
        if f"{key}=" not in card:
            field = device_deck.KEYS[kind][key]
            label = next((f["label"] for f in TEST_FORMS.get(kind, []) if f["name"] == field), key)
            raise ValueError(f"Enter {label}.")
    word, params = device_deck.tokens(card)
    device_deck.test(params, 1)
    return card


# ---- CONTACT and physics cards

CONTACT_FORM = [
    _f("id", "Electrode name (ID)", "What the tests call it: drain, gate, source, body, ...", ""),
    _f("type", "Type", "", "OhmicContact", ["OhmicContact", "GateContact"]),
    _f("label", "On the GDS label", "The conductor under this label of the device's cut; backside: the wafer "
       "backside; a+b wires several labels to one electrode.", ""),
    _f("workfunction", "Gate work function (eV)", "Gate contacts: n+ poly 4.17, p+ poly 5.29, Al 4.1, Mo 4.6.", "4.17"),
    _f("material", "Conductor", "Optional: the conductor under the label to contact.", "",
       ["", "poly", "aluminum", "titanium", "tisi2", "molybdenum"]),
]


def contact_card(values: dict) -> str:
    name = (values.get("id") or "").strip()
    if not re.fullmatch(r"[\w.:-]+", name):
        raise ValueError("Enter the electrode name (letters, digits, _ . : -): the tests call it by this ID.")
    kind = values.get("type") or "OhmicContact"
    words = [f"CONTACT Type={kind}", f"ID={name}"]
    if kind == "GateContact":
        words.append(f"WorkFunction={(values.get('workfunction') or '4.17').strip()}")
    label = (values.get("label") or "").strip()
    if label and label != name:
        words.append(f"Label={label}")
    if (values.get("material") or "").strip():
        words.append(f"Material={values['material'].strip()}")
    card = " ".join(words)
    device_deck.contact(device_deck.tokens(card)[1], 1)
    return card


def physics_form(current: dict | None = None) -> list[dict]:
    current = current or {}
    defaults = DeviceModels()
    hints = {"mobility": "IALM: the calibrated inversion-layer model of these examples.",
             "qf": "Fixed charge on every Si/insulator interface (cm⁻²).",
             "vandort": "van Dort quantum correction in the inversion layer (raises |VT| about 0.1 V at 10 nm oxide).",
             "contact_res": "Lumped resistance of each source/drain contact (Ω·µm).",
             "dit": "Interface traps (cm⁻² eV⁻¹, uniform over the gap).",
             "nint": "Interface charge that scatters the channel carriers (cm⁻², IALM only). A property of the process: "
                     "use one value for its NMOS and PMOS. Empty: Genius's default; 0: none.",
             "quantum": "Density gradient in silicon (thin fins and films): on for electrons (NMOS), holes for a PMOS; replaces van Dort.",
             "bbt": "Band-to-band tunneling (gate-induced drain leakage). local: the field alone; hurkx: with the carrier factor.",
             "fermi": "Fermi-Dirac statistics.", "poly_depletion": "Poly gate as a doped semiconductor.",
             "poly_active_max": "Cap on the active poly doping (cm⁻³; 0 = none).", "damping": "Potential damping."}
    out = []
    for item in fields(DeviceModels):
        value = current.get(item.name, getattr(defaults, item.name))
        if item.name == "mobility":
            out.append(_f("mobility", "Mobility", hints["mobility"], value, list(MOBILITY_MODELS)))
        elif item.name == "bbt":
            out.append(_f("bbt", "bbt", hints["bbt"], value, list(BBT_MODELS)))
        elif item.name == "quantum":
            out.append(_f("quantum", "quantum", hints["quantum"], value, list(QUANTUM_MODELS)))
        elif isinstance(getattr(defaults, item.name), bool):
            out.append(_f(item.name, item.name.replace("_", " "), hints.get(item.name, ""),
                          "on" if value else "off", ["on", "off"]))
        elif value is None:         # not set: Genius's default
            out.append(_f(item.name, item.name, hints.get(item.name, ""), ""))
        else:
            out.append(_f(item.name, item.name.replace("_", " "), hints.get(item.name, ""), f"{value:g}".replace("e+", "e")))
    return out


def physics_card(values: dict) -> str:
    defaults = DeviceModels()
    words = ["physics"]
    for item in fields(DeviceModels):
        value = str(values.get(item.name, "")).strip()
        if not value:
            continue
        default = getattr(defaults, item.name)
        if item.name == "mobility":
            if value != default:
                words.append(f"mobility={'default' if value == 'Genius default' else value}")
        elif item.name in ("bbt", "quantum"):
            if value != default:
                words.append(f"{item.name}={value}")
        elif isinstance(default, bool):
            if (value == "on") != default:
                words.append(f"{item.name}={value}")
        elif float(value) != default:
            words.append(f"{item.name}={value}")
    card = " ".join(words)
    device_deck.physics(device_deck.tokens(card)[1], 1)
    return card


def file_physics(text: str) -> dict:
    """The physics card's values of a file (for the form)."""
    for raw in text.splitlines():
        card = device_deck.COMMENT.sub(lambda m: m[1] or "", raw).strip()
        if card.casefold().startswith("physics"):
            try:
                return device_deck.physics(device_deck.tokens(card)[1], 1).to_dict()
            except ValueError:
                return {}
    return {}


def file_contacts(text: str) -> list[str]:
    return re.findall(r"^\s*CONTACT\b[^#\n]*?\bID\s*=\s*([\w.:-]+)", text, re.I | re.M)


# ---- devices, files and labels

def device_type(entry: dict) -> str:
    return str(entry.get("type") or ("pmos" if "pmos" in str(entry.get("cell", "")).casefold() else "nmos"))


def cut_labels(deck_text: str, layout: Path, device: str) -> list[str]:
    """The GDS labels in a device's cut or 3D window (what CONTACT Label= names, and in 3D the
    contacts themselves), or [] without a readable layout."""
    from runner import maskdeck     # runner puts suprem4/tools on the path
    try:
        layers = maskdeck.parse_layers(deck_text)
        layer_map = {n: layer.gds for n, layer in layers.items()}
        spec = (json.loads(Path(layout).read_text(encoding="utf-8")).get("devices") or {}).get(device)
        if isinstance(spec, dict) and isinstance(spec.get("join"), dict) and "cut" not in spec and "window" not in spec:
            device = spec["join"].get("base") or device       # a 2.5D device's contacts are its base cut's
            spec = {}
        if isinstance(spec, dict) and "window" in spec and "cut" not in spec:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from process3d import masks
            return sorted(masks.load_layout3d(Path(layout), device, layer_map).labels)
        cut = maskdeck.load_layout(Path(layout), device, layer_map)
    except (ImportError, OSError, ValueError, KeyError):
        return []
    return sorted(cut.labels)


def device_files(deck: Path, deck_text: str, layout: Path, devices: list[str]) -> dict:
    """{devices: [{device, type, file, exists, labels}], files: {file: {text, users, problems}}}."""
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    folder = Path(deck).parent / device_deck.FOLDER
    out, files = [], {}
    for device in devices:
        entry = data.get("devices", {}).get(device) or {}
        named = entry.get("genius") if isinstance(entry.get("genius"), str) else None
        name = named or f"{device}.inp"
        path = folder / name
        window = isinstance(entry, dict) and "window" in entry and "cut" not in entry
        joined = isinstance(entry, dict) and isinstance(entry.get("join"), dict) and "cut" not in entry and not window
        point = isinstance(entry, dict) and "point" in entry and "cut" not in entry and not window and not joined
        out.append({"device": device, "type": device_type(entry), "file": name, "named": bool(named),
                    "exists": path.is_file(), "labels": cut_labels(deck_text, layout, device),
                    "dim": 3 if window else 2.5 if joined else 1 if point else 2, "mesh3d": entry.get("mesh3d") or {} if window else None,
                    "extrude": entry.get("extrude") or {} if joined else None,
                    "width_um": entry.get("width_um") if window or joined else None})
        if path.is_file():
            item = files.setdefault(name, {"text": path.read_text(encoding="utf-8"), "users": [], "problems": []})
            item["users"].append(device)
    for name, item in files.items():
        item["problems"] = check(item["text"], name)
        item["contacts"] = file_contacts(item["text"])
        item["physics"] = file_physics(item["text"])
    return {"devices": out, "files": files, "folder": str(folder)}


def check(text: str, name: str = "") -> list[str]:
    """What the parser says about a Genius file (its {{factor}} defaults filled in)."""
    from runner import factors, render_deck
    try:
        device_deck.parse(render_deck(text, factors(text)), name)
    except (ValueError, KeyError) as error:
        return [str(error)]
    return []


def starter(device: str, kind: str, labels: list[str]) -> str:
    """A starter Genius file for a device of type `kind` with contacts on its cut's labels."""
    kind = kind.casefold()
    p_type = kind in PMOS_LIKE
    lower = {label.casefold(): label for label in labels}

    def on(name):
        label = lower.get(name) or next((v for k, v in lower.items() if name in k), None)
        return f" Label={label}" if label and label != name else ("" if label else "  # no label named " + name)

    if kind not in {"nmos", "pmos", "nfet", "pfet", "npn", "pnp"}:
        contacts = []
        for label in labels:
            if "gate" in label.casefold():
                contacts.append(f"CONTACT Type=GateContact  ID={label} WorkFunction=4.17")
            else:
                contacts.append(f"CONTACT Type=OhmicContact ID={label}")
        if not any(k in lower for k in ("backside", "collector", "cathode", "body", "substrate")):
            contacts.append("CONTACT Type=OhmicContact ID=backside Label=backside")
        if not contacts:
            contacts.append("CONTACT Type=OhmicContact ID=anode  # add GDS labels or Label=backside")
        return "\n".join([
            f"# Genius tests of {device} ({kind.upper()}): run on its final process structure.",
            "# CONTACT ID=<name> sits on the conductor under the GDS label of that name in the device's cut",
            "# (Label=backside: the wafer backside). Use '+ Add test...' to add a Generic solve or sweep.",
            "physics mobility=IALM",
            "",
            *contacts,
            "",
            "test custom prefix=solve",
            "EXPORT VTKFile=solve.vtu",
            ""])
    if kind in BIPOLAR:
        sign = "-" if kind == "pnp" else ""
        return "\n".join([
            f"# Genius tests of {device} ({kind.upper()}): run on its final process structure.",
            "# CONTACT ID=<name> sits on the conductor under the GDS label of that name in the device's cut.",
            "physics mobility=default",
            "",
            "CONTACT Type=OhmicContact ID=emitter" + on("emitter"),
            "CONTACT Type=OhmicContact ID=base" + on("base"),
            "CONTACT Type=OhmicContact ID=collector" + on("collector"),
            "",
            f"test gummel vce={sign}2 vbe.stop={sign}0.9",
            f"test icvce ib={sign}1e-6,{sign}2e-6,{sign}3e-6 vce.stop={sign}10",
            ""])
    sign = "-" if p_type else ""
    work = "5.29" if p_type else "4.17"
    body = "" if "body" in lower else " Label=backside"
    return "\n".join([
        f"# Genius tests of {device} ({kind.upper()}): run on its final process structure.",
        "# CONTACT ID=<name> sits on the conductor under the GDS label of that name in the device's cut",
        "# (Label=backside: the wafer backside). Biases are in this device's own polarity.",
        f"# Gate work function: {'p+ poly 5.29 eV (n+ poly: 4.17)' if p_type else 'n+ poly 4.17 eV (p+ poly: 5.29)'}.",
        "physics mobility=IALM qf=1e10 vandort=on",
        "",
        "CONTACT Type=OhmicContact ID=body" + (body or on("body")),
        "CONTACT Type=OhmicContact ID=drain" + on("drain"),
        f"CONTACT Type=GateContact  ID=gate WorkFunction={work}" + on("gate"),
        "CONTACT Type=OhmicContact ID=source" + on("source"),
        "",
        "# VT, gm, SS and Idlin at the low VDS; DIBL, Idsat and Ioff at the high VDS",
        f"test transfer vds={sign}0.1 vds.high={sign}3.3 vgs.stop={sign}3.3 criterion=1e-7",
        f"test output vgs={sign}1,{sign}2,{sign}3.3 vds.stop={sign}3.3",
        ""])


def safe_name(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.inp", name or ""):
        raise ValueError("Name the file like nmos.inp (letters, digits, _ . -).")
    return name


def create_file(deck: Path, layout: Path, device: str, *, name: str | None = None, share: str | None = None,
                deck_text: str = "") -> str:
    """Give a device a Genius file: a new starter file (name, default <device>.inp) or an existing file
    of the genius folder to share (share). devices.json names the file when it is not <device>.inp.
    Returns the file name."""
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    entry = data.get("devices", {}).get(device)
    if entry is None:
        raise ValueError(f"{Path(layout).name} has no device {device}.")
    folder = Path(deck).parent / device_deck.FOLDER
    if share:
        name = safe_name(share)
        if not (folder / name).is_file():
            raise ValueError(f"{device_deck.FOLDER}/{name} does not exist.")
    else:
        name = safe_name(name or f"{device}.inp")
        path = folder / name
        if path.exists():
            raise ValueError(f"{device_deck.FOLDER}/{name} exists already: share it instead, or choose another name.")
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(starter(device, device_type(entry), cut_labels(deck_text, layout, device)), encoding="utf-8")
    if name == f"{device}.inp":            # found by its name: devices.json need not name it
        if "genius" not in entry:
            return name
        entry.pop("genius")
    else:
        entry["genius"] = name
    device_specs.save(Path(layout), data)
    return name


def vocabulary() -> dict:
    """Completion of the page's Genius editor: the workbench cards and their keywords."""
    tests = [{"name": kind, "detail": "test kind"} for kind in device_deck.KINDS]
    seen = set()
    for keys in device_deck.KEYS.values():
        for key in keys:
            if key not in seen:
                seen.add(key)
                tests.append({"name": key, "detail": ""})
    return {
        "physics": [{"name": item.name, "detail": ""} for item in fields(DeviceModels)],
        "contact": [{"name": n, "detail": d} for n, d in (("Type", "GateContact | OhmicContact"), ("ID", "electrode"),
                    ("WorkFunction", "eV"), ("Label", "GDS label | backside | a+b"), ("Material", "conductor"))],
        "test": tests,
        "method": [{"name": n, "detail": ""} for n in ("Type", "NS", "LS", "MaxIteration")],
    }


# ---- the device mesh of a 3D device (devices.json "mesh3d", fab_3d.mesh_options)

MESH3D_FORM = [
    _f("elements", "Elements", "prism: boxes split in two prisms (exact, largest). hybrid: the plane re-triangulated "
       "to the doping, far fewer nodes (the shipped 3D example).", "prism", ["prism", "hybrid"]),
    _f("depth", "Silicon depth (µm)", "Silicon kept below the active surface; the body contact is its bottom.", "2.5"),
    _f("h_field", "Spacing above the surface (µm)", "Largest y spacing over poly, LOCOS and spacers: 0.05 cuts the "
       "nodes about 3x with Id within 0.5 %.", "0.02"),
    _f("ratio", "Spacing growth", "y spacing growth per level away from interfaces (1.4: fewer nodes).", "1.25"),
    _f("h_surface", "Spacing at the silicon surface (µm)", "y spacing at the silicon surface and the gate "
       "dielectric.", "0.001"),
    _f("h_bulk", "Largest spacing in the silicon (µm)", "y spacing in the substrate.", "0.2"),
    _f("follow", "Levels follow the surface", "yes: smooth levels along the silicon surface (planar and LOCOS "
       "devices). no: flat levels, for fins and other vertical silicon walls.", "yes", ["yes", "no"]),
    _f("field_depth", "Fine levels down to (µm)", "Optional: depth below the active surface that keeps the spacing "
       "above the surface (fins: the fin height plus about 0.02). Empty: the deepest silicon surface.", ""),
    _f("active_mask", "Active silicon mask", "The mask drawn over the active silicon (a fin mask).",
       "ACTIVE"),
    _f("crop_x", "Crop x (µm)", "Optional: low, high in window coordinates. Crop to the contacts plus about 0.4 µm "
       "of field; leave empty for the whole window.", ""),
    _f("crop_z", "Crop z (µm)", "Optional: low, high in window coordinates (the gate pad can go).", ""),
    _f("width_um", "Drawn width (µm)", "Divides the 3D currents in the Results table to compare with 2D (per µm), "
       "and turns the physics card's contact_res (Ω·µm) into Ω per contact.", ""),
]


MESH3D_WORDS = ("elements", "active_mask")


def mesh3d_values(values: dict) -> tuple[dict, float | None]:
    """(the "mesh3d" entry, width_um) from the form's text values; defaults are left out."""
    defaults = {f["name"]: f["default"] for f in MESH3D_FORM}
    out = {}
    for key in ("elements", "active_mask", "depth", "h_surface", "h_field", "h_bulk", "field_depth", "ratio"):
        value = str(values.get(key, "")).strip()
        if value and value != defaults[key]:
            out[key] = value if key in MESH3D_WORDS else _number(value, key)
    if str(values.get("follow", "")).strip() == "no":
        out["follow"] = False
    for key in ("crop_x", "crop_z"):
        value = str(values.get(key, "")).strip()
        if value:
            parts = [part for part in re.split(r"[,\s]+", value) if part]
            if len(parts) != 2:
                raise ValueError(f"{key}: write low, high (µm).")
            low, high = (_number(part, key) for part in parts)
            if low >= high:
                raise ValueError(f"{key}: low must be below high.")
            out[key] = [low, high]
    width = str(values.get("width_um", "")).strip()
    return out, (_number(width, "width_um") if width else None)


def _number(text: str, what: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"{what}: {text!r} is not a number.") from None
    if not value > 0 and what not in {"crop_x", "crop_z"}:
        raise ValueError(f"{what} must be positive.")
    return value


def mesh3d_form(entry: dict) -> list[dict]:
    """The form of a 3D device's mesh settings, filled from its devices.json entry."""
    mesh = entry.get("mesh3d") or {}
    out = []
    for field in MESH3D_FORM:
        field = dict(field)
        key = field["name"]
        if key == "width_um" and entry.get("width_um") is not None:
            field["default"] = f"{entry['width_um']:g}"
        elif key in ("crop_x", "crop_z") and key in mesh:
            field["default"] = ", ".join(f"{v:g}" for v in mesh[key])
        elif key in mesh:
            field["default"] = ("yes" if mesh[key] else "no") if key == "follow" else (
                str(mesh[key]) if key in MESH3D_WORDS else f"{mesh[key]:g}")
        out.append(field)
    return out


def save_mesh3d(layout: Path, device: str, values: dict) -> dict:
    """Write a 3D device's mesh settings (and width) into devices.json; gives the new entry."""
    import fab_3d
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    entry = (data.get("devices") or {}).get(device)
    if not (isinstance(entry, dict) and "window" in entry and "cut" not in entry):
        raise ValueError(f"{device} is not a 3D window.")
    mesh, width = mesh3d_values(values)
    shown = {f["name"] for f in MESH3D_FORM}      # settings the form does not show stay (top_cap, half_z)
    mesh = {**{k: v for k, v in (entry.get("mesh3d") or {}).items() if k not in shown}, **mesh}
    fab_3d.check_mesh(mesh, device)          # what the run will accept, before anything is written
    if mesh:
        entry["mesh3d"] = mesh
    else:
        entry.pop("mesh3d", None)
    if width is None:
        entry.pop("width_um", None)
    else:
        entry["width_um"] = width
    device_specs.save(Path(layout), data)
    return entry


# ---- the joined mesh of a 2.5D device (devices.json "extrude", fab_25d)

EXTRUDE_FORM = [
    _f("width_um", "Drawn width (µm)", "The channel width. The mesh models half of it (Z = 0 is the middle of the channel, "
       "on the base cut): the Results table divides the currents by width_um / 2 to give them per µm.", ""),
    _f("half_width", "Active edge at Z (µm)", "Optional: where the active area ends across the width, from the base cut. "
       "Empty: width_um / 2.", ""),
    _f("dy_step", "Surface drop per Z plane (µm)", "The Z planes follow the width cuts' silicon surface: a new plane "
       "once it has dropped this much (or its whole drop so far, if more) since the last one, so the bird's beak tip "
       "is resolved finely and the thick field oxide coarsely. Smaller: more planes; each adds one copy of the base "
       "cut's nodes.", "0.02"),
    _f("dz_max", "Largest Z plane spacing (µm)", "Where the surface does not change (the middle of the channel, under "
       "the field oxide) the planes are at most this far apart.", "0.5"),
    _f("recess", "Carve below the surface (µm)", "Each width cut sits with its silicon surface at the base cut on the "
       "base cut's surface; its oxide is carved only where its silicon lies deeper than this below that surface "
       "(the LOCOS edge), so that Å differences between the two process runs do not cut into the channel.", "0.005"),
    _f("blend", "Doping from the width cuts", "scale: the base cut's doping, changed across the width as the width "
       "cut's changes from its value at the base cut (a S/D that ends at the active edge falls off, a field implant "
       "is added); Z = 0 stays the 2D device. max: the larger of the two. add: summed. replace: the width cut's.",
       "scale", ["scale", "max", "add", "replace"]),
    _f("carve", "Carve their oxide", "yes: silicon where a width cut has oxide becomes oxide (LOCOS bird's beak, "
       "field oxide under the poly).", "yes", ["yes", "no"]),
    _f("crop_x", "Crop X (µm)", "Optional: low, high in base cut X. Smaller meshes run faster; keep the contacts.", ""),
    _f("y_max", "Depth (µm)", "Optional: the deepest y kept (the body contact is the bottom of the silicon).", ""),
]


def extrude_form(entry: dict) -> list[dict]:
    """The form of a 2.5D device's joined mesh, filled from its devices.json entry; one X-range field
    per width cut (empty: where its masks match, fab_25d.plan_join)."""
    raw = entry.get("extrude") or {}
    out = []
    for field in EXTRUDE_FORM:
        field = dict(field)
        key = field["name"]
        if key == "width_um" and entry.get("width_um") is not None:
            field["default"] = f"{entry['width_um']:g}"
        elif key == "crop_x" and key in raw:
            field["default"] = ", ".join(f"{v:g}" for v in raw[key])
        elif key == "carve" and key in raw:
            field["default"] = "yes" if raw[key] else "no"
        elif key in raw:
            field["default"] = str(raw[key]) if key == "blend" else f"{raw[key]:g}"
        out.append(field)
    for cut in (entry.get("join") or {}).get("cuts") or []:
        spans = (raw.get("x_ranges") or {}).get(cut)
        out.append(_f("x_ranges:" + cut, f"X ranges of {cut} (µm)", "Optional: where this width cut applies along the base "
                      "cut, as low-high, low-high. Empty: where the masks across the width match its own (Devices shows it).",
                      ", ".join(f"{lo:g}-{hi:g}" for lo, hi in spans) if spans else ""))
    return out


def extrude_values(values: dict) -> tuple[dict, float | None]:
    """(the "extrude" entry, width_um) from the form's text values; defaults are left out."""
    import fab_25d
    out = {}
    for key in ("half_width", "dy_step", "dz_max", "recess", "y_max"):
        value = str(values.get(key, "")).strip()
        if value and not (key in fab_25d.DEFAULTS and float(value or 0) == fab_25d.DEFAULTS[key]):
            out[key] = _number(value, key)
    blend = str(values.get("blend", "")).strip() or fab_25d.DEFAULTS["blend"]
    if blend != fab_25d.DEFAULTS["blend"]:
        out["blend"] = blend
    if str(values.get("carve", "yes")).strip() == "no":
        out["carve"] = False
    value = str(values.get("crop_x", "")).strip()
    if value:
        parts = [part for part in re.split(r"[,\s]+", value) if part]
        if len(parts) != 2:
            raise ValueError("crop_x: write low, high (µm).")
        out["crop_x"] = [float(parts[0]), float(parts[1])]
    ranges = {}
    for key, value in values.items():
        if key.startswith("x_ranges:") and str(value).strip():
            spans = []
            for part in re.split(r"[,;]\s*", str(value).strip()):
                match = re.fullmatch(r"\s*(-?[\d.eE+]+)\s*(?:-|to|–)\s*(-?[\d.eE+]+)\s*", part)
                if not match:
                    raise ValueError(f"{key[9:]}: write the X ranges as low-high, low-high (µm).")
                spans.append([float(match[1]), float(match[2])])
            ranges[key[9:]] = spans
    if ranges:
        out["x_ranges"] = ranges
    width = str(values.get("width_um", "")).strip()
    return out, (_number(width, "width_um") if width else None)


def save_extrude(layout: Path, device: str, values: dict) -> dict:
    """Write a 2.5D device's mesh settings (and width) into devices.json; gives the new entry."""
    import fab_25d
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    entry = (data.get("devices") or {}).get(device)
    if not fab_25d.is_joined(entry):
        raise ValueError(f"{device} is not a 2.5D device.")
    raw, width = extrude_values(values)
    fab_25d.check_extrude(raw, device)       # what the run will accept, before anything is written
    if raw:
        entry["extrude"] = raw
    else:
        entry.pop("extrude", None)
    if width is None:
        entry.pop("width_um", None)
    else:
        entry["width_um"] = width
    device_specs.save(Path(layout), data)
    return entry
