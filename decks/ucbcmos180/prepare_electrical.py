#!/usr/bin/env python3
"""Export the UCB CMOS180 STI cuts (decks/ucbcmos180) for a Genius DD model.

Contacts (the cut has metal on source and drain only; the gate is contacted outside it):
- Source / Drain: each Al line merged with the TiSi2 it lands on, one ohmic conductor;
- Gate: the poly and its TiSi2 cap merged, a gate conductor; dual poly (each gate gets its
  own S/D implant, App. B 41/43): n+ 4.17 eV (NMOS), p+ 4.17 + 1.12 eV (PMOS);
- Body: the backside.
Fixed interface charge QF = 1e10 cm^-2 on every Si/SiO2 interface, as the 2005 report's
MEDICI decks (Baseline Report IV, App. D).  The same --qf is written on every other semiconductor/
insulator interface (PolySi/Ox, Si/Nit; Genius' default there is +1e10 too) (2026-12-02, audit G5).  Active dopants; poly depletion omitted.
"""
import argparse, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'suprem_viewer'))
import make_genius_contacts as mgc
from make_genius_contacts import parse_suprem, region_extents, ContactSpec, write_tif, build_edges, find_body_edges

# TiSi2 (10) is a conductor in the module map; the poly-gate choice uses a per-export copy instead of
# changing the module map (2026-12-02, audit G5)
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--process-results', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
p.add_argument('--qf', type=float, default=1e10)
# --checkpoint silicide: a structure without metal (e.g. CMOS161, as UCB's TSUPREM4 / MEDICI): the
# source / drain electrodes are the two silicide regions on the silicon beside the gate
p.add_argument('--checkpoint', default='metal1')
# --poly-gate semiconductor (2026-11-30): the poly stays a doped semiconductor (Genius PolySi, SUPREM's
# active poly doping, e.g. with act.poly) so gate depletion is modelled; the gate electrode is the
# silicide on the poly (ohmic).  metal: the poly + silicide is one ideal electrode with the work function.
p.add_argument('--poly-gate', choices=['metal', 'semiconductor'], default='metal')
# silicon mobility model (Genius PMI): IALM (default; Lucent + calibrated interface-charge Coulomb
# scattering, overridable via --mobility-params NINT=... etc.), Lucent, HP (as UCB's MEDICI hpmob),
# Philips, Lombardi, Constant
p.add_argument('--mobility', default='IALM')
# lumped source / drain contact resistance, ohm x um of width (each contact; Genius Res for Z.Width = 1 um):
# e.g. Table 8 of CMOS161 (Rc M1-diff 79 / 16 ohm on W = 2.5 um): --contact-res nmos=198 pmos=40
p.add_argument('--contact-res', nargs='*', default=[], help='device=ohm_um pairs')
# mobility model parameters (Genius PMI real<NAME>=value, the model's units), e.g. Lombardi surface
# roughness: --mobility-params DN.LSM=4e13
p.add_argument('--mobility-params', nargs='*', default=[], help='NAME=value pairs')
p.add_argument('--devices', nargs='+', default=['nmos', 'pmos'])
# interface traps on every Si/SiO2 interface: a uniform Dit (cm-2 eV-1) from E_LO to E_HI (eV from Ei, Genius
# convention) as discrete levels 0.1 eV apart, e.g. --dit-acceptor 5e11 0 0.5 (acceptors in the upper half)
p.add_argument('--dit-acceptor', nargs=3, type=float, metavar=('DIT', 'E_LO', 'E_HI'))
p.add_argument('--dit-donor', nargs=3, type=float, metavar=('DIT', 'E_LO', 'E_HI'))
# Boltzmann by default (2026-11-29): with Fermi-Dirac the LOCOS NMOS equilibrium stalls (electron
# residual ~1e-3; Boltzmann converges in ~25 iterations, Fermi from the Boltzmann solution stalls
# again); the Table 6 quantities come from non-degenerate channel / depletion regions
p.add_argument('--statistics', choices=['boltzmann', 'fermi'], default='boltzmann')
a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=False); manifest = {}
WF = {'nmos': 4.17, 'pmos': 4.17 + 1.12}
RC = {k: float(v) for k, v in (x.split('=') for x in a.contact_res)}
AL, POLY, TISI2 = 6, 4, 10
for device in a.devices:
    wf = WF[device]; d = a.output / device; d.mkdir(); original = a.process_results / device / f'{a.checkpoint}.str'
    nodes, tris, regions, codes, rows = parse_suprem(original, auto_name_electrodes=False)
    bounds = region_extents(nodes, tris)
    _, edge_number, owners = build_edges(tris)
    def touching(r1, r2): return any(o == {r1, r2} for o in owners.values())
    metal = sorted([r.idx for r in regions.values() if r.mat_id == AL], key=lambda i: bounds[i][0])
    poly = [r.idx for r in regions.values() if r.mat_id == POLY]; assert len(poly) == 1, poly
    sil = [r.idx for r in regions.values() if r.mat_id == TISI2]
    if not metal:   # no metal: the two largest silicide regions off the gate are source and drain
        area = lambda i: (bounds[i][1] - bounds[i][0])
        sd = sorted([s for s in sil if not touching(s, poly[0])], key=area)[-2:]
        metal = sorted(sd, key=lambda i: bounds[i][0]); sil = [s for s in sil if s not in sd]
    assert len(metal) == 2, metal
    merged = {}
    semi = a.poly_gate == 'semiconductor'
    cap = [s for s in sil if touching(s, poly[0])] if semi else []
    assert not semi or cap, 'semiconductor poly gate: no silicide on the poly to contact'
    for s in sil:   # each silicide region joins the conductor it touches
        target = next((m for m in metal if touching(s, m)), None)
        if target is None and touching(s, poly[0]): target = cap[0] if semi else poly[0]
        if target is not None and target != s: merged[s] = target
    for t in tris:
        if t.region in merged: t.region = merged[t.region]
    for s in merged: del regions[s]
    material_map = dict(mgc.SUPREM_MATERIAL_TO_TIF)
    if semi:   # gate electrode: the silicide on the poly; the poly is PolySi
        material_map[POLY] = 'PolySi'
        gate = ContactSpec('Gate', 'ohmic', 'region', region=cap[0])
    else:      # the gate conductor is the poly region (now including its silicide)
        regions[poly[0]].mat_id = AL
        gate = ContactSpec('Gate', 'gate', 'region', region=poly[0], work_function=wf)
    contacts = [ContactSpec('Source', 'ohmic', 'region', region=metal[0]),
                ContactSpec('Drain', 'ohmic', 'region', region=metal[1]), gate]
    _, edge_number, owners = build_edges(tris)
    body = find_body_edges(nodes, regions, owners, edge_number, 1e-6); assert body
    contacts.append(ContactSpec('Body', 'ohmic', 'boundary', edges=body))
    renumber = {old: i + 1 for i, old in enumerate(sorted(regions))}
    for t in tris: t.region = renumber[t.region]
    for r in regions.values(): r.idx = renumber[r.idx]
    regions = {r.idx: r for r in regions.values()}
    for c in contacts:
        if c.region is not None: c.region = renumber[c.region]
    counts = write_tif(d / 'device.tif', nodes, tris, regions, codes, rows, 1e-6, contacts, material_map=material_map)
    silicon = [r.name for r in regions.values() if r.mat_id == 3]; assert len(silicon) == 1, silicon
    deck = 'GLOBAL TExternal=300 DopingScale=1e18 Z.Width=1.0\nIMPORT TIFFile=device.tif\n'
    for c in contacts:   # a region electrode is a CONTACT; the backside body is a BOUNDARY
        kw = 'BOUNDARY' if c.target == 'boundary' else 'CONTACT'
        res = RC.get(device, 0.0) if c.name in ('Source', 'Drain') else 0.0   # Z.Width = 1 um
        deck += f'{kw} Type={c.genius_type} ID={c.name} ' + (f'WorkFunction={wf:g} ' if c.kind == 'gate' else '') + f'Res={res:g} Cap=0 Ind=0\n'
    _, _, own2 = build_edges(tris)
    pairs = {tuple(sorted(o)) for o in own2.values() if len(o) == 2 and {regions[r].mat_id for r in o} == {1, 3}}
    # QF on every Si/PolySi - Ox/Nit interface, 0 included (Genius default +1e10); the traps below stay
    # on the Si/SiO2 pairs (2026-12-02, audit G5)
    for name in mgc.insulator_interfaces(tris, mgc.tif_region_labels(regions, contacts, material_map)):
        deck += f"BOUNDARY Type=InsulatorInterface ID={name} QF={a.qf:g}\n"
    specs = ([('Acceptor', *a.dit_acceptor)] if a.dit_acceptor else []) + ([('Donor', *a.dit_donor)] if a.dit_donor else [])
    for kind, dit, lo, hi in specs:
        n = max(1, round((hi - lo) / 0.1))
        for k in range(n):
            for pr in sorted(pairs):
                deck += (f"PMI Region={silicon[0]} Type=Trap string<Type>=Interface string<interface>={'_to_'.join(sorted(regions[r].name for r in pr))} "
                         f"string<chargetype>={kind} double<IF.Density>={dit * (hi - lo) / n:.4g} double<energy>={lo + (k + 0.5) * (hi - lo) / n:.3f}\n")
    mp = ''.join(f' real<{k}>={v}' for k, v in (x.split('=') for x in a.mobility_params))
    deck += f'PMI Region={silicon[0]} Type=Mobility Model={a.mobility}{mp}\nMODEL Region={silicon[0]} Fermi={"true" if a.statistics == "fermi" else "false"}' + (' Trap=true' if specs else '') + '\n'
    for r in regions.values():
        if semi and r.mat_id == POLY:
            deck += f'MODEL Region={r.name} Fermi={"true" if a.statistics == "fermi" else "false"}\n'
    deck += 'METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIteration=80 Damping=Potential\nSOLVE Type=EQUILIBRIUM\n'
    (d / 'equilibrium.in').write_text(deck + 'EXPORT CGNSFile=equilibrium.cgns VTKFile=equilibrium.vtu\nEND\n')
    manifest[device] = {'input_structure': str(original.resolve()), 'input_sha256': hashlib.sha256(original.read_bytes()).hexdigest(),
                        'counts': counts, 'gate_work_function_eV': wf, 'contact_res_ohm_um': RC.get(device, 0.0), 'qf_cm2': a.qf, 'merged_silicide': {str(k): v for k, v in merged.items()},
                        'width_um': 1.0, 'assumptions': ['silicide and Al ideal conductors', ('poly gate semiconductor (PolySi, gate depletion)' if semi else 'dual poly, degenerate, no depletion'),
                                                         f'QF={a.qf:g} cm^-2 (2005 MEDICI decks)', f'{a.mobility} mobility' + (f' ({" ".join(a.mobility_params)})' if a.mobility_params else ''), f'{a.statistics} statistics'] + [f'{s[0]} Dit {s[1]:g} cm-2 eV-1 from {s[2]:g} to {s[3]:g} eV' for s in specs]}
(a.output / 'export_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(a.output.resolve())
