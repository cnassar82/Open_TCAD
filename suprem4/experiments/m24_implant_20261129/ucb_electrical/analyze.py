"""UCB App. B metrics from the Genius sweeps, compared with Table 3 (decks/ucbcmos2000/targets.json).
Devices: Table 3 is from W/L = 10/1 um (L = 1 um drawn); the simulated cuts have 1 um poly.
Vt: as the App. B autoprober program - x-intercept of the steepest line through the low-VDS
(|VDS| = 25 mV) transfer curve, no VDS/2 correction.  SS: steepest 4-point fit with
currents in 1e-12..1e-8 A/um.  K': saturation |VDS| = 5 V, K' = 2 (d sqrt(Id)/dVg)^2 L/W with the
simulated W = 1 um and L = 1 um drawn (UCB W/L = 10/1).  gamma (App. B measbodye): slope of Vt vs
sqrt(|VBS| + 2phiF), 2phiF = 2 kT/q ln(Npeak/ni) with the program's Npeak (4.5e16 / 3.5e16:
0.747 / 0.735 V); gamma1 over VBS 1.0..2.2 V, gamma2 over 4.0..5.0 V."""
import re, json, numpy as np
from pathlib import Path
here = Path(__file__).resolve().parent
targets = json.loads(Path('/home/chris/Open_TCAD/decks/ucbcmos2000/targets.json').read_text())['electrical']

def parse(p):
    cols = {}; rows = []
    for line in p.read_text().splitlines():
        if m := re.match(r'#\s+(\d+)\s+(.+)\s+\[([^]]+)\]', line): cols[m[2].strip()] = int(m[1]) - 1
        elif line and not line.startswith('#'): rows.append(list(map(float, line.split())))
    r = np.array(rows); ix = lambda s: [j for k, j in cols.items() if k.startswith(s)]
    return np.abs(r[:, ix('Vapp(Gate[')[0]]), np.abs(r[:, ix('I(Drain[')[0]])

def vt_lin(x, i):
    gm = np.diff(i) / np.diff(x); j = int(np.argmax(gm))
    return x[j] - i[j] / gm[j]

def ss(x, i):
    w = []
    for k in range(len(x) - 3):
        yy = i[k:k + 4]
        if min(yy) >= 1e-12 and max(yy) <= 1e-8 and yy[-1] / yy[0] >= 10 ** 0.5:
            sl = np.polyfit(x[k:k + 4], np.log10(yy), 1)[0]
            if sl > 0: w.append(1000 / sl)
    return round(min(w), 1) if w else None

out = {}
for dev in ('nmos', 'pmos'):
    s = 1 if dev == 'nmos' else -1; r = {}
    f = lambda c: here / dev / c / 'transfer.dat'
    try:
        x, i = parse(f('transfer_lin')); vt0 = vt_lin(x, i)
        r['Vt_V'] = round(s * vt0, 3); r['SS_mV_dec'] = ss(x, i); r['Id_Vg0_A_per_um'] = float(i[0])
        if r['SS_mV_dec'] is None and f('transfer_neg').exists():   # subthreshold below VG = 0
            xn, inn = parse(f('transfer_neg')); order = np.argsort(-xn * 1.0)
            r['SS_mV_dec_neg_leg'] = ss(-xn[::-1], inn[::-1])
    except Exception as e: r['lin_error'] = str(e); vt0 = None
    try:
        x, i = parse(f('transfer_sat')); q = np.sqrt(i); sl = np.diff(q) / np.diff(x); j = int(np.argmax(sl))
        r['Kprime_uA_V2'] = round(2 * sl[j] ** 2 * 1e6, 2); r['Idsat_Vg5_A_per_um'] = float(i[-1])
    except Exception as e: r['sat_error'] = str(e)
    vts = {0.0: vt0}
    for vsb in (1.0, 2.2, 2.5, 4.0, 5.0):
        try: x, i = parse(f(f'body_vsb{vsb:g}'.replace('.', 'p'))); vts[vsb] = vt_lin(x, i)
        except Exception: vts[vsb] = None
    r['Vt_vs_VSB_V'] = {k: None if v is None else round(s * v, 3) for k, v in vts.items()}
    phi = 2 * 0.025 * np.log((4.5e16 if dev == 'nmos' else 3.5e16) / 1.45e10); g = lambda a, b: None if vts[a] is None or vts[b] is None else round(s * (vts[b] - vts[a]) / (np.sqrt(phi + b) - np.sqrt(phi + a)), 3)
    r['gamma1_sqrtV'] = g(1.0, 2.2); r['gamma2_sqrtV'] = g(4.0, 5.0); r['two_phiF_V'] = round(float(phi), 3)
    t = targets[dev]
    r['targets'] = {'Vt_V': t['vt_V'], 'SS_mV_dec': t['subthreshold_mV_dec'], 'Kprime_uA_V2': t['kprime_uA_V2'],
                    'gamma1_sqrtV': t['gamma1_low_vsb_sqrtV'], 'gamma2_sqrtV': t['gamma2_high_vsb_sqrtV']}
    out[dev] = r
(here / 'metrics.json').write_text(json.dumps(out, indent=1) + '\n'); print(json.dumps(out, indent=1))
