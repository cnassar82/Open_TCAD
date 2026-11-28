"""M1.7 deck generators: small etch / deposit / LOCOS cases for the geometry-core suite.

Every deck writes before.str (after the geometry steps) and after.str; all are
short (minutes) so they belong to the quick tier.  Coordinates in um, y down.
"""
from __future__ import annotations


def _grid(width, xfine, yfine=0.005, ydeep=0.8, xspac_fine=0.01, xspac=0.05, x0=0.0):
    """Silicon substrate x0..width (ydeep deep); x refined around the listed positions."""
    xs = sorted({x0, width, *[x for x in xfine if x0 < x < width]})
    lines = ["option quiet"]
    for i, x in enumerate(xs):
        tag = " tag=left" if i == 0 else (" tag=right" if i == len(xs) - 1 else "")
        s = xspac_fine if (x0 < x < width) else xspac
        lines.append(f"line x loc={x:.4f} spac={s}{tag}")
    lines += [f"line y loc=0 spac={yfine} tag=top", "line y loc=0.3 spac=0.03",
              f"line y loc={ydeep} spac=0.15 tag=bottom",
              "region silicon xlo=left xhi=right ylo=top yhi=bottom",
              "boundary exposed xlo=left xhi=right ylo=top yhi=top",
              "boundary backside xlo=left xhi=right ylo=bottom yhi=bottom",
              "initialize boron conc=1e15 orient=100"]
    return lines


def _poly_line(xl, xr, tp=0.3, space=0.01):
    return [f"deposit poly thick={tp} divisions={max(4, round(tp / 0.04))} space={space}",
            f"etch poly left p1.x={xl:.4f}", f"etch poly right p1.x={xr:.4f}"]


def _box_etch(mat, x0, x1, y0=-5, y1=5):
    return [f"etch {mat} start x={x0:.4f} y={y0}", f"etch continue x={x0:.4f} y={y1}",
            f"etch continue x={x1:.4f} y={y1}", f"etch done x={x1:.4f} y={y0}"]


def spacer(spacer_ox=0.15, overetch=0.02, width=0.4):
    """Poly gate, LDD, conformal oxide, anisotropic etch back (spacer), S/D implant, inert anneal."""
    xl, xr = 1.0 - width / 2, 1.0 + width / 2
    L = _grid(2.0, [xl - 0.2, xl, xr, xr + 0.2])
    L += ["deposit oxide thick=0.01 divisions=2"] + _poly_line(xl, xr)
    L += ["implant phosphorus dose=2e13 energy=40 pearson",
          f"deposit oxide thick={spacer_ox} divisions=6 space=0.02",
          f"etch oxide dry thick={spacer_ox + overetch:.4f}",
          "implant arsenic dose=2e15 energy=50 pearson",
          "structure outfile=before.str",
          "method fermi",
          "diffuse time=10 temp=950 nitrogen",
          "structure outfile=after.str"]
    return "\n".join(L) + "\n"


def trench(width=0.15, depth=0.4, liner=0.03):
    """Narrow Si trench, oxide liner, poly fill, etch back, inert anneal."""
    x0, x1 = 1.0 - width / 2, 1.0 + width / 2
    L = _grid(2.0, [x0 - 0.1, x0, x1, x1 + 0.1], yfine=0.01)
    L += ["deposit oxide thick=0.01 divisions=2"]
    L += _box_etch("oxide", x0, x1) + _box_etch("silicon", x0, x1, -5, depth)
    L += [f"deposit oxide thick={liner} divisions=3 space=0.01",
          f"deposit poly thick={width} divisions=6 space=0.01",
          f"etch poly dry thick={width + 0.02:.4f}",
          "structure outfile=before.str",
          "method fermi",
          "diffuse time=10 temp=950 nitrogen",
          "structure outfile=after.str"]
    return "\n".join(L) + "\n"


def locos(pitch=1.6, active=0.5, recess=0.0, time=10, model="viscous", grid_oxide=0.04):
    """Half LOCOS cell: active (nitride) 0..active, field active..pitch/2; optional Si recess."""
    half = pitch / 2
    L = _grid(half, [active - 0.15, active, active + 0.15], yfine=0.01)
    L += ["deposit oxide thick=0.02 divisions=2",
          "deposit nitride thick=0.1 divisions=3"]
    L += _box_etch("nitride", active, half + 1) + _box_etch("oxide", active, half + 1)
    if recess > 0:
        L += _box_etch("silicon", active, half + 1, -5, recess)
    L += ["implant boron dose=5e13 energy=30 pearson",
          "structure outfile=before.str",
          "oxide Vc=300 Vr=30 Vd=25 stress.dep=true",
          f"method {model} oxide.rel=1e-2 grid.oxide={grid_oxide}",
          f"diffuse time={time:g} temp=1000 weto2",
          "structure outfile=after.str",   # before the strip: the nitride holds part of the implant
          "etch nitride all"]
    return "\n".join(L) + "\n"


def locos_gate_ox(pitch=1.6, active=0.5, field_min=20, sac_etch=0.11):
    """Failure catalogue #4 (RIT SubCmos PMOS, 2026-11-27): one LOCOS edge through the RIT
    post-LOCOS sequence: nitride strip, pad-oxide etch, sacrificial (Kooi) oxide under the
    vertical model, its etch (leaves the bird's-beak tip as a sub-resolution oxide wedge),
    then gate oxidation, whose native-oxide cap is built on the bare Si next to that tip.
    The RIT field oxidation (65 min wet, 1100 C) is shortened to field_min."""
    half = pitch / 2
    L = _grid(half, [active - 0.15, active, active + 0.15], yfine=0.01)
    L += ["deposit oxide thick=0.05 divisions=2",
          "deposit nitride thick=0.15 divisions=3"]
    L += _box_etch("nitride", active, half + 1)
    L += ["oxide Vc=300 Vr=30 Vd=25 stress.dep=true",
          "method viscous oxide.rel=1e-2 grid.oxide=0.04 oxide.gdt=0.25",
          "diffuse time=5 temp=1100 dryo2",
          f"diffuse time={field_min:g} temp=1100 weto2 continue",
          "diffuse time=5 temp=1100 nitrogen continue",
          "etch nitride all",
          "etch oxide dry thick=0.05",
          "structure outfile=before.str",
          "method fermi vertical grid.oxide=0.04 oxide.gdt=0.002",
          "diffuse time=5 temp=825 dryo2",
          "diffuse time=5 temp=900 dryo2 continue",
          "diffuse time=40 temp=900 weto2 continue",
          "diffuse time=5 temp=900 nitrogen continue",
          f"etch oxide dry thick={sac_etch:g}",
          "diffuse time=12 temp=800 nitrogen",
          "diffuse time=5 temp=825 dryo2",
          "diffuse time=40 temp=900 dryo2 continue",
          "diffuse time=10 temp=875 nitrogen continue",
          "structure outfile=after.str"]
    return "\n".join(L) + "\n"


def poly_pair(gap=0.08, width=0.3, time=10, temp=900):
    """Failure catalogue #3: two poly lines; their sidewall oxides close the gas notch between them.
    Mini domain: the pair plus 0.2 um of field on each side, 0.6 um deep."""
    xl = 1.0 - gap / 2 - width
    xr = 1.0 + gap / 2 + width
    L = _grid(xr + 0.2, [xl, 1.0 - gap / 2, 1.0 + gap / 2, xr], ydeep=0.6, x0=xl - 0.2, xspac=0.01)
    L += ["deposit oxide thick=0.01 divisions=2",
          "deposit poly thick=0.3 divisions=8 space=0.01",
          f"etch poly left p1.x={xl:.4f}", f"etch poly right p1.x={xr:.4f}"]
    L += _box_etch("poly", 1.0 - gap / 2, 1.0 + gap / 2)
    L += ["structure outfile=before.str",
          "method compress grid.oxide=0.01",
          f"diffuse time={time:g} temp={temp:g} weto2",
          "structure outfile=after.str"]
    return "\n".join(L) + "\n"


def case(deck, field_x=None, field_len=None):
    """deck text; field_x: where the field oxide is measured (oxidation cases), field_len:
    length of the flat field there (the Si/oxide ratio is checked only on 1D fields)."""
    return dict(deck=deck, field_x=field_x, field_len=field_len)


def _locos_case(pitch, active, recess=0.0):
    half = pitch / 2
    return case(locos(pitch=pitch, active=active, recess=recess), half - 0.02, half - active - 0.3)


def _pair_case(gap=0.08, width=0.3):
    xl = 1.0 - gap / 2 - width
    return case(poly_pair(gap, width), xl - 0.15, 0.2)


# M1.7 cell cases (core on only; quick tier)
CASES = {
    "geo_spacer": case(spacer()),
    "geo_spacer_thin": case(spacer(spacer_ox=0.06, overetch=0.005, width=0.25)),
    "geo_trench": case(trench()),
    "geo_trench_narrow": case(trench(width=0.08, depth=0.3, liner=0.02)),
    "locos_p08": _locos_case(0.8, 0.25),
    "locos_p16": _locos_case(1.6, 0.5),
    "locos_p32": _locos_case(3.2, 0.8),
    "locos_recess_p16": _locos_case(1.6, 0.5, recess=0.1),
    "cat_poly_pair": _pair_case(),
    "cat_locos_gate_ox": case(locos_gate_ox()),
}

if __name__ == "__main__":
    import sys
    from pathlib import Path
    out = Path(sys.argv[1])
    for n, c in CASES.items():
        (out / n).mkdir(parents=True, exist_ok=True)
        (out / n / "deck.in").write_text(c["deck"])
    print("\n".join(CASES))
