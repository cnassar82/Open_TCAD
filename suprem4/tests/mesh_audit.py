"""Checks of a saved SUPREM-IV structure's mesh, shared by the mesh regressions: finite values, unique triangles of
positive area, mutual neighbours, and no overlapping horizontal or vertical boundary edges.

These functions were part of run_oxidation_perturbations.py, whose own deck is gone.
"""
from collections import defaultdict
import math


def audit(path):
    coordinates, regions, triangles = {}, set(), {}
    for line in path.read_text().splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "c":
            coordinates[int(p[1])] = tuple(map(float, p[2:4]))
        elif p[0] == "r":
            regions.add(int(p[1]))
        elif p[0] == "n":
            if not all(math.isfinite(float(x)) for x in p[3:]):
                raise ValueError(f"nonfinite solution at node record {p[1]}")
        elif p[0] == "t":
            tid = int(p[1])
            if tid in triangles:
                raise ValueError(f"duplicate triangle ID {tid}")
            triangles[tid] = (int(p[2]), tuple(map(int, p[3:6])),
                              tuple(map(int, p[6:9])))
    if not triangles:
        raise ValueError("no triangles")
    seen, edges, areas = set(), defaultdict(list), defaultdict(float)
    for tid, (region, vertices, neighbors) in triangles.items():
        if region not in regions or len(set(vertices)) != 3 or len(neighbors) != 3:
            raise ValueError(f"invalid triangle {tid}")
        key = tuple(sorted(vertices))
        if key in seen:
            raise ValueError(f"duplicate triangle {tid}")
        seen.add(key)
        a, b, c = [coordinates[v] for v in vertices]
        if not all(math.isfinite(x) for point in (a, b, c) for x in point):
            raise ValueError(f"nonfinite coordinates at {tid}")
        area = ((b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])) / 2
        if area <= 0:
            raise ValueError(f"nonpositive area at triangle {tid}: {area}")
        areas[region] += area
        for i in range(3):
            edge = tuple(sorted((vertices[(i+1) % 3], vertices[(i+2) % 3])))
            edges[edge].append((tid, neighbors[i]))
    for edge, owners in edges.items():
        if len(owners) == 2:
            (t, n), (u, m) = owners
            valid = n == u and m == t
        else:
            valid = len(owners) == 1 and owners[0][1] < 0
        if not valid:
            raise ValueError(f"invalid edge ownership/neighbors: {edge}: {owners}")
    # Distinct vertex IDs can describe overlapping exposed edges.  Topological
    # ownership and positive triangle areas do not catch that malformed surface.
    boundary_axis_overlap(coordinates, [edge for edge, owners in edges.items()
                                        if len(owners) == 1])
    return {"triangles": len(triangles), "area_by_region_um2": dict(areas)}


def boundary_axis_overlap(coordinates, boundary_edges):
    """Reject exactly collinear horizontal/vertical boundary edge overlap."""
    horizontal, vertical = defaultdict(list), defaultdict(list)
    for a, b in boundary_edges:
        x0, y0 = coordinates[a]
        x1, y1 = coordinates[b]
        if y0 == y1:
            horizontal[y0].append((min(x0, x1), max(x0, x1), a, b))
        if x0 == x1:
            vertical[x0].append((min(y0, y1), max(y0, y1), a, b))
    for axis, groups in (("horizontal", horizontal), ("vertical", vertical)):
        for ordinate, segments in groups.items():
            segments.sort()
            for i, first in enumerate(segments):
                for second in segments[i + 1:]:
                    if second[0] >= first[1]:
                        break
                    if min(first[1], second[1]) > second[0]:
                        raise ValueError(
                            f"overlapping {axis} boundary edges at {ordinate}: "
                            f"{first[2:]} and {second[2:]}")


# --- material probes of a cut (from the validate.py of the first SubCmos deck)
def read(path):
    coords={}; regions={}; triangles=[]; nodes={}; species=[]
    for line in path.read_text().splitlines():
        p=line.split()
        if not p:continue
        if p[0]=='c':coords[int(p[1])]=tuple(map(float,p[2:4]))
        elif p[0]=='r':regions[int(p[1])]=int(p[2])
        elif p[0]=='t':triangles.append((regions[int(p[2])],tuple(map(int,p[3:6]))))
        elif p[0]=='s':species=list(map(int,p[2:]))
        elif p[0]=='n':nodes[int(p[1])+1,int(p[2])]=dict(zip(species,map(float,p[3:])))
    return coords,triangles,nodes


def intervals(mesh,x,material):
    coords,triangles,_=mesh; spans=[]
    for mat,vs in triangles:
        if mat!=material:continue
        pts=[coords[v] for v in vs];ys=[]
        for a,b in zip(pts,pts[1:]+pts[:1]):
            if a[0]==b[0]:
                if abs(a[0]-x)<1e-10:ys.extend((a[1],b[1]))
            elif min(a[0],b[0])<=x<=max(a[0],b[0]):
                ys.append(a[1]+(b[1]-a[1])*(x-a[0])/(b[0]-a[0]))
        if ys:spans.append((min(ys),max(ys)))
    merged=[]
    for a,b in sorted(spans):
        if merged and a<=merged[-1][1]+1e-7:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:merged.append((a,b))
    return merged


def dielectric_separation(mesh):
    """A gate stack must not short its dielectric even at a shared vertex."""
    coords,tris,_=mesh
    silicon={coords[v] for mat,vs in tris if mat==3 for v in vs}
    poly={coords[v] for mat,vs in tris if mat==4 for v in vs}
    contacts=sorted(silicon & poly)
    if contacts:
        raise ValueError(f'poly touches silicon at {len(contacts)} dielectric pinch-outs; first coordinates: {contacts[:5]}')
    return {'poly_silicon_point_contacts':0}


def gate_dielectric(mesh):
    """Require oxide material, rather than just a positive poly/silicon gap."""
    coords,tris,_=mesh
    dielectric_separation(mesh)
    poly=[coords[v] for mat,vs in tris if mat==4 for v in vs]
    if not poly:raise ValueError('missing poly gate')
    left,right=min(p[0] for p in poly),max(p[0] for p in poly)
    result=[]
    for fraction in (.1,.25,.5,.75,.9):
        x=left+(right-left)*fraction
        ps=intervals(mesh,x,4);ss=intervals(mesh,x,3)
        if not ps or not ss:raise ValueError(f'missing gate stack at x={x} um')
        bottom,top=ps[0][1],ss[0][0]
        tolerance=8*math.ulp(max(abs(bottom),abs(top),1e-12))
        if top<=bottom:raise ValueError(f'no positive gate dielectric at x={x} um')
        if not any(a<=bottom+tolerance and b>=top-tolerance for a,b in intervals(mesh,x,1)):
            raise ValueError(f'missing oxide material in gate gap at x={x} um: poly bottom={bottom}, silicon top={top}')
        result.append({'x_um':x,'oxide_thickness_um':top-bottom})
    # Stored triangles are positively oriented. A boundary edge directed
    # toward decreasing x has a downward-facing outward normal. Require an
    # oxide neighbor along every such gate edge, including between probes.
    # Use exact represented coordinates, allowing distinct material nodes at
    # the same interface point without accepting a finite gap.
    edges={}
    for mat,vs in tris:
        for a,b in zip(vs,vs[1:]+vs[:1]):
            key=tuple(sorted((coords[a],coords[b])))
            edges.setdefault(key,[]).append(mat)
    underside_edges=0
    for mat,vs in tris:
        if mat!=4:continue
        for a,b in zip(vs,vs[1:]+vs[:1]):
            owners=edges[tuple(sorted((coords[a],coords[b])))]
            if coords[b][0]<coords[a][0] and owners.count(4)==1:
                underside_edges+=1
                if sorted(owners)!=[1,4]:
                    raise ValueError(f'missing oxide material along gate underside edge {coords[a]} to {coords[b]}: owners={owners}')
    if not underside_edges:raise ValueError('no downward-facing gate interface edges')
    return result
