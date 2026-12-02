#!/usr/bin/env python3
"""Depletion-approximation PMOS Vt / body effect from a 1D channel net-donor profile, Vfb fitted on the m51 Genius
baseline.  Vt(Vsb) = Vfb - 2 phiB - q Q(W)/Cox, psi = 2 phiB + Vsb, W from Poisson: (q/eps) int_0^W x N dx = psi."""
import sys, json
from pathlib import Path
import numpy as np
sys.path[:0] = ['/home/chris/Open_TCAD/decks/ucbcmos161', '/home/chris/Open_TCAD/suprem_viewer']
import compare as C
from suprem_viewer import sample_line_profile
q, eps, Cox, phiB = 1.602e-19, 11.7 * 8.854e-14, 3.9 * 8.854e-14 / 8.1e-7, 0.375
M51 = Path('/home/chris/Open_TCAD/suprem4/experiments/m51_ucb161_pmos_trap_device_20261201')
D = np.linspace(1e-4, 1.0, 4001)   # um


def channel(case, step='silicide', field='net'):
    s = C.load(M51 / case / f'tr/pmos/{step}.str'); si = C.column_top(s, C.CH_X, {'Si'})
    if field == 'net':
        y, n = C.net_cut(s, C.CH_X, si + 1e-4, si + 1.0); return np.interp(D, y - si, n)
    v = sample_line_profile(s, field, False, C.CH_X, si + D[0], C.CH_X, si + D[-1], len(D))[1]
    return np.nan_to_num(np.asarray(v, float))


def dQ(N):
    x = D * 1e-4; N = np.clip(N, 1e14, None)
    I1 = np.concatenate([[0], np.cumsum(0.5 * (N[1:] + N[:-1]) * np.diff(x))])            # int N
    Ix = np.concatenate([[0], np.cumsum(0.5 * (x[1:] * N[1:] + x[:-1] * N[:-1]) * np.diff(x))])
    psiW = q / eps * Ix
    return psiW, I1


def vt(N, vfb, vsb=(0, 1, 3)):
    psiW, I1 = dQ(N); out = {}
    for v in vsb:
        psi = 2 * phiB + v; k = np.searchsorted(psiW, psi); out[v] = vfb - 2 * phiB - q * I1[k] / Cox
    g1 = (out[0] - out[1]) / (np.sqrt(2 * phiB + 1) - np.sqrt(2 * phiB))
    g2 = (out[1] - out[3]) / (np.sqrt(2 * phiB + 3) - np.sqrt(2 * phiB + 1))
    return out[0], g1, g2


if __name__ == '__main__':
    base, trap = channel('base'), channel('trap')
    vfb = -0.544 - vt(base, 0.0)[0]
    print('Vfb fitted on base: %.3f V' % vfb)
    for n, N in (('base', base), ('trap', trap)):
        print('%-6s Vt %.3f gamma1 %.3f gamma2 %.3f' % ((n,) + vt(N, vfb)))
    print('Genius: base -0.544 0.507 0.426 | trap -0.367 0.390 0.340')
