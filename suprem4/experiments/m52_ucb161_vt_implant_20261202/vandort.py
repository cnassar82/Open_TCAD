#!/usr/bin/env python3
"""van Dort et al. (Solid-State Electron. 37, 411 (1994)) quantum-mechanical Vt shift estimate on the m52 analytic
model: dEg = 13/9 beta (eps_si/(4 kT))^(1/3) |Es|^(2/3), beta = 4.1e-8 eV cm, Es = q Q(W)/eps_si at threshold;
dVt ~ dEg (1 + Cd/Cox), Cd = eps_si/W.  Electron-fitted; holes (heavier) give a similar or smaller shift."""
import json, numpy as np, vtmodel as m
beta, kT = 4.1e-8, 0.02585
S = json.load(open('vt_shapes.json')); sh = {k: np.interp(m.D, np.array(v['d']), np.array(v['c'])) for k, v in S.items()}
base, trap = m.channel('base'), m.channel('trap')
cases = {'base': base, 'trap': trap, 'trap + 200 A screen': trap + sh['ox200A'] - sh['ox142A'],
         'trap + 200 A, no tail': trap + sh['ox200A_single'] - sh['ox142A']}
for n, N in cases.items():
    psiW, I1 = m.dQ(N); k = np.searchsorted(psiW, 2 * m.phiB); W = m.D[k] * 1e-4
    Es = m.q * I1[k] / m.eps; dEg = 13 / 9 * beta * (m.eps / m.q / (4 * kT)) ** (1 / 3) * Es ** (2 / 3)
    dVt = dEg * (1 + m.eps / W / m.Cox); vt = m.vt(N, 0.801)
    print('%-24s Es %.2e V/cm  W %.0f nm  dVt_QM %.3f V  Vt classical %.3f -> QM %.3f' % (n, Es, W * 1e7, dVt, vt[0], vt[0] - dVt))
