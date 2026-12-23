"""Per-device Genius input files: the electrical tests a mask-deck device runs on its process structure.

A device of the layout's devices.json runs `genius/<device>.inp` beside the process deck, or the file its
entry names (`"genius": "nmos.inp"`, so devices can share one). A device without a file stops after the
process. The file is Genius input. Two workbench cards stand in for what depends on the mesh the process
makes, and `test` cards write the standard measurements:

    physics mobility=IALM qf=1e10 vandort=on        BOUNDARY / PMI / MODEL for every interface and region
            dit=1e12 adds interface traps (cm-2 eV-1, uniform over the gap) on every Si/insulator interface
            nint=3e11 sets the interface charge that scatters the channel carriers in IALM (cm-2)
    CONTACT Type=GateContact ID=gate WorkFunction=5.29   placed on the conductor under GDS label "gate";
            Label=<label> names another label, Label=backside the wafer backside; Material= picks a conductor;
            Label=a+b wires the conductors under several labels to one electrode (Kelvin force and sense)
    METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIteration=80
    test transfer vds=0.05 vds.high=3.3 vgs.stop=3.3 criterion=1e-7
    SOLVE Type=DCSWEEP ...                           Genius cards after a test run within that test

The workbench writes IMPORT, the CONTACT cards, equilibrium and END, and GLOBAL and METHOD unless the file
has its own. Genius cards before the first test (MODEL, PMI, ...) go into every test's run before equilibrium.
Biases are written in the device's own polarity: a PMOS file has negative voltages.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
import json
from pathlib import Path
import re

from contact_export import CONDUCTORS, MOBILITY_MODELS, DeviceModels
from electrical import MEASUREMENTS

FOLDER = "genius"
COMMENT = re.compile(r"""("[^"]*"|'[^']*')|#.*$""")
TOKEN = re.compile(r"""[^\s=]+\s*=\s*(?:"[^"]*"|'[^']*'|\S+)|\S+""")
KINDS = {"transfer": MEASUREMENTS[1], "output": MEASUREMENTS[0], "bvdss": MEASUREMENTS[2], "cv": MEASUREMENTS[3],
         "gummel": MEASUREMENTS[4], "icvce": MEASUREMENTS[5], "custom": "custom"}
CUSTOM = "custom"
# test card keyword -> measurement_cards field, per test
KEYS = {
    "transfer": {"drain": "drain", "gate": "gate", "source": "source", "body": "body", "prefix": "prefix",
                 "vds": "drain_bias", "vds.high": "drain_bias_high", "vgs.start": "start", "vgs.stop": "stop",
                 "vgs.step": "sweep_step", "ramp": "ramp_step", "criterion": "criterion", "vbs": "body_biases",
                 "phi_b": "phi_b"},
    "output": {"drain": "drain", "gate": "gate", "source": "source", "prefix": "prefix", "vgs": "levels",
               "vds.stop": "stop", "vds.step": "sweep_step", "ramp": "ramp_step"},
    "bvdss": {"drain": "drain", "gate": "gate", "source": "source", "prefix": "prefix", "vds.stop": "stop",
              "vds.step": "sweep_step", "criterion": "criterion", "impact": "impact", "region": "region"},
    "cv": {"gate": "gate", "body": "body", "prefix": "prefix", "vg.start": "start", "vg.stop": "stop",
           "vg.step": "sweep_step", "x_center": "x_center", "half_width": "half_width"},
    "gummel": {"emitter": "emitter", "base": "base", "collector": "collector", "prefix": "prefix",
               "vce": "collector_bias", "vbe.start": "start", "vbe.stop": "stop", "vbe.step": "sweep_step",
               "ramp": "ramp_step"},
    "icvce": {"emitter": "emitter", "base": "base", "collector": "collector", "prefix": "prefix", "ib": "levels",
              "vce.stop": "stop", "vce.step": "sweep_step"},
    "custom": {"prefix": "prefix"},
}
DEFAULTS = {
    "transfer": {"drain": "drain", "gate": "gate", "source": "source", "body": "", "prefix": "transfer", "start": "0",
                 "sweep_step": "0.05", "ramp_step": "0.1", "criterion": "", "drain_bias_high": "",
                 "body_biases": "", "phi_b": ""},
    "output": {"drain": "drain", "gate": "gate", "source": "source", "prefix": "output", "sweep_step": "0.1",
               "ramp_step": "0.1"},
    "bvdss": {"drain": "drain", "gate": "gate", "source": "source", "prefix": "bvdss", "sweep_step": "0.1",
              "criterion": "2.5e-4", "impact": "Existing model", "region": "Silicon"},
    "cv": {"gate": "gate", "body": "body", "prefix": "cv", "sweep_step": "0.1", "x_center": "", "half_width": "0.2"},
    "gummel": {"emitter": "emitter", "base": "base", "collector": "collector", "prefix": "gummel", "start": "0",
               "sweep_step": "0.02", "ramp_step": "0.1"},
    "icvce": {"emitter": "emitter", "base": "base", "collector": "collector", "prefix": "icvce", "sweep_step": "0.1"},
    "custom": {"prefix": "custom"},
}
REQUIRED = {"transfer": ("vds", "vgs.stop"), "output": ("vgs", "vds.stop"), "bvdss": ("vds.stop",),
            "cv": ("vg.start", "vg.stop"), "gummel": ("vce", "vbe.stop"), "icvce": ("ib", "vce.stop"),
            "custom": ("prefix",)}
IMPACT = {"local": "Local", "nonlocal": "Nonlocal", "existing": "Existing model"}
MATERIALS = {"poly": 4, "polysilicon": 4, "aluminum": 6, "aluminium": 6, "al": 6, "titanium": 9, "ti": 9,
             "tisi2": 10, "silicide": 10, "molybdenum": 11, "mo": 11}
CONTACT_TYPES = {"gatecontact": "gate", "ohmiccontact": "ohmic"}
SUPPLIED = {"import", "end"}   # the workbench writes these
ENV_LINE = re.compile(r"^\s*#\s*@env\s")


@dataclass
class DeviceDeck:
    path: str
    models: DeviceModels
    contacts: list = field(default_factory=list)      # contact-map items (implant_study.resolve_contacts)
    options: list = field(default_factory=list)       # Genius cards before the first test
    global_card: str | None = None
    method_card: str | None = None
    tests: list = field(default_factory=list)         # {"kind", "values", "cards": [Genius cards after it]}

    @property
    def contact_map(self):
        return {"version": 1, "contacts": self.contacts}


def device_file(process: Path, layout: Path | None, device: str) -> Path | None:
    """The Genius file a device runs, or None (process only)."""
    entry = {}
    if layout is not None:
        try:
            entry = json.loads(Path(layout).read_text(encoding="utf-8"))["devices"].get(device) or {}
        except (OSError, ValueError, KeyError, AttributeError):
            entry = {}
    named = entry.get("genius") if isinstance(entry.get("genius"), str) else None
    path = Path(process).parent / FOLDER / (named or f"{device}.inp")
    if named and not path.is_file():
        raise ValueError(f"Device {device}: its Genius file {path} does not exist.")
    return path if path.is_file() else None


def is_device_file(path: Path | None) -> bool:
    return path is not None and path.parent.name == FOLDER and path.suffix.lower() == ".inp"


def process_deck(device_path: Path) -> Path:
    """The mask process deck a device file belongs to: the one .in beside its genius folder that has mask cards."""
    from runner import uses_masks
    candidates = [path for path in sorted(device_path.parent.parent.glob("*.in"))
                  if uses_masks(path.read_text(encoding="utf-8", errors="replace"))]
    if len(candidates) != 1:
        raise ValueError(f"Put one mask process deck (.in) beside {device_path.parent} "
                         f"(found {len(candidates)}).")
    return candidates[0]


def users(process: Path, layout: Path, path: Path) -> list[str]:
    """The devices of the layout that run this Genius file."""
    import maskdeck
    names = list(maskdeck.read_devices(layout)[1])
    return [name for name in names if (found := device_file(process, layout, name)) and found.resolve() == path.resolve()]


def tokens(card: str) -> tuple[str, dict[str, str]]:
    words = TOKEN.findall(card)
    params = {}
    for word in words[1:]:
        key, sep, value = word.partition("=")
        params[key.strip()] = value.strip().strip("'\"") if sep else ""
    return words[0], params


def flag(value: str, name: str) -> bool:
    text = value.casefold()
    if text in {"", "on", "true", "t", "yes", "1"}:
        return True
    if text in {"off", "false", "f", "no", "0"}:
        return False
    raise ValueError(f"{name}= takes on or off.")


def physics(params: dict[str, str], line: int) -> DeviceModels:
    names = {item.name: item.type for item in fields(DeviceModels)}
    values = {}
    for key, value in params.items():
        name = key.casefold()
        if name not in names:
            raise ValueError(f"Line {line}: physics has no {key}= (use {', '.join(names)}).")
        if name == "mobility":
            match = [model for model in MOBILITY_MODELS if model.casefold() == value.casefold()
                     or (value.casefold() == "default" and model == "Genius default")]
            if not match:
                raise ValueError(f"Line {line}: mobility= is one of {', '.join(MOBILITY_MODELS)}.")
            values[name] = match[0]
        elif name == "bbt":
            values[name] = value.casefold()
        elif name == "quantum":
            values[name] = "holes" if value.casefold() == "holes" else "on" if flag(value, name) else "off"
        elif names[name] in {"bool", bool}:   # annotations may be strings (from __future__ import annotations)
            values[name] = flag(value, name)
        else:
            try:
                values[name] = float(value)
            except ValueError:
                raise ValueError(f"Line {line}: {key}= needs a number.") from None
    try:
        return DeviceModels.from_dict(values)
    except ValueError as error:
        raise ValueError(f"Line {line}: {error}") from None


def contact(params: dict[str, str], line: int) -> dict:
    known = {key.casefold(): value for key, value in params.items()}
    unknown = set(known) - {"type", "id", "workfunction", "label", "material"}
    if unknown:
        raise ValueError(f"Line {line}: CONTACT here takes Type, ID, WorkFunction, Label and Material "
                         f"(not {', '.join(sorted(unknown))}); contact resistance is physics contact_res=.")
    kind = CONTACT_TYPES.get(known.get("type", "").casefold())
    if kind is None:
        raise ValueError(f"Line {line}: CONTACT Type= is GateContact or OhmicContact.")
    name = known.get("id", "")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]*", name):
        raise ValueError(f"Line {line}: CONTACT needs an ID= electrode name.")
    item = {"name": name, "kind": kind}
    try:
        item["work_function"] = float(known.get("workfunction", "0"))
    except ValueError:
        raise ValueError(f"Line {line}: WorkFunction= needs a number (eV).") from None
    if kind == "gate" and not 2.0 <= item["work_function"] <= 7.0:
        raise ValueError(f"Line {line}: a GateContact needs WorkFunction= in eV (2-7).")
    label = known.get("label", name)
    if label.casefold() == "backside":
        item["target"] = "backside"
        return item
    if any(not part for part in label.split("+")):
        raise ValueError(f"Line {line}: Label= is a GDS label, or labels joined by + (Label=source+source_k).")
    item.update(target="region", label=label, material=None)   # None: any conductor under the label
    if "material" in known:
        material = known["material"].casefold()
        number = MATERIALS.get(material) or (int(material) if material.isdigit() else None)
        if number not in CONDUCTORS:
            raise ValueError(f"Line {line}: Material= is poly, aluminum, titanium, tisi2 or molybdenum.")
        item["material"] = number
    return item


def test(params: dict[str, str], line: int) -> dict:
    if not params:
        raise ValueError(f"Line {line}: write `test transfer|output|bvdss|cv|gummel|icvce|custom key=value ...`.")
    name = next(iter(params))
    if params[name] != "" or name.casefold() not in KINDS:
        raise ValueError(f"Line {line}: the test kind is transfer, output, bvdss, cv, gummel, icvce or custom.")
    name = name.casefold()
    keys = KEYS[name]
    given = {key.casefold(): value for key, value in list(params.items())[1:]}
    unknown = set(given) - set(keys)
    if unknown:
        raise ValueError(f"Line {line}: test {name} takes {', '.join(keys)} (not {', '.join(sorted(unknown))}).")
    missing = [key for key in REQUIRED[name] if not given.get(key)]
    if missing:
        raise ValueError(f"Line {line}: test {name} needs {', '.join(key + '=' for key in missing)}.")
    values = dict(DEFAULTS[name])
    for key, value in given.items():
        if keys[key] == "impact":
            value = IMPACT.get(value.casefold(), value)
        values[keys[key]] = value
    return {"kind": KINDS[name], "values": values, "cards": [], "line": line}


def test_card(kind: str, values: dict[str, str]) -> str:
    """The `test` card for an electrical-wizard measurement (its fields as measurement_cards takes them)."""
    name = next(key for key, value in KINDS.items() if value == kind)
    words = [f"test {name}"]
    for key, field_name in KEYS[name].items():
        value = (values.get(field_name) or "").strip()
        if not value or value == DEFAULTS[name].get(field_name):
            continue
        if field_name == "impact":
            value = next((short for short, long in IMPACT.items() if long == value), value)
        words.append(f"{key}={','.join(value.replace(',', ' ').split())}")
    return " ".join(words)


def parse(text: str, path: str = "") -> DeviceDeck:
    """Read a device file whose {{factor}} values are already filled in."""
    deck = DeviceDeck(str(path), DeviceModels())
    seen_physics = False
    for line, raw in enumerate(text.splitlines(), 1):
        if ENV_LINE.match(raw):   # a Genius environment switch (runner.deck_environment) applies to every run
            deck.options.append(raw.strip())
            continue
        card = COMMENT.sub(lambda match: match[1] or "", raw).strip()
        if not card:
            continue
        word, params = tokens(card)
        command = word.casefold()
        if command == "physics":
            if seen_physics:
                raise ValueError(f"Line {line}: write one physics card.")
            deck.models, seen_physics = physics(params, line), True
        elif command == "contact":
            if deck.tests:
                raise ValueError(f"Line {line}: put CONTACT cards before the first test.")
            item = contact(params, line)
            if any(other["name"].casefold() == item["name"].casefold() for other in deck.contacts):
                raise ValueError(f"Line {line}: electrode {item['name']} is defined twice.")
            deck.contacts.append(item)
        elif command == "test":
            deck.tests.append(test(params, line))
        elif command in SUPPLIED:
            raise ValueError(f"Line {line}: leave out {word}; the workbench writes it.")
        elif command == "global" and not deck.tests:
            deck.global_card = raw.strip()
        elif command == "method" and not deck.tests:
            deck.method_card = raw.strip()
        elif deck.tests:
            deck.tests[-1]["cards"].append(raw.strip())
        elif command in {"solve", "export", "hook"}:
            raise ValueError(f"Line {line}: put {word} after a test card (`test custom prefix=name` for "
                             "a run of your own).")
        else:
            deck.options.append(raw.strip())
    prefixes = [item["values"]["prefix"] for item in deck.tests]
    if len({prefix.casefold() for prefix in prefixes}) != len(prefixes):
        raise ValueError("Give each test its own prefix= (output file names).")
    if len(deck.tests) > 12:
        raise ValueError("Use at most 12 tests per device.")
    if deck.tests and not deck.contacts:
        raise ValueError("Add CONTACT cards for the electrodes the tests use.")
    return deck
