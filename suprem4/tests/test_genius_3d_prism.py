#!/usr/bin/env python3
"""Regression test for 3D PRISM6 / PRISM6_FVM + TIF3D + workbench/extrude_3d.py."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from workbench.extrude_3d import CutSpec, extrude_tif2d_to_tif3d, graded_z_planes


def find_genius() -> tuple[Path, Path]:
    candidates = [
        ROOT / "Genius-TCAD-Open" / "build" / "install",
    ]
    prefix_env = os.environ.get("OPEN_TCAD_PREFIX")
    if prefix_env:
        candidates.insert(0, Path(prefix_env) / "lib" / "genius")
    for gdir in candidates:
        exe = gdir / "bin" / "genius.LINUX"
        if exe.is_file():
            return exe, gdir
    raise FileNotFoundError("Could not find genius.LINUX")


def run_genius(exe: Path, gdir: Path, inp: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("DISPLAY", None)
    env["GENIUS_DIR"] = str(gdir)
    env["HWLOC_COMPONENTS"] = "-gl"
    env["OMP_NUM_THREADS"] = "1"
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["OMPI_MCA_orte_tmpdir_base"] = str(inp.parent)
    return subprocess.run(
        [str(exe), "-i", inp.name],
        cwd=inp.parent,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def equilibrium_deck(mesh: str, info: dict) -> str:
    """A Genius deck that solves an extruded mesh at equilibrium: every contact and Si / SiO2 interface named."""
    names = {material: [name for _, mat, name in info["regions"] if mat == material] for material in ("Silicon", "PolySi", "SiO2")}
    semiconductors = names["Silicon"] + names["PolySi"]
    lines = ["GLOBAL TExternal=300 DopingScale=1e18", f'IMPORT TIF3DFile="{mesh}"']
    lines += [f"BOUNDARY Type=OhmicContact ID={contact} Res=0 Cap=0 Ind=0" for contact in info["contacts"]]
    lines += [f"BOUNDARY Type=InsulatorInterface ID={'_to_'.join(sorted((s, ox)))} QF=1e+10"
              for s in semiconductors for ox in names["SiO2"]]
    lines += [f"PMI Region={s} Type=Mobility Model=IALM" for s in names["Silicon"]]
    lines += [f"MODEL Region={s} Fermi=false" for s in semiconductors]
    lines += ["METHOD Type=DDML1 NS=Basic LS=BCGS MaxIteration=80 Damping=Potential", "SOLVE Type=Equilibrium",
              f"EXPORT VTKFile={Path(mesh).with_suffix('.vtu').name}", "END"]
    return "\n".join(lines) + "\n"


def test_3d_prism_resistor(exe: Path, gdir: Path, tmp: Path) -> None:
    """Verify 3D PRISM6_FVM TIF3D import, DDML1 sweep, current conservation, and VTK export."""
    work = tmp / "res3d"
    work.mkdir()
    xs = [0.0, 0.25, 0.5, 0.75, 1.0]
    ys = [0.0, 0.25, 0.5]
    zs = [0.0, 1.0, 2.0]
    nx, ny, nz = len(xs), len(ys), len(zs)

    def nid(ix: int, iy: int, iz: int) -> int:
        return iz * (nx * ny) + iy * nx + ix

    lines = ["h TIF3D V1.1"]
    for iz, z in enumerate(zs):
        for iy, y in enumerate(ys):
            for ix, x in enumerate(xs):
                lines.append(f"c {nid(ix, iy, iz)} {x:.6f} {y:.6f} {z:.6f}")
    lines.append("r 0 Silicon silicon")
    lines.append("i 0 anode 0")
    lines.append("i 1 cathode 1")

    qidx = 0
    for iz in range(nz - 1):
        for iy in range(ny - 1):
            lines.append(
                f"q {qidx} {nid(0,iy,iz)} {nid(0,iy+1,iz)} {nid(0,iy+1,iz+1)} {nid(0,iy,iz+1)} 0"
            )
            qidx += 1
            lines.append(
                f"q {qidx} {nid(nx-1,iy,iz)} {nid(nx-1,iy+1,iz)} {nid(nx-1,iy+1,iz+1)} {nid(nx-1,iy,iz+1)} 1"
            )
            qidx += 1

    pidx = 0
    for iz in range(nz - 1):
        for iy in range(ny - 1):
            for ix in range(nx - 1):
                for tri in (
                    ((ix, iy), (ix + 1, iy), (ix + 1, iy + 1)),
                    ((ix, iy), (ix + 1, iy + 1), (ix, iy + 1)),
                ):
                    a = [nid(x, y, iz) for x, y in tri]
                    b = [nid(x, y, iz + 1) for x, y in tri]
                    lines.append(f"p {pidx} 0 {a[0]} {a[1]} {a[2]} {b[0]} {b[1]} {b[2]}")
                    pidx += 1

    lines.append("s 2 Donor Acceptor")
    lines.append("u 2 cm^-3 cm^-3")
    for n in range(nx * ny * nz):
        lines.append(f"n {n} 0 1.0e16 1.0e10")

    (work / "res3d.tif3d").write_text("\n".join(lines) + "\n")
    inp = work / "res3d.inp"
    inp.write_text(
        """GLOBAL T=300 DopingScale=1e18
IMPORT TIF3DFile=res3d.tif3d
BOUNDARY Type=OhmicContact ID=anode
BOUNDARY Type=OhmicContact ID=cathode
METHOD Type=DDML1 NS=Basic LS=MUMPS Damping=Potential
SOLVE Type=Equilibrium
SOLVE Type=DCSWEEP VScan=anode VStart=0.0 VStep=0.2 VStop=0.2 out.prefix=res3d_iv
EXPORT VTKFile=res3d.vtu
END
"""
    )

    p = run_genius(exe, gdir, inp)
    assert p.returncode == 0, f"3D resistor failed (rc={p.returncode}):\n{p.stdout}\n{p.stderr}"

    iv_file = work / "res3d_iv.dat"
    if not iv_file.is_file():
        log_txt = (work / "res3d.inp.log").read_text(errors="replace")[-3000:] if (work / "res3d.inp.log").is_file() else "(no log)"
        raise AssertionError(
            f"Missing {iv_file.name}; work files={sorted(x.name for x in work.iterdir())}; "
            f"gdir={gdir} (gnuplot_hook.so={(gdir / 'lib' / 'gnuplot_hook.so').is_file()})\n"
            f"LOG:\n{log_txt}\nSTDOUT:\n{p.stdout[-1500:]}\nSTDERR:\n{p.stderr[-1500:]}"
        )

    rows = [
        [float(x) for x in ln.split()]
        for ln in iv_file.read_text().splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert len(rows) >= 2, "Missing IV rows"
    i_anode = rows[-1][2]
    i_cathode = rows[-1][7]
    # Current conservation
    assert abs(i_anode + i_cathode) / abs(i_anode) < 1e-10, (
        f"Current conservation violated: Ia={i_anode}, Ic={i_cathode}"
    )
    # Analytical check: q * mu * Nd * (W*H/L) * V ~ 3.81e-5 A at 0.2 V
    assert 3.4e-5 < i_anode < 4.2e-5, f"Unexpected 3D resistor current: {i_anode}"
    assert (work / "res3d.vtu").stat().st_size > 1000, "VTK output missing or empty"
    print(f"PASS test_3d_prism_resistor: Ia={i_anode:.4e} A, Ic={i_cathode:.4e} A")

    # Also verify 3D viewer engine: TIF3D + 3D VTU detection, 2D X/Y/Z planar slices,
    # 1D line cut on a 2D slice, and 3D cutaway surface extraction!
    from suprem_viewer import suprem_viewer as sv
    from suprem_viewer import viewer_3d as v3d

    assert v3d.is_3d_structure(work / "res3d.tif3d"), "TIF3D not detected as 3D"
    assert v3d.is_3d_structure(work / "res3d.vtu"), "3D VTU not detected as 3D"

    s3_tif = v3d.read_tif3d(work / "res3d.tif3d", sv.Region)
    s3_vtu = v3d.read_vtu_3d(work / "res3d.vtu", sv._read_vtu_array, sv._vtu_region_map, sv.Region)
    assert len(s3_tif.prisms) == 32 and len(s3_vtu.prisms) == 32
    assert "potential[V]" in s3_vtu.point_fields

    # 2D slices along Z, X, and Y
    for ax, pos in (("z", 1.0), ("x", 0.5), ("y", 0.25)):
        s2d, labels = v3d.slice_plane(s3_vtu, ax, pos, sv.SupremStructure)
        assert len(s2d.triangles) > 0, f"Empty {ax}-slice"
        assert "potential[V]" in s2d.point_fields
        # Linear voltage drop across x in [0, 1] from 0.2 V (anode) to 0.0 V (cathode)
        if ax == "x":
            psi = s2d.point_fields["potential[V]"]
            # At x = 0.5, potential should be ~0.1 V (midway between anode & cathode, + built-in)
            assert float(psi.max() - psi.min()) < 1e-3, f"Non-uniform potential on x=0.5 slice: {psi}"

    # 3D cutaway faces with X and Z clipping + Mirror Z=0
    polys_full, _, _ = v3d.extract_3d_cutaway_faces(s3_vtu, field="potential[V]")
    polys_cut, _, fvals = v3d.extract_3d_cutaway_faces(
        s3_vtu, clip_x=(0.0, 0.55), clip_z=(0.0, 1.1), mirror_z=True, field="potential[V]"
    )
    assert len(polys_full) > 0 and len(polys_cut) > 0 and len(fvals) == len(polys_cut)
    print(f"PASS test_3d_viewer_cuts: Z/X/Y 2D slices + 3D cutaway ({len(polys_cut)} faces)")


def test_2d_to_3d_sti_extrude(exe: Path, gdir: Path, tmp: Path) -> None:
    """Verify 2D TIF -> 3D STI PRISM6 extrusion (with Si/Ox/PolySi + IALM + STI carving)."""
    work = tmp / "sti_extrude"
    work.mkdir()

    # Build a minimal 2D MOS capacitor TIF (Si + Gate Ox + PolySi + gate Elec cap)
    xs = [0.0, 0.25, 0.5]
    # y: -0.10..-0.05 = gate Elec, -0.05..-0.01 = PolySi, -0.01..0.00 = Ox, 0.00..0.40 = Si
    ys = [-0.10, -0.05, -0.01, 0.00, 0.05, 0.20, 0.40]
    nx, ny = len(xs), len(ys)

    def n2(ix: int, iy: int) -> int:
        return iy * nx + ix + 1  # 1-based in 2D TIF

    lines = ["h TIF V1.0"]
    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            lines.append(f"c {n2(ix, iy)} {x:.6f} {y:.6f}")

    # Regions: 1=Si, 2=Ox, 3=PolySi, 4=Elec(gate)
    lines.append("r 1 Si silicon")
    lines.append("r 2 Ox oxide")
    lines.append("r 3 PolySi poly")
    lines.append("r 4 Elec gate")

    tid = 1
    for iy in range(ny - 1):
        if iy == 0:
            reg = 4
        elif iy == 1:
            reg = 3
        elif iy == 2:
            reg = 2
        else:
            reg = 1
        for ix in range(nx - 1):
            a, b, c, d = n2(ix, iy), n2(ix + 1, iy), n2(ix + 1, iy + 1), n2(ix, iy + 1)
            lines.append(f"t {tid} {reg} {a} {b} {c}"); tid += 1
            lines.append(f"t {tid} {reg} {a} {c} {d}"); tid += 1

    lines.append("s 2 Accept Donor")
    for iy in range(ny):
        for ix in range(nx):
            nid = n2(ix, iy)
            lines.append(f"n {nid} Si 1.0e17 1.0e10")
            lines.append(f"n {nid} PolySi 1.0e10 1.0e20")
            lines.append(f"n {nid} Ox 0.0 0.0")
            lines.append(f"n {nid} Elec 0.0 0.0")

    tif2d = work / "mos2d.tif"
    tif2d.write_text("\n".join(lines) + "\n")

    zs = graded_z_planes(half_width_um=0.15, sti_width_um=0.15, n_active=3, n_sti=2, corner_dz_um=0.02)
    info = extrude_tif2d_to_tif3d(
        tif2d,
        work / "mos3d.tif3d",
        z_planes=zs,
        z_sti=0.15,
        sti_depth_um=0.15,
    )
    assert "gate" in info["contacts"] and "body" in info["contacts"], info["contacts"]

    inp = work / "mos3d.inp"
    inp.write_text(
        """GLOBAL TExternal=300 DopingScale=1e18
IMPORT TIF3DFile="mos3d.tif3d"
BOUNDARY Type=OhmicContact ID=gate
BOUNDARY Type=OhmicContact ID=body
BOUNDARY Type=InsulatorInterface ID=oxide_to_silicon QF=1e+10
BOUNDARY Type=InsulatorInterface ID=oxide_to_poly QF=1e+10
PMI Region=silicon Type=Mobility Model=IALM
METHOD Type=DDML1 NS=Basic LS=BCGS Damping=Potential
SOLVE Type=Equilibrium
SOLVE Type=DCSWEEP VScan=gate VStart=0.0 VStep=0.5 VStop=1.0 out.prefix=mos3d_iv
END
"""
    )

    p = run_genius(exe, gdir, inp)
    assert p.returncode == 0, f"3D STI extrude failed (rc={p.returncode}):\n{p.stdout}\n{p.stderr}"
    print(f"PASS test_2d_to_3d_sti_extrude: {info['n3d_nodes']} nodes, {info['n3d_prisms']} prisms")

    # The extruded MOSFET as Genius reads it (every contact and Si/SiO2 interface named), and runner's TIF3DFile staging
    sys.path.insert(0, str(ROOT / "workbench"))
    import runner as wb_runner

    gen_deck = equilibrium_deck("mos3d.tif3d", info)
    gen_inp = work / "gen_3d.inp"
    gen_inp.write_text(gen_deck)
    staged = wb_runner.local_tif_inputs(gen_inp, gen_deck)
    assert work / "mos3d.tif3d" in staged, f"TIF3DFile not staged: {staged}"
    p2 = run_genius(exe, gdir, gen_inp)
    assert p2.returncode == 0, f"Extruded 3D deck failed (rc={p2.returncode}):\n{p2.stdout}\n{p2.stderr}"
    assert (work / "mos3d.vtu").stat().st_size > 1000
    print("PASS test_extruded_deck_and_staging: deck ran & exported mos3d.vtu")

    # Test multi-cut 3D synthesis: combine Base X-Y + Z-Y LOCOS/PFIELD cut + X-Y Z-band cut!
    # Cut 2 (Z-Y): u in [0, 0.30], y in [0.00, 0.40]; Oxide for u > 0.15 & y < 0.18, PFIELD Na=5e18 under Oxide
    us = [0.0, 0.15, 0.30]
    ys_c2 = [0.00, 0.18, 0.40]
    c2_lines = ["h TIF V1.0"]
    for iy, y in enumerate(ys_c2):
        for iu, u in enumerate(us):
            c2_lines.append(f"c {iy * len(us) + iu + 1} {u:.6f} {y:.6f}")
    c2_lines.append("r 1 Si silicon")
    c2_lines.append("r 2 Ox oxide")
    tid2 = 1
    for iy in range(len(ys_c2) - 1):
        for iu in range(len(us) - 1):
            a = iy * len(us) + iu + 1
            b = a + 1
            c = a + len(us) + 1
            d = a + len(us)
            reg2 = 2 if (iu == 1 and iy == 0) else 1
            c2_lines.append(f"t {tid2} {reg2} {a} {b} {c}"); tid2 += 1
            c2_lines.append(f"t {tid2} {reg2} {a} {c} {d}"); tid2 += 1
    c2_lines.append("s 2 Accept Donor")
    for iy, y in enumerate(ys_c2):
        for iu, u in enumerate(us):
            nid = iy * len(us) + iu + 1
            na_val = 5.0e18 if u >= 0.15 else 1.0e17
            c2_lines.append(f"n {nid} Si {na_val:.4e} 1.0e10")
            c2_lines.append(f"n {nid} Ox 0.0 0.0")
    cut_zy = work / "cut_zy_locos.tif"
    cut_zy.write_text("\n".join(c2_lines) + "\n")

    # Cut 3 (X-Y, Z-band [0.0, 0.08]): local Donor=2e18 pocket
    c3_lines = ["h TIF V1.0"]
    for iy, y in enumerate(ys_c2):
        for ix, x in enumerate([0.0, 0.25, 0.50]):
            c3_lines.append(f"c {iy * 3 + ix + 1} {x:.6f} {y:.6f}")
    c3_lines.append("r 1 Si silicon")
    tid3 = 1
    for iy in range(len(ys_c2) - 1):
        for ix in range(2):
            a = iy * 3 + ix + 1
            b, c, d = a + 1, a + 4, a + 3
            c3_lines.append(f"t {tid3} 1 {a} {b} {c}"); tid3 += 1
            c3_lines.append(f"t {tid3} 1 {a} {c} {d}"); tid3 += 1
    c3_lines.append("s 2 Accept Donor")
    for n in range(1, 10):
        c3_lines.append(f"n {n} Si 1.0e17 2.0e18")
    cut_xy = work / "cut_xy_zband.tif"
    cut_xy.write_text("\n".join(c3_lines) + "\n")

    multi_tif3d = work / "multi_3d.tif3d"
    minfo = extrude_tif2d_to_tif3d(
        tif2d,
        multi_tif3d,
        z_planes=[0.0, 0.075, 0.15, 0.225, 0.30],
        z_sti=None,  # oxide carving comes purely from Cut 2 (Z-Y)!
        extra_cuts=[
            CutSpec(tif_path=cut_zy, orientation="Z-Y", blend="max", apply_material=True),
            CutSpec(tif_path=cut_xy, orientation="X-Y", blend="max", apply_material=False, z_range=(0.0, 0.08)),
        ],
    )
    # Verify both PFIELD acceptor (5e18) and Z-band donor (2e18) were fused into multi_3d.tif3d
    txt = multi_tif3d.read_text()
    assert "5.00000000e+18" in txt, "Z-Y cut PFIELD acceptor doping not fused"
    assert "2.00000000e+18" in txt, "X-Y Z-band cut donor doping not fused"

    multi_deck = equilibrium_deck(multi_tif3d.name, minfo)
    multi_inp = work / "multi_3d.inp"
    multi_inp.write_text(multi_deck)
    p3 = run_genius(exe, gdir, multi_inp)
    assert p3.returncode == 0, f"Multi-cut 3D solve failed (rc={p3.returncode}):\n{p3.stdout}\n{p3.stderr}"
    assert (work / "multi_3d.vtu").stat().st_size > 1000
    print(f"PASS test_multi_cut_3d_synthesis: 3 cuts fused -> {minfo['n3d_nodes']} nodes, {minfo['n3d_prisms']} prisms")


def main() -> int:
    exe, gdir = find_genius()
    with tempfile.TemporaryDirectory(prefix="test_genius_3d_") as td:
        tmp = Path(td)
        test_3d_prism_resistor(exe, gdir, tmp)
        test_2d_to_3d_sti_extrude(exe, gdir, tmp)
    print("ALL 3D PRISM6 CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
