"""Shared pieces of the 1D TED prototypes (graded grid to 100 um, implicit diffusion operator)."""
import numpy as np
from scipy.sparse import diags


def grid():
    fine = np.arange(0, 1.0, 0.001)
    coarse = 1.0 + np.cumsum(0.001 * 1.08 ** np.arange(1, 200))
    return np.r_[fine, coarse[coarse < 100.0]] * 1e-4                     # cm, to 100 um


def lap(x, D, dt):
    """(1 - dt d/dx D d/dx) on interior nodes; end rows identity (callers set boundary rows)"""
    n = len(x); h = np.diff(x); Dm = 0.5 * (D[1:] + D[:-1])
    w = np.zeros(n); w[1:-1] = 0.5 * (h[1:] + h[:-1])
    lo = np.zeros(n); up = np.zeros(n); dg = np.ones(n)
    lo[1:-1] = -dt * Dm[:-1] / h[:-1] / w[1:-1]; up[1:-1] = -dt * Dm[1:] / h[1:] / w[1:-1]
    dg[1:-1] = 1 - lo[1:-1] - up[1:-1]
    return diags([lo[1:], dg, up[:-1]], [-1, 0, 1], format='lil')
