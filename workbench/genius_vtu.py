"""Minimal reader for Genius VTU files (appended base64 data, vtkZLibDataCompressor, UInt32 headers).

Shared by the workbench C-V test (electrical.py); moved here from decks/ucbcmos161/vtu.py.
"""
import base64
import math
import re
import struct
import zlib

import numpy as np

TYPES = {'Float32': '<f4', 'Float64': '<f8', 'Int32': '<i4', 'Int64': '<i8', 'UInt8': '<u1', 'UInt32': '<u4'}


def _array(app, offset, dtype, compressed):
    s = app[offset:]
    if not compressed:
        n = struct.unpack('<I', base64.b64decode(s[:8])[:4])[0]
        raw = base64.b64decode(s[:4 * math.ceil((4 + n) / 3)])[4:4 + n]
        return np.frombuffer(raw, dtype)
    nb = struct.unpack('<3I', base64.b64decode(s[:16]))[0]
    hlen = 4 * (3 + nb)
    hch = 4 * math.ceil(hlen / 3)
    h = struct.unpack(f'<{3 + nb}I', base64.b64decode(s[:hch])[:hlen])
    sizes = h[3:]
    data = base64.b64decode(s[hch:hch + 4 * math.ceil(sum(sizes) / 3)])
    out, pos = [], 0
    for c in sizes:
        out.append(zlib.decompress(data[pos:pos + c]))
        pos += c
    return np.frombuffer(b''.join(out), dtype)


def read(path):
    """{'points': (n,3), 'point': {name: array}, 'cell': {name: array}, 'regions': {id: (name, material)}}"""
    text = open(path, encoding='latin-1').read()
    compressed = 'vtkZLibDataCompressor' in text[:400]
    app = text[text.index('<AppendedData'):]
    app = app[app.index('_') + 1:]
    regions = {int(m[1]): (m[2], m[3]) for m in re.finditer(r'<region id="(\d+)" name="([^"]+)" material="([^"]+)"', text)}
    res = {'point': {}, 'cell': {}, 'regions': regions}
    for section, key in (('PointData', 'point'), ('CellData', 'cell'), ('Points', 'points'), ('Cells', 'cells')):
        m = re.search(f'<{section}[^>]*>(.*?)</{section}>', text, re.S)
        if not m:
            continue
        for d in re.finditer(r'<DataArray([^>]*)/?>', m[1]):
            attrs = dict(re.findall(r'(\w+)="([^"]*)"', d[1]))
            arr = _array(app, int(attrs['offset']), TYPES[attrs['type']], compressed)
            nc = int(attrs.get('NumberOfComponents', 1))
            if nc > 1:
                arr = arr.reshape(-1, nc)
            if key == 'points':
                res['points'] = arr
            else:
                res.setdefault(key, {})[attrs['Name']] = arr
    return res


EPS_OX = 3.9 * 8.854e-14   # F/cm


def gate_charge(path, x_center=None, half_width=0.2):
    """Gate charge per area (C/cm2) from Gauss's law in the gate oxide: Q = eps_ox E_y, with
    E_y = -dpsi/dy averaged (area-weighted) over the SiO2 triangles whose centroid lies within
    x_center +- half_width um.  y points down, so the gate sits above the oxide.  With x_center None
    the window is centred on the middle of the oxide's x extent.
    """
    r = read(path)
    points, psi = r['points'], r['point']['potential[V]']
    connectivity, offsets = r['cells']['connectivity'], r['cells']['offsets']
    starts = np.concatenate([[0], offsets[:-1]])
    oxide = [rid for rid, (_, material) in r['regions'].items() if material == 'SiO2']
    cells = np.where(np.isin(r['cell']['region'], oxide) & (offsets - starts == 3))[0]
    if not len(cells):
        raise ValueError(f'{path}: no gate oxide (SiO2) triangles')
    if x_center is None:
        xs = points[np.concatenate([connectivity[starts[c]:offsets[c]] for c in cells]), 0]
        x_center = (xs.min() + xs.max()) / 2
    charge = area_sum = 0.0
    for c in cells:
        tri = connectivity[starts[c]:offsets[c]]
        x, y = points[tri, 0], points[tri, 1]
        if abs(x.mean() - x_center) > half_width:
            continue
        a = np.array([[x[1] - x[0], y[1] - y[0]], [x[2] - x[0], y[2] - y[0]]])
        det = np.linalg.det(a)
        if abs(det) < 1e-14:
            continue
        gradient = np.linalg.solve(a, [psi[tri[1]] - psi[tri[0]], psi[tri[2]] - psi[tri[0]]])   # V/um
        area = abs(det) / 2
        charge += -EPS_OX * gradient[1] * 1e4 * area
        area_sum += area
    if not area_sum:
        raise ValueError(f'{path}: no oxide triangles within {half_width} um of x = {x_center:g} um')
    return float(charge / area_sum)
