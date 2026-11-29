"""Per-operation mesh/speed audit of the four flows in this folder (run_audit.sh).
Reads <case>/<device>/suprem4.log (SUPREM4_PROFILE=1) and <case>/checkpoints.txt."""
import re, json, sys
from pathlib import Path
here = Path(__file__).resolve().parent
CASES = ['ucb_nmos', 'ucb_pmos', 'subcmos_nmos', 'subcmos_pmos']

def num(pat, s, k=1, f=float):
    m = re.search(pat, s); return f(m.group(k)) if m else None

def audit(case):
    dev = case.split('_')[1]; log = here / case / dev / 'suprem4.log'
    out = {'case': case}
    if not log.exists(): return out
    L = log.read_text(errors='replace').splitlines()
    ops = {k: {'n': 0} for k in ('ox_update', 'ox_regen', 'ox_fail', 'pe_clean', 'pe_net', 'pe_fallback',
                                 'pd_clean', 'pd_net', 'pd_fallback', 'geo_pass', 'geo_regen', 'geo_fail', 'native_fallback',
                                 'regrid', 'diffuse_skipped', 'point_budget', 'regen_budget', 'outer_recoded', 'implant_error', 'panic')}
    pts = []; worst = []; prof = {'steps': 0, 'oxide': 0.0, 'core': 0.0, 'diffuse': 0.0, 'gridsub': 0.0}
    for s in L:
        if s.startswith('[geometry-core] call'):
            if 'mesh replaced' in s: ops['ox_regen' if 'regenerated' in s else 'ox_update']['n'] += 1
            elif 'continuing with the current mesh' in s: ops['ox_fail']['n'] += 1
        elif s.startswith('[geometry-core] polygon etch'):
            if 'SUPREM cuts' in s: ops['pe_fallback']['n'] += 1
            elif 'geometry pass' in s: ops['pe_net']['n'] += 1
            else: ops['pe_clean']['n'] += 1
        elif s.startswith('[geometry-core] polygon deposit'):
            if 'SUPREM builds' in s: ops['pd_fallback']['n'] += 1
            elif 'geometry pass' in s: ops['pd_net']['n'] += 1
            else: ops['pd_clean']['n'] += 1
        elif re.match(r'\[geometry-core\] (etch|deposit) \d+:', s):
            if 'continuing with SUPREM' in s: ops['geo_fail']['n'] += 1
            elif 'regenerated' in s: ops['geo_regen']['n'] += 1
            elif 'mesh replaced' in s: ops['geo_pass']['n'] += 1
        elif s.startswith('[native-oxide]'): ops['native_fallback']['n'] += 1
        elif 'regrid' in s and 'points' in s and '->' in s: ops['regrid']['n'] += 1
        elif 'negligible diffusion' in s: ops['diffuse_skipped']['n'] += 1
        elif '[point-budget] regeneration' in s: ops['regen_budget']['n'] += 1
        elif '[point-budget]' in s: ops['point_budget']['n'] += 1
        elif 'outer boundary:' in s: ops['outer_recoded']['n'] += 1
        elif s.startswith('ERROR: implant'): ops['implant_error']['n'] += 1
        elif 'suprem4 panic' in s and 'native oxide' not in s: ops['panic']['n'] += 1
        if s.startswith('[profile]'):
            prof['steps'] += 1
            for k, pat in (('oxide', r'\| oxide ([\d.e+-]+)'), ('diffuse', r'diffuse ([\d.e+-]+)'), ('gridsub', r'gridsub ([\d.e+-]+)')):
                v = num(pat, s); prof[k] += v or 0
            prof['core'] += sum(num(p, s) or 0 for p in (r'core write ([\d.e+-]+)', r'run ([\d.e+-]+)', r'read ([\d.e+-]+)'))
            n = num(r' np (\d+)', s, f=int)
            if n: pts.append(n)
        w = num(r'worst coupling (-?[\d.]+(?:e[-+]?\d+)?)', s)
        if w is not None: worst.append(w)
    out['ops'] = {k: v['n'] for k, v in ops.items() if v['n']}
    out['profile_s'] = {k: round(v, 1) for k, v in prof.items()}
    out['points'] = {'min': min(pts), 'max': max(pts), 'last': pts[-1]} if pts else None
    out['worst_coupling_reported'] = {'min': min(worst), 'n_below_-1': sum(w < -1 for w in worst)} if worst else None
    ck = here / case / 'checkpoints.txt'
    if ck.exists():
        rows = [l.split() for l in ck.read_text().splitlines() if l.strip()]
        t0 = int(rows[0][0]); prev = t0; blocks = []
        for r in rows[1:]:
            blocks.append((r[1], int(r[0]) - prev)); prev = int(r[0])
        out['blocks_s'] = blocks; out['total_s'] = prev - t0
    return out

res = [audit(c) for c in CASES]
(here / 'audit.json').write_text(json.dumps(res, indent=1) + '\n')
for r in res:
    print('==', r['case'], 'total', r.get('total_s'), 's')
    print('  ops', r.get('ops')); print('  profile', r.get('profile_s'), 'points', r.get('points'))
    print('  blocks', r.get('blocks_s'))
