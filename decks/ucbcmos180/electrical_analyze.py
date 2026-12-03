"""CMOS180 Table 6 parameters from the Genius sweeps (EECS-2008-168, W/L = 2.5/0.3 um).
Vt: linear extrapolation at max gm at |Vd| = 50 mV, minus Vd/2 (Ids = K W/L (Vgs - Vt - Vds/2) Vds).
K = muCox = gm_max L / (W Vds) with the simulated W = 1 um and the drawn L (GATE_L, default 0.3 um).
gamma1 / gamma2 = dVt / (sqrt(2phiB + |Vsb|) - sqrt(2phiB)) at |Vsb| = 1 / 3 V, phiB = kT/q ln(Nsub/ni)
with Table 6's substrate concentrations.  SS: steepest decade at |Vd| = 50 mV.
Leakage: |Id| at Vg = 0, |Vd| = 3.3 V (A/um)."""
import os, re, json, numpy as np
from pathlib import Path
here = Path.cwd()
# TARGETS: targets.json of the process (default CMOS180 Table 6); GATE_L: drawn gate length (um)
targets = json.loads(Path(os.environ.get('TARGETS', Path(__file__).resolve().parent / 'targets.json')).read_text())
GATE_L = float(os.environ.get('GATE_L', 0.3))

def parse(p):
    cols = {}; rows = []
    for line in p.read_text().splitlines():
        if m := re.match(r'#\s+(\d+)\s+(.+)\s+\[([^]]+)\]', line): cols[m[2].strip()] = int(m[1]) - 1
        elif line and not line.startswith('#'): rows.append(list(map(float, line.split())))
    r = np.array(rows); ix = lambda s: [j for k, j in cols.items() if k.startswith(s)]
    return np.abs(r[:, ix('Vapp(Gate[')[0]]), np.abs(r[:, ix('I(Drain[')[0]])

def vt_k(x, i, vd=0.05, L=None, W=1.0):
    L = GATE_L if L is None else L
    gm = np.diff(i) / np.diff(x); j = int(np.argmax(gm))
    return x[j] - i[j] / gm[j] - vd / 2, gm[j] * L / (W * vd)

def ss(x, i):
    w = []
    for k in range(len(x) - 4):
        yy = i[k:k + 5]
        if min(yy) >= 1e-14 and max(yy) <= 1e-8 and yy[-1] / yy[0] >= 3:
            sl = np.polyfit(x[k:k + 5], np.log10(yy), 1)[0]
            if sl > 0: w.append(1000 / sl)
    return round(min(w), 1) if w else None

VSTOP = float(os.environ.get('VSTOP', 3.3))
def complete(case_dir, x):
    """(2026-12-02) a sweep counts only if Genius exited 0 and it reached its stop voltage: metrics from
    a diverged or truncated sweep (Ion = last point, Vt from a partial curve) were reported as results"""
    try: code = json.loads((case_dir / 'execution.json').read_text()).get('returncode')
    except Exception: code = None
    return code == 0 and float(np.max(np.abs(x))) >= 0.99 * VSTOP

out = {}
for dev in os.environ.get('DEVICES', 'nmos pmos').split():
    s = 1 if dev == 'nmos' else -1; r = {}; t = targets[dev]
    f = lambda c: here / dev / c / 'transfer.dat'
    vts = {}
    for vbs in (0, 1, 3):
        try:
            x, i = parse(f(f'lin_vbs{vbs}'))
            if not complete(f(f'lin_vbs{vbs}').parent, x):
                r[f'lin_vbs{vbs}_error'] = f'incomplete sweep (to {np.max(np.abs(x)):.2f} V, Genius failed or still running)'; continue
            vt, k = vt_k(x, i); vts[vbs] = vt
            if vbs == 0: r['Vt_V'] = round(s * vt, 3); r['K_uA_V2'] = round(k * 1e6, 1); r['SS_mV_dec'] = ss(x, i)
        except Exception as e: r[f'lin_vbs{vbs}_error'] = str(e)
    if r.get('SS_mV_dec') is None:
        try:
            xn, inn = parse(f('neg')); r['SS_mV_dec_neg_leg'] = ss(xn[::-1] * -1, inn[::-1])
        except Exception: pass
    phib = 0.02585 * np.log(t['nsub_cm3'] / 1.0e10)
    g = lambda v: None if 0 not in vts or v not in vts else round(s * (vts[v] - vts[0]) / (np.sqrt(2 * phib + v) - np.sqrt(2 * phib)), 3)
    r['gamma1'] = g(1); r['gamma2'] = g(3); r['phiB_V'] = round(float(phib), 3)
    r['Vt_vs_Vbs_V'] = {k: round(s * v, 3) for k, v in vts.items()}
    try:
        x, i = parse(f('sat'))
        if not complete(f('sat').parent, x): raise ValueError(f'incomplete sweep (to {np.max(np.abs(x)):.2f} V)')
        r['leak_A_per_um'] = float(i[0]); r['Ion_A_per_um'] = float(i[-1])
    except Exception as e: r['sat_error'] = str(e)
    r['targets'] = {k: t[k] for k in ('vt_V', 'ss_mV_dec', 'k_uA_V2', 'gamma1', 'gamma2', 'leak_A_per_um')}
    out[dev] = r
(here / 'metrics.json').write_text(json.dumps(out, indent=1) + '\n'); print(json.dumps(out, indent=1))
