"""Implanted dose in a SUPREM .str file.
usage: dose.py FILE COL [nbins] [mat]
COL: index of the solution in the 's' line (0-based among the values).
Prints the total (cm^-2, per the domain width) and the dose per x bin (cm^-2):
the nodes' values times their control volumes, the dose SUPREM's solver conserves
and its implants fill."""
import sys

from inventory_audit import control_volumes


def load(f):
    c, reg, T, nodes = {}, {}, [], {}
    global sols
    for l in open(f):
        s = l.split()
        if not s:
            continue
        if s[0] == 'c':
            c[int(s[1])] = (float(s[2]), float(s[3]))
        elif s[0] == 'r':
            reg[int(s[1])] = int(s[2])
        elif s[0] == 't':
            T.append((int(s[2]), [int(v) for v in s[3:6]]))
        elif s[0] == 's':
            sols = [int(v) for v in s[2:]]
        elif s[0] == 'n':
            nodes[(int(s[1]), int(s[2]))] = [float(v) for v in s[3:]]
    return c, reg, T, nodes


def integrate(f, col, nb=10, matsel=None):
    c, reg, T, nodes = load(f)
    if isinstance(col, str):          # 'sN': the solution with SUPREM id N (arsenic 2, boron 5, ...)
        col = sols.index(int(col[1:]))
    xs = [p[0] for p in c.values()]
    x0, x1 = min(xs), max(xs)
    bins = [0.0] * nb
    tot = 0.0
    for r, v in T:
        m = reg[r]
        if matsel is not None and m != matsel:
            continue
        P = [c[i] for i in v]
        val = [nodes[(i - 1, m)][col] for i in v]   # 'c' ids are 1-based, 'n' 0-based
        # um^2 -> cm^2 : per cm of depth into the page
        q = sum(a * b for a, b in zip(control_volumes(*P), val)) * 1e-8
        tot += q
        xc = sum(p[0] for p in P) / 3
        k = min(nb - 1, int((xc - x0) / (x1 - x0) * nb))
        bins[k] += q
    w = (x1 - x0) * 1e-4
    return tot / w, [b / (w / nb) for b in bins], (x0, x1)


if __name__ == '__main__':
    f, col = sys.argv[1], (sys.argv[2] if sys.argv[2].startswith('s') else int(sys.argv[2]))
    nb = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    mat = int(sys.argv[4]) if len(sys.argv) > 4 else None
    t, b, (x0, x1) = integrate(f, col, nb, mat)
    print('%s total %.4e  bins %s' % (f, t, ' '.join('%.3f' % (v / t if t else 0) for v in b)))
