"""Minimal reader for Genius VTU files (appended base64 data, vtkZLibDataCompressor, UInt32 headers)."""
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
