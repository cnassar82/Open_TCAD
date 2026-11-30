"""Parse pdftocairo SVG pages into stroked/filled paths in page coordinates (y down, points)."""
import re
import sys
import xml.etree.ElementTree as ET

NUM = r'-?\d+(?:\.\d+)?(?:e-?\d+)?'


def matrix(t):
    if not t:
        return (1, 0, 0, 1, 0, 0)
    m = re.match(r'matrix\(([^)]*)\)', t)
    return tuple(float(v) for v in m[1].replace(',', ' ').split())


def mul(m, n):   # m * n (apply n first)
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D, a * E + c * F + e, b * E + d * F + f)


def subpaths(d):
    """[(points, closed)] for M/L/Z/C paths (curves: end points only)"""
    out, cur, closed = [], [], False
    toks = re.findall(r'[MLCZ]|' + NUM, d)
    i, cmd = 0, None
    while i < len(toks):
        t = toks[i]
        if t in 'MLCZ':
            cmd = t
            i += 1
            if t == 'Z':
                closed = True
            if t == 'M':
                if cur:
                    out.append((cur, closed))
                cur, closed = [], False
            continue
        if cmd in ('M', 'L'):
            cur.append((float(toks[i]), float(toks[i + 1])))
            i += 2
        elif cmd == 'C':
            cur.append((float(toks[i + 4]), float(toks[i + 5])))
            i += 6
        else:
            i += 1
    if cur:
        out.append((cur, closed))
    return out


def paths(svg):
    """list of dict(stroke, fill, width, subpaths=[(pts, closed)]) in page coordinates"""
    root = ET.parse(svg).getroot()
    res = []

    def walk(el, m):
        m = mul(m, matrix(el.get('transform')))
        tag = el.tag.split('}')[-1]
        if tag in ('defs', 'symbol', 'clipPath', 'mask'):
            return
        if tag == 'path' and el.get('d') and (el.get('stroke') or el.get('fill')):
            a, b, c, d_, e, f = m
            sp = [([(a * x + c * y + e, b * x + d_ * y + f) for x, y in pts], cl) for pts, cl in subpaths(el.get('d'))]
            res.append(dict(stroke=el.get('stroke'), fill=el.get('fill'), width=float(el.get('stroke-width') or 0),
                            sub=sp))
        for ch in el:
            walk(ch, m)

    walk(root, (1, 0, 0, 1, 0, 0))
    return res


def color(s):
    if not s or not s.startswith('rgb'):
        return s
    v = [round(float(x.strip(' %')) * 2.55) for x in s[4:-1].split(',')]
    return '#%02x%02x%02x' % tuple(v)


if __name__ == '__main__':
    for p in paths(sys.argv[1]):
        for pts, cl in p['sub']:
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            print(color(p['stroke']), color(p['fill']), p['width'], len(pts), 'Z' if cl else '-',
                  f'x {min(xs):.1f}-{max(xs):.1f} y {min(ys):.1f}-{max(ys):.1f}')
