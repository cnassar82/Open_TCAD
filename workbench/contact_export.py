"""Prepare explicitly assigned SUPREM4 contacts for the existing Genius exporter."""

from dataclasses import asdict, dataclass, fields, replace
from math import isfinite
from pathlib import Path
import shutil
import sys
import tempfile

from electrical import IDENTIFIER
from runner import ROOT

VIEWER_DIR = str(ROOT / "suprem_viewer")
if VIEWER_DIR not in sys.path:
    sys.path.insert(0, VIEWER_DIR)

from make_genius_contacts import (  # noqa: E402
    SUPREM_MATERIAL_TO_TIF, build_edges, insulator_interfaces, write_deck, write_tif,
)

TERMINALS = {
    "MOSFET": (("Source", "ohmic"), ("Drain", "ohmic"), ("Gate", "gate"), ("Body", "ohmic")),
    "Diode": (("Anode", "ohmic"), ("Cathode", "ohmic")),
    "BJT": (("Emitter", "ohmic"), ("Base", "ohmic"), ("Collector", "ohmic")),
    "Custom": (),
}
CONDUCTORS = {4, 6, 9, 10, 11}   # poly, Al, Ti, TiSi2, Mo: touching ones form one electrode


BBT_MODELS = ("off", "local", "hurkx")
QUANTUM_MODELS = ("off", "on", "holes")
MOBILITY_MODELS = ("Genius default", "IALM", "Lucent", "Philips", "Lombardi", "HP", "Constant")
# A deck line "# @env NAME=VALUE" sets NAME in that Genius job's environment (runner.deck_environment);
# Genius reads some model switches, such as the van Dort quantum correction, from its environment.
ENV_DIRECTIVE = "# @env"


@dataclass(frozen=True)
class DeviceModels:
    """Genius physics written into the equilibrium deck.  The defaults keep the plain export; the
    UCB CMOS180 Table 6 runs (decks/ucbcmos180/prepare_electrical.py) used CMOS180."""
    mobility: str = "Genius default"
    # fixed charge on every semiconductor/insulator interface (Si, PolySi with Ox, Nit; cm^-2).  Written
    # for every such interface, also when 0: Genius' own default is +1e10 (2026-12-02, audit G5)
    qf: float = 0.0
    fermi: bool = False          # Fermi-Dirac statistics (Boltzmann when False)
    damping: bool = True         # potential damping, 80 Newton iterations (robust start)
    # Gate depletion (2026-11-30): keep the poly a doped semiconductor (Genius PolySi) contacted by
    # the silicide / metal on top, instead of an ideal metal gate.  poly_active_max caps the
    # electrically active poly doping (cm^-3; 0 = SUPREM's value): SUPREM-IV activates all poly
    # dopant, but real poly holds much of it inactive at grain boundaries (CMOS161 C-V: 2e19).
    poly_depletion: bool = False
    poly_active_max: float = 0.0
    # van Dort (1994) quantum-mechanical band-gap widening in the inversion layer (Genius
    # GENIUS_VANDORT=1).  It raises |Vt| by roughly 0.1 V at 10 nm oxides (CMOS161 calibration).
    vandort: bool = False
    # Lumped resistance of each source/drain contact (ohm x um of width; Genius CONTACT Res for its
    # Z.Width = 1 um). For example CMOS161 Table 8: Rc 79 / 16 ohm on W = 2.5 um -> 198 / 40 ohm um.
    contact_res: float = 0.0
    # Interface trap density (cm^-2 eV^-1) on every Si / insulator interface, uniform over the gap:
    # acceptor-like above midgap, donor-like below, as 12 Genius trap levels 0.1 eV apart (2026-12-10).
    # Low-temperature films need it: the SiOG PFET (Nassar 2011, 50 nm LPCVD oxide, 600 C) fits 1e12.
    dit: float = 0.0
    # Charge that scatters the channel carriers of IALM (its NINT, cm^-2, one value for both carriers). It
    # belongs to the process: set the same value on the NMOS and the PMOS of one process. It changes only the
    # mobility, not the electrostatics (that is qf and dit). None = Genius' default; 0 = no such scattering.
    nint: float | None = None
    # off; on = density-gradient electrons, holes = holes, in silicon (Genius Type=QDDM; replaces the van
    # Dort correction). The carrier of the channel is the one that needs it. Thin
    # fins and films, where both surfaces confine the carriers (2026-12-22, 6-14 nm slabs against
    # Schroedinger-Poisson).
    quantum: str = "off"
    # Band-to-band tunneling (gate-induced drain leakage): local = the field alone, A F^P exp(-B/F);
    # hurkx = the same times Hurkx's carrier factor (no net tunneling in equilibrium). The factor can lower
    # the leakage 100x (10 nm FinFET, 2026-12-22), so A and B fitted without it need local. Parameters:
    # Genius' Si defaults unless the file has a PMI Type=Band card (A.BTBT, B.BTBT, P.BTBT).
    bbt: str = "off"

    def __post_init__(self):
        if isinstance(self.quantum, bool):          # projects saved before holes were an option
            object.__setattr__(self, "quantum", "on" if self.quantum else "off")     # the class is frozen

    @property
    def density_gradient(self) -> str:
        """The MODEL parameter of the density-gradient carrier, or an empty string."""
        return {"on": "DG.Elec=true", "holes": "DG.Hole=true"}.get(self.quantum, "")

    def check(self):
        if self.quantum not in QUANTUM_MODELS:
            raise ValueError(f"quantum= is one of {', '.join(QUANTUM_MODELS)}.")
        if self.mobility not in MOBILITY_MODELS:
            raise ValueError(f"Unknown mobility model {self.mobility}.")
        if self.bbt not in BBT_MODELS:
            raise ValueError(f"bbt= is one of {', '.join(BBT_MODELS)}.")
        if not isfinite(self.qf) or abs(self.qf) > 1e14:
            raise ValueError("Enter an interface charge between -1e14 and 1e14 cm^-2.")
        if not isfinite(self.poly_active_max) or not 0 <= self.poly_active_max <= 1e22:
            raise ValueError("Enter an active poly limit between 0 (none) and 1e22 cm^-3.")
        if not isfinite(self.contact_res) or not 0 <= self.contact_res <= 1e6:
            raise ValueError("Enter a contact resistance between 0 and 1e6 ohm um.")
        if not isfinite(self.dit) or not 0 <= self.dit <= 1e14:
            raise ValueError("Enter an interface trap density between 0 and 1e14 cm^-2 eV^-1.")
        if self.nint is not None:
            if not isfinite(self.nint) or not 0 <= self.nint <= 1e14:
                raise ValueError("Enter a scattering charge (nint) between 0 and 1e14 cm^-2.")
            if self.mobility != "IALM":
                raise ValueError("nint= is a parameter of the IALM mobility: it needs mobility=IALM.")


    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data, **overrides):
        """Models from a saved project; unknown keys are rejected, missing keys keep their defaults."""
        known = {field.name for field in fields(cls)}
        values = {**(data or {}), **overrides}
        unknown = sorted(set(values) - known)
        if unknown:
            raise ValueError(f"Unknown device model setting(s): {', '.join(unknown)}.")
        models = cls(**values)
        models.check()
        return models


CMOS180 = DeviceModels(mobility="Lucent", qf=1e10, fermi=False, damping=True)
# The calibrated device set of the 2026 release (CMOS161 benchmark, suprem4/doc/ucb_cmos161_benchmark.md):
# IALM mobility with its calibrated Si MOS defaults and the van Dort QM correction.
CALIBRATED_2026 = DeviceModels(mobility="IALM", qf=1e10, fermi=False, damping=True, vandort=True)


def contact_mesh(triangles, regions, contacts, conductors=CONDUCTORS):
    if not contacts:
        raise ValueError("Assign at least one contact before generating a Genius deck.")
    unsupported = {region.mat_id for region in regions.values()} - SUPREM_MATERIAL_TO_TIF.keys()
    if unsupported:
        materials = ", ".join(map(str, sorted(unsupported)))
        raise ValueError(f"The Genius exporter cannot translate SUPREM4 material IDs {materials}. "
                         "Use a device checkpoint with supported materials.")
    names = [contact.name.casefold() for contact in contacts]
    if any(not IDENTIFIER.fullmatch(contact.name) for contact in contacts) or len(set(names)) != len(names):
        raise ValueError("Contact names must be unique Genius labels, without spaces.")
    edges, numbers, owners = build_edges(triangles)
    by_number = {numbers[edge]: edge for edge in edges}
    links = {index: set() for index, region in regions.items() if region.mat_id in conductors}
    for shared in owners.values():
        conductive = shared & links.keys()
        for index in conductive:
            links[index].update(conductive - {index})

    # a contact wired to several conductors (Label=a+b: force and sense fingers) is one electrode
    for contact in contacts:
        for other in contact.tied or ():
            if contact.region in links and other in links:
                links[contact.region].add(other)
                links[other].add(contact.region)

    group_of = {}
    for index in links:
        if index in group_of:
            continue
        stack = [index]
        group_of[index] = index
        while stack:
            for other in links[stack.pop()]:
                if other not in group_of:
                    group_of[other] = index
                    stack.append(other)

    assigned_groups = {}
    selected_edges = set()
    for contact in contacts:
        if contact.kind not in {"ohmic", "gate"}:
            raise ValueError(f"Unsupported contact type for {contact.name}.")
        if contact.kind == "gate" and (not isfinite(contact.work_function) or contact.work_function <= 0):
            raise ValueError(f"Enter a positive gate work function for {contact.name}.")
        if contact.target == "region":
            group = group_of.get(contact.region)
            if group is None:
                raise ValueError(f"Select a metal or polysilicon region for {contact.name}. "
                                 "Use exposed edges for a direct semiconductor contact."
                                 + (" With gate depletion on, contact the gate on the silicide or metal "
                                    "above the poly." if 4 not in conductors else ""))
            if group in assigned_groups:
                other = assigned_groups[group]
                raise ValueError(f"{other} and {contact.name} are on the same connected conductor.")
            assigned_groups[group] = contact.name
            continue
        if contact.target != "boundary" or contact.kind == "gate":
            raise ValueError(f"Assign a gate to a metal or polysilicon region for {contact.name}.")
        if not contact.edges:
            raise ValueError(f"Select at least one exposed semiconductor edge for {contact.name}.")
        for number in contact.edges:
            adjoining = owners.get(by_number.get(number), ())
            if len(adjoining) != 1 or regions[next(iter(adjoining))].mat_id != 3:
                raise ValueError(f"{contact.name} includes an edge that is not exposed silicon.")
            if number in selected_edges:
                raise ValueError(f"An edge for {contact.name} is already assigned to another contact.")
            selected_edges.add(number)

    unassigned = sorted(set(group_of.values()) - assigned_groups.keys())
    if unassigned:
        ids = ", ".join(map(str, unassigned))
        raise ValueError(f"Assign a terminal to each conductive island before export. Unassigned regions: {ids}.")

    representatives = sorted({group_of.get(i, i) for i in regions})
    renumber = {old: i for i, old in enumerate(representatives, start=1)}

    def region_number(index):
        return renumber[group_of.get(index, index)]

    new_regions = {number: replace(regions[index], idx=number)
                   for index, number in renumber.items()}
    new_tris = [replace(tri, region=region_number(tri.region)) for tri in triangles]
    _, new_edge_numbers, _ = build_edges(new_tris)
    new_contacts = [
        replace(contact, region=region_number(contact.region)) if contact.target == "region"
        else replace(contact, edges=sorted(new_edge_numbers[by_number[edge]] for edge in contact.edges))
        for contact in contacts
    ]
    return new_tris, new_regions, new_contacts


def tif_region_names(tif):
    """region index -> (TIF material, name) as written in the TIF file"""
    names = {}
    for line in Path(tif).read_text().splitlines():
        if line.startswith("r "):
            _, idx, material, name = line.split()[:4]
            names[int(idx)] = (material, name)
    return names


TRAP_LEVELS = 12   # 0.1 eV apart over the Si gap, the midgap at the boundary between them
OXYNITRIDE_PERMITTIVITY = 6.5   # relative permittivity of SUPREM OxNi (mat_id=5) in Genius SiO2 PMI


def trap_lines(region, interfaces, dit):
    """Genius PMI trap cards for a uniform Dit (cm^-2 eV^-1) on each insulator interface of a Si region.
    Energies are from midgap (Genius Et); the upper half is acceptor-like, the lower half donor-like, so
    the interface is neutral with the Fermi level at midgap."""
    if not dit > 0:
        return []
    step = 1.12 / TRAP_LEVELS
    own = [name for name in interfaces if name.startswith(f"{region}_to_") or name.endswith(f"_to_{region}")]
    lines = []
    for name in own:
        for k in range(TRAP_LEVELS):
            energy = -0.56 + (k + 0.5) * step
            kind = "Acceptor" if energy > 0 else "Donor"
            lines.append(f"PMI Region={region} Type=Trap string<Type>=Interface string<interface>={name} "
                         f"string<chargetype>={kind} double<energy>={energy:.4f} "
                         f"double<IF.Density>={dit * step:.4g} double<sigman>=1e-15 double<sigmap>=1e-15")
    return lines


def write_model_deck(deck, tif, triangles, contacts, models, regions=None):
    """the equilibrium deck with the chosen models (Genius interface IDs are the sorted region names)"""
    models.check()
    names = tif_region_names(tif)
    silicon = [name for material, name in names.values() if material == "Si"]
    poly = [name for material, name in names.values() if material == "PolySi"]
    oxynitrides = [names[idx][1] for idx, reg in (regions or {}).items()
                   if reg.mat_id == 5 and idx in names]
    # every Si/PolySi - Ox/Nit interface (2026-12-02, audit G5); contact_mesh gives dense region ids,
    # so the TIF indices are the triangle region ids
    interfaces = insulator_interfaces(triangles, names)
    lines = [f"{ENV_DIRECTIVE} GENIUS_VANDORT=1"] if models.vandort and not models.density_gradient else []
    lines += ["GLOBAL TExternal=300 DopingScale=1e18 Z.Width=1.0", "", f'IMPORT TIFFile="{Path(tif).name}"', ""]
    for contact in contacts:
        if contact.target == "region":
            if contact.kind == "gate" and models.poly_depletion:   # electrode on the doped poly
                lines.append(f"CONTACT  Type=OhmicContact ID={contact.name} Res=0 Cap=0 Ind=0")
            elif contact.kind == "gate":
                lines.append(f"CONTACT  Type=GateContact  ID={contact.name} "
                             f"WorkFunction={contact.work_function:g} Res=0 Cap=0 Ind=0")
            else:   # a source / drain (or other ohmic) electrode: the lumped contact resistance
                lines.append(f"CONTACT  Type=OhmicContact ID={contact.name} Res={models.contact_res:g} Cap=0 Ind=0")
    for contact in contacts:
        if contact.target == "boundary":
            lines.append(f"BOUNDARY Type={contact.genius_type} ID={contact.name} Res=0 Cap=0 Ind=0")
    # unconditional, QF=0 included (Genius would otherwise apply +1e10) (2026-12-02, audit G5)
    lines += [f"BOUNDARY Type=InsulatorInterface ID={name} QF={models.qf:g}" for name in interfaces]
    for region in oxynitrides:
        lines.append(f"PMI Region={region} Type=Basic real<PERMITTI>={OXYNITRIDE_PERMITTIVITY:g}")
    for region in silicon:
        if models.mobility != "Genius default":
            charge = "" if models.nint is None else f" real<NINT>={models.nint:g}"
            lines.append(f"PMI Region={region} Type=Mobility Model={models.mobility}{charge}")
        lines += trap_lines(region, interfaces, models.dit)
        trap = " Trap=true" if models.dit > 0 else ""
        extra = (f" {models.density_gradient}" if models.density_gradient else "") + (f" BBT={models.bbt}" if models.bbt != "off" else "")
        lines.append(f"MODEL Region={region} Fermi={'true' if models.fermi else 'false'}{trap}{extra}")
    # Heavily doped polysilicon gates (~1e19-4e19 cm^-3) are degenerate: always use Fermi-Dirac
    # statistics in PolySi so gate workfunction and poly depletion are accurate even when the Si
    # channel uses Boltzmann statistics.
    for region in poly:
        lines.append(f"MODEL Region={region} Fermi=true")
    method = "MaxIteration=80 Damping=Potential" if models.damping else "MaxIt=30"
    lines += ["", f"METHOD Type={'QDDM' if models.density_gradient else 'DDML1'} NS=Basic LS=MUMPS {method}", "SOLVE Type=EQUILIBRIUM", "",
              f"EXPORT VTKFile={Path(tif).stem}_equilibrium.vtu", "", "END"]
    Path(deck).write_text("\n".join(lines) + "\n")


def export_device(destination, source, nodes, triangles, regions, codes, rows, contacts, models=None):
    depletion = models is not None and models.poly_depletion
    triangles, regions, contacts = contact_mesh(triangles, regions, contacts,
                                                CONDUCTORS - {4} if depletion else CONDUCTORS)
    folder = Path(tempfile.mkdtemp(prefix=f"{source.stem}-device-", dir=destination))
    tif = folder / "device.tif"
    deck = folder / "device.inp"
    try:
        if depletion:   # poly as the PolySi semiconductor, in the regions and the doping rows
            # a local material map instead of changing the module's (2026-12-02, audit G5); the poly cap
            # acts on the exported Accept + Donor, so it also works for structures without *Active
            # columns (write_tif warns then) - the old *Active-column scaling was a silent no-op there
            write_tif(tif, nodes, triangles, regions, codes, rows, body_tol=1e-6, contacts=contacts,
                      material_map={**SUPREM_MATERIAL_TO_TIF, 4: "PolySi"},
                      doping_cap={4: models.poly_active_max} if models.poly_active_max else None)
        else:
            write_tif(tif, nodes, triangles, regions, codes, rows, body_tol=1e-6, contacts=contacts)
        if models is None:
            write_deck(deck, tif, contacts)
        else:
            write_model_deck(deck, tif, triangles, contacts, models, regions=regions)
    except (OSError, ValueError, RuntimeError):
        shutil.rmtree(folder)
        raise
    return deck, tif
