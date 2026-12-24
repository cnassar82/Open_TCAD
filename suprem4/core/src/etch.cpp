// Polygon etch (2026-11-28): an etch is a geometric operation on the material outlines
// (material minus cutter polygon), followed by a remesh of only the band of triangles
// the cutter touches and a conservative field transfer.  Cutting the triangle mesh
// directly (SUPREM's etch) left slivers wherever the cutter ran close to existing mesh
// lines - e.g. along the merged gate-oxide / spacer-oxide boundary of a spacer etch:
// 3078 sub-resolution edges, a failed local repair and a 13 min full regeneration.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <functional>
#include <tuple>
#include <set>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "clipper2/clipper.h"
#include "CDT.h"
#include "suprem_core/etch.hpp"
#include "suprem_core/evolve.hpp"
#include "suprem_core/locate.hpp"
#include "suprem_core/mesh.hpp"
#include "suprem_core/remesh.hpp"
#include "suprem_core/suprem_check.hpp"
#include "suprem_core/transfer.hpp"

namespace suprem_core {
namespace {
using namespace Clipper2Lib;
constexpr double S = 1e6;   // grid units per um (as evolve.cpp)
Point64 g64(const Point &p) { return Point64((int64_t)std::llround(p.x * S), (int64_t)std::llround(p.y * S)); }
Point gf(const Point64 &p) { return {p.x / S, p.y / S}; }
uint64_t ekey(int a, int b) { if (a > b) std::swap(a, b); return ((uint64_t)(uint32_t)a << 32) | (uint32_t)b; }

bool seg_cross(const Point &a, const Point &b, const Point &c, const Point &d)
{
    auto o = [](const Point &p, const Point &q, const Point &r) {
        const double v = (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
        return (v > 0) - (v < 0);
    };
    const int o1 = o(a, b, c), o2 = o(a, b, d), o3 = o(c, d, a), o4 = o(c, d, b);
    if (o1 != o2 && o3 != o4) return true;
    auto on = [](const Point &p, const Point &q, const Point &r) {   // r on segment pq (collinear)
        return std::min(p.x, q.x) <= r.x && r.x <= std::max(p.x, q.x) && std::min(p.y, q.y) <= r.y && r.y <= std::max(p.y, q.y);
    };
    return (o1 == 0 && on(a, b, c)) || (o2 == 0 && on(a, b, d)) || (o3 == 0 && on(c, d, a)) || (o4 == 0 && on(c, d, b));
}

// Constrained Delaunay triangulation of the band's material outlines (all loops as
// constraints, sub-resolution crossings between separately cut outlines resolved by the
// library), each triangle labelled by the outline that contains its centroid; triangles
// outside every outline are ambient.  Interior quality is left to the core pass that
// follows every etch.
bool band_cdt(const std::vector<Shape> &shapes, const std::map<std::pair<int64_t, int64_t>, Point> &exact, Mesh &local, std::string &err,
              const std::vector<Point> &interior = {})
{
    std::map<std::pair<int64_t, int64_t>, int> vid;
    std::vector<CDT::V2d<double>> V;
    std::vector<CDT::Edge> E;
    std::set<uint64_t> seen;
    auto vertex = [&](const Point &p) {
        const Point64 q = g64(p);
        auto it = vid.find({q.x, q.y});
        if (it != vid.end()) return it->second;
        const int i = (int)V.size();
        vid[{q.x, q.y}] = i;
        // an existing mesh point keeps its exact coordinates (orientations then match the
        // stitched mesh); new outline vertices are on the integer grid
        auto ex = exact.find({q.x, q.y});
        if (ex != exact.end()) V.push_back(CDT::V2d<double>(ex->second.x * S, ex->second.y * S));
        else V.push_back(CDT::V2d<double>((double)q.x, (double)q.y));
        return i;
    };
    std::vector<std::vector<Path64>> paths(shapes.size());
    for (size_t s = 0; s < shapes.size(); ++s)
        for (const auto &loop : shapes[s].loops) {
            Path64 p;
            for (size_t i = 0; i < loop.size(); ++i) {
                p.push_back(g64(loop[i]));
                const int a = vertex(loop[i]), b = vertex(loop[(i + 1) % loop.size()]);
                if (a != b && seen.insert(ekey(a, b)).second) E.push_back(CDT::Edge((CDT::VertInd)a, (CDT::VertInd)b));
            }
            paths[s].push_back(p);
        }
    for (const Point &p : interior) vertex(p);   // unconstrained, inside the outlines
    if (V.size() < 3) { err = "empty band"; return false; }
    try {
        CDT::Triangulation<double> cdt(CDT::VertexInsertionOrder::Auto, CDT::IntersectingConstraintEdges::TryResolve, 0.0);
        cdt.insertVertices(V);
        cdt.insertEdges(E);
        cdt.eraseSuperTriangle();
        local = Mesh();
        for (const auto &v : cdt.vertices) local.point.push_back({v.x / S, v.y / S});
        std::map<int, int> region_of_material;
        for (const auto &t : cdt.triangles) {
            const auto &a = cdt.vertices[t.vertices[0]], &b = cdt.vertices[t.vertices[1]], &c = cdt.vertices[t.vertices[2]];
            const double ar = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
            if (ar == 0) continue;
            const Point64 cen((int64_t)std::llround((a.x + b.x + c.x) / 3), (int64_t)std::llround((a.y + b.y + c.y) / 3));
            int owner = -1;
            for (size_t s = 0; s < shapes.size() && owner < 0; ++s) {
                if (paths[s].empty() || PointInPolygon(cen, paths[s][0]) != PointInPolygonResult::IsInside) continue;
                bool in_hole = false;
                for (size_t h = 1; h < paths[s].size() && !in_hole; ++h)
                    in_hole = PointInPolygon(cen, paths[s][h]) != PointInPolygonResult::IsOutside;
                if (!in_hole) owner = (int)s;
            }
            if (owner < 0) continue;   // ambient
            const int k = shapes[owner].material;
            if (!region_of_material.count(k)) { region_of_material[k] = (int)local.region_material.size(); local.region_material.push_back(k); }
            Triangle tr;
            tr.region = region_of_material[k];
            tr.v[0] = (int)t.vertices[0]; tr.v[1] = (int)t.vertices[1]; tr.v[2] = (int)t.vertices[2];
            if (ar < 0) std::swap(tr.v[1], tr.v[2]);
            for (int j = 0; j < 3; ++j) tr.nb[j] = EXPOSED;
            local.triangle.push_back(tr);
        }
    } catch (const std::exception &e) {
        err = e.what();
        return false;
    }
    return true;
}

// One connected piece per region (SUPREM's contract): every further piece of a region
// gets its own region of the same material; regions without triangles are dropped.
int split_region_components(Mesh &out)
{
    int split = 0;
    // one connected piece per region (SUPREM's contract): an etch that splits a region
    // (a resist window, a cut through a film) gives every further piece its own region
    {
        const int ntri = (int)out.triangle.size();
        std::vector<int> comp(ntri, -1);
        std::map<int, int> first_comp_of_region;
        int ncomp = 0;
        for (int t0 = 0; t0 < ntri; ++t0) {
            if (comp[t0] >= 0) continue;
            const int reg = out.triangle[t0].region;
            std::vector<int> st{t0};
            comp[t0] = ncomp;
            while (!st.empty()) {
                const int t = st.back(); st.pop_back();
                for (int j = 0; j < 3; ++j) {
                    const int n = out.triangle[t].nb[j];
                    if (n >= 0 && comp[n] < 0 && out.triangle[n].region == reg) { comp[n] = ncomp; st.push_back(n); }
                }
            }
            if (!first_comp_of_region.count(reg)) first_comp_of_region[reg] = ncomp;
            else {   // a further piece: a new region of the same material
                const int nr = (int)out.region_material.size();
                out.region_material.push_back(out.region_material[reg]);
                for (int t = 0; t < ntri; ++t) if (comp[t] == ncomp) out.triangle[t].region = nr;
                ++split;
            }
            ++ncomp;
        }
        // regions left without triangles (a piece etched away entirely) are dropped
        std::vector<int> used(out.region_material.size(), 0);
        for (const Triangle &t : out.triangle) used[t.region] = 1;
        std::vector<int> remap(out.region_material.size(), -1);
        std::vector<int> mats;
        for (size_t r = 0; r < used.size(); ++r) if (used[r]) { remap[r] = (int)mats.size(); mats.push_back(out.region_material[r]); }
        for (Triangle &t : out.triangle) t.region = remap[t.region];
        out.region_material = mats;
    }
    return split;
}

// Boolean operation that keeps collinear vertices: the coat's inner boundary must contain
// every vertex of the old surface, or a coat edge spans several old edges (an edge then
// "shared by 3 triangles", and grid-rounded points off the surface).
Paths64 boolop(ClipType ct, const Paths64 &subj, const Paths64 &clip)
{
    Clipper64 c;
    c.PreserveCollinear(true);
    c.AddSubject(subj);
    if (!clip.empty()) c.AddClip(clip);
    Paths64 out;
    c.Execute(ct, FillRule::NonZero, out);
    return out;
}
}  // namespace

// public: one connected piece per region (used by the update path, capi.cpp)
int split_disconnected_regions(Mesh &m) { return split_region_components(m); }

// The etch itself on a cutter of one or more polygons (holes allowed; inside = nonzero
// winding): the isotropic etch's cutter is the union of the round neighbourhoods of the
// exposed surface.
EtchResult polygon_etch_paths(const Mesh &m, const Paths64 &CC, int material, const EtchOptions &opt)
{
    EtchResult res;
    const int nt = (int)m.triangle.size();
    {
        double a = 0;
        for (const Path64 &p : CC) a += std::fabs(Area(p));
        if (CC.empty() || a == 0) { res.message = "degenerate cutter"; return res; }
    }
    Rect64 cb = GetBounds(CC);
    // cutter edges, all loops
    std::vector<std::pair<Point, Point>> cseg;
    for (const Path64 &p : CC)
        for (size_t i = 0; i < p.size(); ++i) cseg.push_back({gf(p[i]), gf(p[(i + 1) % p.size()])});
    auto in_cutter = [&](const Point64 &q) {   // 1 inside, 2 on, 0 outside (nonzero winding)
        int w = 0;
        for (const Path64 &p : CC) {
            const PointInPolygonResult r = PointInPolygon(q, p);
            if (r == PointInPolygonResult::IsOn) return 2;
            if (r == PointInPolygonResult::IsInside) w += Area(p) > 0 ? 1 : -1;
        }
        return w != 0 ? 1 : 0;
    };
    auto targeted = [&](int t) { const int k = m.material_of(t); return k != GAS && (material < 0 || k == material); };

    // 1. classify the targeted triangles: removed (inside), crossing, kept (outside)
    std::vector<int> inside_pt(m.point.size(), -1);
    auto in_c = [&](int v) {
        if (inside_pt[v] < 0) {
            inside_pt[v] = in_cutter(g64(m.point[v]));
        }
        return inside_pt[v];
    };
    std::vector<char> state(nt, 0);   // 0 untouched, 1 removed, 2 crossing
    int removed = 0, crossing = 0;
    for (int t = 0; t < nt; ++t) {
        if (!targeted(t)) continue;
        const Triangle &tr = m.triangle[t];
        Rect64 tb = GetBounds(Path64{g64(m.point[tr.v[0]]), g64(m.point[tr.v[1]]), g64(m.point[tr.v[2]])});
        if (tb.right < cb.left || tb.left > cb.right || tb.bottom < cb.top || tb.top > cb.bottom) continue;
        int nin = 0, nout = 0;
        for (int v : tr.v) { const int s = in_c(v); nin += s == 1; nout += s == 0; }
        bool cut = nin > 0 && nout > 0;
        if (!cut) {   // a cutter edge through the triangle (corner clipped, thin cutter, edge on the cutter)
            for (size_t i = 0; i < cseg.size() && !cut; ++i) {
                const Point a = cseg[i].first, b = cseg[i].second;
                for (int k = 0; k < 3 && !cut; ++k)
                    cut = seg_cross(a, b, m.point[tr.v[k]], m.point[tr.v[(k + 1) % 3]]);
            }
        }
        if (cut) { state[t] = 2; ++crossing; }
        else if (nout == 0) { state[t] = 1; ++removed; }
    }
    res.removed = removed;
    res.crossing = crossing;
    if (!removed && !crossing) { res.ok = true; res.changed = false; res.message = "cutter misses the material"; return res; }

    // 2. band: crossing triangles and every triangle sharing a vertex with one (any material),
    // so the remesh has room; removed triangles disappear
    std::vector<char> band(nt, 0);
    {
        std::vector<char> vb(m.point.size(), 0);
        for (int t = 0; t < nt; ++t) if (state[t] == 2) for (int v : m.triangle[t].v) vb[v] = 1;
        for (int t = 0; t < nt; ++t) {
            if (state[t] == 1) continue;
            if (state[t] == 2) { band[t] = 1; continue; }
            for (int v : m.triangle[t].v) if (vb[v]) { band[t] = 1; break; }
        }
    }
    // 3. local shapes: per material, union of the band triangles; targeted ones minus the cutter
    std::map<int, Paths64> mat;
    for (int t = 0; t < nt; ++t) {
        if (!band[t]) continue;
        const Triangle &tr = m.triangle[t];
        Path64 p{g64(m.point[tr.v[0]]), g64(m.point[tr.v[1]]), g64(m.point[tr.v[2]])};
        if (Area(p) < 0) std::reverse(p.begin(), p.end());
        if (Area(p) == 0) continue;
        mat[m.material_of(t)].push_back(p);
    }
    std::vector<Shape> shapes;
    const double min_area = opt.resolution_um * opt.resolution_um;   // um^2: crumbs below the resolution go
    for (auto &[k, paths] : mat) {
        Paths64 u = Union(paths, FillRule::NonZero);
        if (k != GAS && (material < 0 || k == material)) {
            u = Difference(u, CC, FillRule::NonZero);
            // opening at the resolution, near the cutter only: the parts of the etched
            // material thinner than the resolution that the cut created (an etch that
            // stops on an interface leaves slivers along it) go; the band's outer
            // boundary, shared with the untouched mesh, is not moved
            const double r = 0.5 * opt.resolution_um * S;
            Paths64 open = InflatePaths(InflatePaths(u, -r, JoinType::Miter, EndType::Polygon), r, JoinType::Miter, EndType::Polygon);
            Paths64 thin = Difference(u, open, FillRule::NonZero);
            Paths64 nearc = InflatePaths(CC, 2 * r, JoinType::Miter, EndType::Polygon);
            nearc = Difference(nearc, InflatePaths(CC, -2 * r, JoinType::Miter, EndType::Polygon), FillRule::NonZero);
            Paths64 drop = Intersect(thin, nearc, FillRule::NonZero);
            if (!drop.empty()) u = Difference(u, drop, FillRule::NonZero);
        }
        PolyTree64 tree;
        Clipper64 cl;
        cl.AddSubject(u);
        cl.Execute(ClipType::Union, FillRule::NonZero, tree);
        std::vector<const PolyPath64 *> stack;
        for (size_t i = 0; i < tree.Count(); ++i) stack.push_back(tree.Child(i));
        while (!stack.empty()) {
            const PolyPath64 *o = stack.back(); stack.pop_back();
            Shape s; s.material = k;
            std::vector<Point> outer;
            for (const Point64 &q : o->Polygon()) outer.push_back(gf(q));
            double a = std::fabs(Area(o->Polygon())) / (S * S);
            for (size_t j = 0; j < o->Count(); ++j) {
                const PolyPath64 *h = o->Child(j);
                std::vector<Point> hole;
                for (const Point64 &q : h->Polygon()) hole.push_back(gf(q));
                s.loops.push_back(hole);
                for (size_t c = 0; c < h->Count(); ++c) stack.push_back(h->Child(c));
            }
            if (a < min_area) { ++res.crumbs; continue; }
            s.loops.insert(s.loops.begin(), outer);
            shapes.push_back(s);
        }
    }
    // 4. the band is triangulated from the old mesh itself (below); the outlines just
    // built only decide which triangles of the etched material remain
    // sub-resolution disagreements between the separately cut material outlines (grid
    // rounding near corners, a hole touching its outer loop): the same cleanup as the
    // core's regeneration path
    {
        RepairOptions ro;
        ro.delta = 1e-3;
        // a slit thinner than the resolution that the cut leaves between the etched
        // material and another one cannot be opened: it goes back to the etched
        // material (its edge moves onto the neighbour), never to the neighbour.  With
        // the default order a resist mask edge 2-4 A off a gate's sidewall oxide filled
        // the slit with oxide: "changed the area of an unetched material", SUPREM cut
        // the mesh, and the regenerated mesh grew 16k -> 25k points (2026-11-29).
        if (material >= 0) {
            ro.fill_priority.erase(std::remove(ro.fill_priority.begin(), ro.fill_priority.end(), material), ro.fill_priority.end());
            ro.fill_priority.insert(ro.fill_priority.begin(), material);
        }
        res.cleaned = clean_shapes(shapes, ro);
    }
    if (const char *dbg = std::getenv("SUPREM4_ETCH_DEBUG")) {   // local outlines for inspection
        if (FILE *f = std::fopen(dbg, "w")) {
            for (size_t i = 0; i < shapes.size(); ++i)
                for (size_t l = 0; l < shapes[i].loops.size(); ++l)
                    for (size_t q = 0; q < shapes[i].loops[l].size(); ++q)
                        std::fprintf(f, "%zu %d %zu %zu %.9f %.9f\n", i, shapes[i].material, l, q, shapes[i].loops[l][q].x, shapes[i].loops[l][q].y);
            std::fclose(f);
        }
    }
    // 5. stitch: kept triangles + band mesh; band-boundary points must coincide exactly
    Mesh out;
    out.version = m.version; out.dim = m.dim; out.nvrt = m.nvrt; out.nedg = m.nedg;
    out.has_model = m.has_model; out.orientation = m.orientation; out.last_temperature = m.last_temperature;
    out.implanted = m.implanted; out.trailer = m.trailer; out.species = m.species;
    out.region_material = m.region_material;
    std::unordered_map<uint64_t, int> at;   // grid point -> new index
    auto gkey = [](const Point64 &q) { return ((uint64_t)(uint32_t)(q.x & 0xffffffff) << 32) ^ (uint64_t)(uint32_t)(q.y & 0xffffffff); };
    std::vector<int> old_new(m.point.size(), -1);
    std::map<std::pair<int64_t, int64_t>, int> grid;
    auto add_point = [&](const Point &p) {
        const Point64 q = g64(p);
        auto it = grid.find({q.x, q.y});
        if (it != grid.end()) return it->second;
        const int i = (int)out.point.size();
        out.point.push_back(p);
        grid[{q.x, q.y}] = i;
        return i;
    };
    (void)at; (void)gkey;
    std::map<uint64_t, int> codes;
    const bool relabel = opt.relabel_to >= 0;
    int new_reg = -1;   // relabel: a region of the new material (pieces split / merged below)
    if (relabel) {
        for (size_t q = 0; q < out.region_material.size() && new_reg < 0; ++q) if (out.region_material[q] == opt.relabel_to) new_reg = (int)q;
        if (new_reg < 0) { new_reg = (int)out.region_material.size(); out.region_material.push_back(opt.relabel_to); }
    }
    for (int t = 0; t < nt; ++t) {
        if (band[t] || (state[t] == 1 && !relabel)) continue;
        Triangle tr = m.triangle[t];
        if (state[t] == 1) tr.region = new_reg;
        for (int k = 0; k < 3; ++k) {
            if (old_new[tr.v[k]] < 0) old_new[tr.v[k]] = add_point(m.point[tr.v[k]]);
        }
        for (int j = 0; j < 3; ++j)
            if (tr.nb[j] < 0) codes[ekey(old_new[tr.v[(j + 1) % 3]], old_new[tr.v[(j + 2) % 3]])] = tr.nb[j];
        for (int k = 0; k < 3; ++k) tr.v[k] = old_new[tr.v[k]];
        out.triangle.push_back(tr);
    }
    const int kept_points = (int)out.point.size();
    const int kept_tris = (int)out.triangle.size();
    std::unordered_set<int> fresh_pts;   // points the triangulation created (not old vertices)
    std::unordered_map<int, uint64_t> wall_of;   // of those, the cutter's crossings with an interface: point -> old edge
    // The band, triangulated exactly (2026-11-29).  Rebuilding it from Clipper outlines
    // (grid-rounded, simplified, separately cut per material) let it disagree with the
    // kept triangles by fractions of an angstrom: flat triangles, T-junctions, edges shared
    // by three triangles, each a fallback to SUPREM's cut or a regeneration.  Now the
    // triangulation is constrained by the old mesh's own edges, exactly:
    //   - the band's border (edges to kept triangles or to the ambient) and every edge
    //     between two band regions, with their old vertices;
    //   - the cutter, clipped to the triangles it crosses; its crossings with old edges are
    //     points on those edges (computed once per pair, shared by both sides).
    // Each new triangle lies inside one old region and keeps it; an unetched material is
    // never changed.  The outlines above (cut, sub-resolution opening and slit rules) only
    // decide which triangles of the etched material, inside a crossing triangle, remain.
    {
        std::vector<CDT::V2d<double>> V;
        std::vector<int> cdt_old;                       // cdt vertex -> old point, or -1
        std::unordered_map<int, int> old_cdt;
        std::map<std::pair<double, double>, int> newv;
        auto vold = [&](int v) {
            auto it = old_cdt.find(v);
            if (it != old_cdt.end()) return it->second;
            const int i = (int)V.size();
            V.push_back(CDT::V2d<double>(m.point[v].x, m.point[v].y));
            cdt_old.push_back(v); old_cdt[v] = i;
            return i;
        };
        auto vnew = [&](const Point &p) {
            auto it = newv.find({p.x, p.y});
            if (it != newv.end()) return it->second;
            const int i = (int)V.size();
            V.push_back(CDT::V2d<double>(p.x, p.y));
            cdt_old.push_back(-1); newv[{p.x, p.y}] = i;
            return i;
        };
        auto orient = [](const Point &p, const Point &q, const Point &r) {
            return (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
        };
        const double snap = 1e-5;   // um: a crossing this close to an old vertex is that vertex
        const int nc = (int)cseg.size();
        // crossings of cutter edge i with old edge (u, v), u < v: the point lies on the old edge
        std::map<std::pair<int, uint64_t>, std::pair<double, int>> xcache;   // -> (t along the cutter, cdt vertex) or t < 0
        std::unordered_map<uint64_t, std::vector<std::pair<double, int>>> on_edge;   // old edge -> (s from the lower index, vertex)
        auto crossing_of = [&](int i, int u, int v) -> std::pair<double, int> {
            if (u > v) std::swap(u, v);
            const auto key = std::make_pair(i, ekey(u, v));
            auto it = xcache.find(key);
            if (it != xcache.end()) return it->second;
            std::pair<double, int> r{-1.0, -1};
            const Point &A = cseg[i].first, &B = cseg[i].second, &U = m.point[u], &W = m.point[v];
            const double dx = B.x - A.x, dy = B.y - A.y, ex = W.x - U.x, ey = W.y - U.y;
            const double den = dx * ey - dy * ex;
            const double le = std::hypot(ex, ey), lc = std::hypot(dx, dy);
            if (std::fabs(den) > 1e-15 * le * lc && le > 0 && lc > 0) {
                const double t = ((U.x - A.x) * ey - (U.y - A.y) * ex) / den;
                const double sp = ((U.x - A.x) * dy - (U.y - A.y) * dx) / den;
                const double et = 1e-12, es = 1e-12;
                if (t >= -et && t <= 1 + et && sp >= -es && sp <= 1 + es) {
                    int id;
                    if (sp * le < snap) id = vold(u);
                    else if ((1 - sp) * le < snap) id = vold(v);
                    else {
                        id = vnew({U.x + sp * ex, U.y + sp * ey});
                        on_edge[ekey(u, v)].push_back({sp, id});
                    }
                    r = {std::min(1.0, std::max(0.0, t)), id};
                }
            }
            xcache[key] = r;
            return r;
        };
        std::vector<CDT::Edge> E;
        std::set<std::pair<int, int>> eseen;
        auto add_edge = [&](int a, int b) {
            if (a == b) return;
            if (eseen.insert({std::min(a, b), std::max(a, b)}).second) E.push_back(CDT::Edge((CDT::VertInd)a, (CDT::VertInd)b));
        };
        // band vertices first (exact old coordinates)
        for (int t = 0; t < nt; ++t) if (band[t]) for (int v : m.triangle[t].v) vold(v);
        // the cutter inside the crossing triangles
        for (int t = 0; t < nt; ++t) {
            if (state[t] != 2) continue;
            const Triangle &tr = m.triangle[t];
            const Point &P0 = m.point[tr.v[0]], &P1 = m.point[tr.v[1]], &P2 = m.point[tr.v[2]];
            const double ar = orient(P0, P1, P2);
            const double sg = ar > 0 ? 1 : -1;
            const double tx0 = std::min({P0.x, P1.x, P2.x}), tx1 = std::max({P0.x, P1.x, P2.x});
            const double ty0 = std::min({P0.y, P1.y, P2.y}), ty1 = std::max({P0.y, P1.y, P2.y});
            auto inside = [&](const Point &p, double tol) {
                return sg * orient(P0, P1, p) >= -tol && sg * orient(P1, P2, p) >= -tol && sg * orient(P2, P0, p) >= -tol;
            };
            for (int i = 0; i < nc; ++i) {
                const Point &A = cseg[i].first, &B = cseg[i].second;
                if (std::max(A.x, B.x) < tx0 || std::min(A.x, B.x) > tx1 || std::max(A.y, B.y) < ty0 || std::min(A.y, B.y) > ty1) continue;
                std::vector<std::pair<double, int>> pts;
                for (int k = 0; k < 3; ++k) {
                    auto r = crossing_of(i, tr.v[(k + 1) % 3], tr.v[(k + 2) % 3]);
                    if (r.second >= 0) pts.push_back(r);
                }
                for (int e = 0; e < 2; ++e) {   // cutter end points inside the triangle
                    const Point &p = e ? B : A;
                    if (!inside(p, 0)) continue;
                    int id = -1;
                    for (int v : tr.v) if (std::hypot(m.point[v].x - p.x, m.point[v].y - p.y) < snap) id = vold(v);
                    if (id < 0) id = vnew(p);
                    pts.push_back({e ? 1.0 : 0.0, id});
                }
                std::sort(pts.begin(), pts.end());
                for (size_t q = 0; q + 1 < pts.size(); ++q) {
                    if (pts[q].second == pts[q + 1].second) continue;
                    const double tm = 0.5 * (pts[q].first + pts[q + 1].first);
                    const Point mid{A.x + tm * (B.x - A.x), A.y + tm * (B.y - A.y)};
                    if (inside(mid, 1e-18)) add_edge(pts[q].second, pts[q + 1].second);
                }
            }
        }
        // old edges that separate regions or bound the band, split at the cutter crossings
        std::unordered_map<int, uint64_t> wall_cdt;   // crossing (cdt vertex) -> its old edge
        for (int t = 0; t < nt; ++t) {
            if (!band[t]) continue;
            const Triangle &tr = m.triangle[t];
            for (int j = 0; j < 3; ++j) {
                const int n = tr.nb[j];
                if (n >= 0 && band[n] && m.triangle[n].region == tr.region) continue;
                int u = tr.v[(j + 1) % 3], v = tr.v[(j + 2) % 3];
                if (u > v) std::swap(u, v);
                std::vector<std::pair<double, int>> pts{{0.0, vold(u)}, {1.0, vold(v)}};
                auto it = on_edge.find(ekey(u, v));
                if (it != on_edge.end()) {
                    pts.insert(pts.end(), it->second.begin(), it->second.end());
                    for (const auto &x : it->second) wall_cdt[x.second] = ekey(u, v);
                }
                std::sort(pts.begin(), pts.end());
                for (size_t q = 0; q + 1 < pts.size(); ++q) add_edge(pts[q].second, pts[q + 1].second);
            }
        }
        // what remains of each etched material (outlines after the cut and the
        // sub-resolution rules), for the labels
        std::map<int, std::vector<std::vector<Path64>>> keep;
        for (const Shape &sh : shapes) {
            if (sh.material == GAS || !(material < 0 || sh.material == material)) continue;
            std::vector<Path64> loops;
            for (const auto &l : sh.loops) { Path64 p; for (const Point &q : l) p.push_back(g64(q)); loops.push_back(p); }
            keep[sh.material].push_back(loops);
        }
        auto kept_at = [&](int k, const Point &c) {
            auto it = keep.find(k);
            if (it == keep.end()) return false;
            const Point64 q = g64(c);
            for (const auto &loops : it->second) {
                if (loops.empty() || PointInPolygon(q, loops[0]) == PointInPolygonResult::IsOutside) continue;
                bool hole = false;
                for (size_t h = 1; h < loops.size() && !hole; ++h) hole = PointInPolygon(q, loops[h]) == PointInPolygonResult::IsInside;
                if (!hole) return true;
            }
            return false;
        };
        CDT::Triangulation<double> cdt(CDT::VertexInsertionOrder::Auto, CDT::IntersectingConstraintEdges::TryResolve, 0.0);
        bool cdt_ok = false;
        std::string cdt_err;
        for (double tol : {0.0, 1e-12, 1e-9, 1e-7}) {
            try {
                cdt = CDT::Triangulation<double>(CDT::VertexInsertionOrder::Auto,
                                                 CDT::IntersectingConstraintEdges::TryResolve, tol);
                cdt.insertVertices(V);
                cdt.insertEdges(E);
                cdt.eraseSuperTriangle();
                cdt_ok = true;
                break;
            } catch (const std::exception &e) {
                cdt_err = e.what();
            }
        }
        if (!cdt_ok) {
            res.message = std::string("band triangulation: ") + cdt_err;
            return res;
        }
        TriangleLocator loc(m);
        std::vector<int> outv(cdt.vertices.size(), -1);
        auto out_index = [&](int i) {
            if (outv[i] >= 0) return outv[i];
            const int ov = i < (int)cdt_old.size() ? cdt_old[i] : -1;
            if (ov >= 0) {
                if (old_new[ov] < 0) { old_new[ov] = (int)out.point.size(); out.point.push_back(m.point[ov]); }
                outv[i] = old_new[ov];
            } else {
                outv[i] = (int)out.point.size();
                fresh_pts.insert(outv[i]);
                auto w = wall_cdt.find(i);
                if (w != wall_cdt.end()) wall_of[outv[i]] = w->second;
                out.point.push_back({cdt.vertices[i].x, cdt.vertices[i].y});
            }
            return outv[i];
        };
        for (const auto &ct : cdt.triangles) {
            const auto &a = cdt.vertices[ct.vertices[0]], &b = cdt.vertices[ct.vertices[1]], &c = cdt.vertices[ct.vertices[2]];
            const double ar = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
            if (ar == 0) continue;
            const Point cen{(a.x + b.x + c.x) / 3, (a.y + b.y + c.y) / 3};
            double bary[3];
            const int ot = loc.locate(cen, bary);
            if (ot < 0 || !band[ot]) continue;                         // outside the band
            {   // the locator returns the nearest triangle for a point outside the mesh (its
                // coordinates clipped): a triangle in the ambient between band triangles
                // took that triangle's material.  The centroid must lie inside it.
                const Triangle &o = m.triangle[ot];
                const Point &p0 = m.point[o.v[0]], &p1 = m.point[o.v[1]], &p2 = m.point[o.v[2]];
                const double a0 = orient(p0, p1, p2), sg = a0 > 0 ? 1.0 : -1.0, tol = 1e-9 * std::fabs(a0);
                if (sg * orient(p0, p1, cen) < -tol || sg * orient(p1, p2, cen) < -tol || sg * orient(p2, p0, cen) < -tol) continue;
            }
            const int k = m.material_of(ot);
            const bool etched = k != GAS && (material < 0 || k == material);
            const bool cut_here = etched && state[ot] == 2 && !kept_at(k, cen);
            if (cut_here && !relabel) continue;   // removed by the etch
            Triangle tr;
            tr.region = cut_here ? new_reg : m.triangle[ot].region;
            tr.v[0] = out_index((int)ct.vertices[0]); tr.v[1] = out_index((int)ct.vertices[1]); tr.v[2] = out_index((int)ct.vertices[2]);
            if (ar < 0) std::swap(tr.v[1], tr.v[2]);
            for (int j = 0; j < 3; ++j) tr.nb[j] = EXPOSED;
            out.triangle.push_back(tr);
        }
    }
    // new points closer than 1 A to an earlier point (an intersection the triangulation
    // inserted next to an existing vertex) merge into it; triangles that collapse go,
    // unreferenced points go.  A crossing on an interface stays on it (2026-12-24): it may
    // only merge along its own old edge, and a cutter vertex beside it merges into it.  Taken
    // in the order of creation the crossing went to the cutter vertex, the interface moved by
    // up to 1 A and an unetched material changed its area (1.3e-6 um2 of nitride at a LOCOS
    // mask edge: "polygon etch changed the area of an unetched material").
    {
        const double tol = 1e-4, cell = 1e-4;
        std::map<std::pair<int64_t, int64_t>, std::vector<int>> hash;
        auto ck = [&](const Point &p) { return std::make_pair((int64_t)std::floor(p.x / cell), (int64_t)std::floor(p.y / cell)); };
        std::vector<int> to(out.point.size());
        std::vector<int> order;
        for (int free = 0; free < 2; ++free)
            for (int i = 0; i < (int)out.point.size(); ++i)
                if ((i >= kept_points && fresh_pts.count(i) && !wall_of.count(i)) == (free == 1)) order.push_back(i);
        auto same_wall = [&](int j, uint64_t edge) {   // j: a crossing on that old edge, or one of its ends
            auto w = wall_of.find(j);
            if (w != wall_of.end()) return w->second == edge;
            return old_new[(int)(edge >> 32)] == j || old_new[(int)(edge & 0xffffffff)] == j;
        };
        for (int i : order) {
            to[i] = i;
            const Point &p = out.point[i];
            if (i >= kept_points && fresh_pts.count(i)) {   // only points the triangulation made
                const auto wi = wall_of.find(i);
                const auto c = ck(p);
                int best = -1; double bd = tol;
                for (int64_t dx = -1; dx <= 1; ++dx)
                    for (int64_t dy = -1; dy <= 1; ++dy) {
                        auto it = hash.find({c.first + dx, c.second + dy});
                        if (it == hash.end()) continue;
                        for (int j : it->second) {
                            if (wi != wall_of.end() && !same_wall(j, wi->second)) continue;
                            const double d = std::hypot(out.point[j].x - p.x, out.point[j].y - p.y);
                            if (d < bd) { bd = d; best = j; }
                        }
                    }
                if (best >= 0) { to[i] = best; continue; }
            }
            hash[ck(p)].push_back(i);
        }
        // a merge that would flatten or invert a triangle in SUPREM's float cm grid is undone
        for (int pass = 0; pass < 3; ++pass) {
            bool undo = false;
            for (const Triangle &t0 : out.triangle) {
                int w[3] = {to[t0.v[0]], to[t0.v[1]], to[t0.v[2]]};
                if (w[0] == w[1] || w[1] == w[2] || w[0] == w[2]) continue;
                const Point &a = out.point[w[0]], &b = out.point[w[1]], &c = out.point[w[2]];
                const float fa[2] = {suprem_float(a.x), suprem_float(a.y)};
                const float fb[2] = {suprem_float(b.x), suprem_float(b.y)};
                const float fc[2] = {suprem_float(c.x), suprem_float(c.y)};
                if ((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x) > 0 &&
                    orient2d_float_sign(fa, fb, fc) > 0) continue;
                for (int v : t0.v) if (to[v] != v) { to[v] = v; undo = true; }
            }
            if (!undo) break;
        }
        std::vector<Triangle> tris;
        for (Triangle t : out.triangle) {
            for (int &v : t.v) v = to[v];
            if (t.v[0] == t.v[1] || t.v[1] == t.v[2] || t.v[0] == t.v[2]) { ++res.merged; continue; }
            tris.push_back(t);
        }
        out.triangle = tris;
        std::vector<int> used(out.point.size(), -1);
        std::vector<Point> pts;
        for (Triangle &t : out.triangle)
            for (int &v : t.v) {
                if (used[v] < 0) { used[v] = (int)pts.size(); pts.push_back(out.point[v]); }
                v = used[v];
            }
        std::map<uint64_t, int> c2;
        for (auto &[key, code] : codes) {
            const int a = (int)(key >> 32), b = (int)(key & 0xffffffff);
            if (a < (int)used.size() && b < (int)used.size() && used[to[a]] >= 0 && used[to[b]] >= 0) c2[ekey(used[to[a]], used[to[b]])] = code;
        }
        codes = c2;
        out.point = pts;
    }
    // neighbours from shared faces; unshared faces take their code: a kept face's code,
    // else the old mesh's coded boundary at that place (domain sides, backside), else
    // ambient.  (Band faces on the domain sides defaulting to EXPOSED left isolated
    // surface edges that SUPREM's surface walk started from.)
    const BoundaryCode bc = boundary_codes_of(m);
    auto link = [&]() {
        std::unordered_map<uint64_t, std::pair<int, int>> face;
        for (int t = 0; t < (int)out.triangle.size(); ++t)
            for (int j = 0; j < 3; ++j) {
                const uint64_t key = ekey(out.triangle[t].v[(j + 1) % 3], out.triangle[t].v[(j + 2) % 3]);
                auto it = face.find(key);
                if (it == face.end()) { face[key] = {t, j}; out.triangle[t].nb[j] = -1; continue; }
                out.triangle[t].nb[j] = it->second.first;
                out.triangle[it->second.first].nb[it->second.second] = t;
                face.erase(it);
            }
        for (auto &[key, tf] : face) {
            auto c = codes.find(key);
            const Triangle &t = out.triangle[tf.first];
            out.triangle[tf.first].nb[tf.second] = c != codes.end() ? c->second
                : bc(out.point[t.v[(tf.second + 1) % 3]], out.point[t.v[(tf.second + 2) % 3]]);
        }
    };
    link();
    // ears: near-zero-area band triangles on the ambient (three consecutive points of a
    // gently curved surface) carry no material; they are shaved off and their inner
    // edges become surface (they flipped in SUPREM's float coordinates)
    for (int pass = 0; pass < 4; ++pass) {
        std::vector<Triangle> keep;
        int shaved = 0;
        for (int t = 0; t < (int)out.triangle.size(); ++t) {
            const Triangle &tr = out.triangle[t];
            const Point &a = out.point[tr.v[0]], &b = out.point[tr.v[1]], &c = out.point[tr.v[2]];
            const double ar = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
            double lmax = 0;
            for (int k = 0; k < 3; ++k) lmax = std::max(lmax, std::hypot(out.point[tr.v[(k + 1) % 3]].x - out.point[tr.v[k]].x, out.point[tr.v[(k + 1) % 3]].y - out.point[tr.v[k]].y));
            const bool flat = lmax > 0 && ar / lmax < 1e-6;   // altitude below 0.01 A (or flipped)
            bool ambient = false;
            for (int j = 0; j < 3; ++j) ambient |= tr.nb[j] == EXPOSED;
            const int k = out.region_material[tr.region];
            const bool etched = k != GAS && (material < 0 || k == material);
            if (t >= kept_tris && flat && ambient && etched) { ++shaved; continue; }
            keep.push_back(tr);
        }
        if (!shaved) break;
        res.merged += shaved;
        out.triangle = keep;
        link();
    }
    // repairs after stitching (2026-11-29): flat triangles and T-junctions, repeated
    // until neither changes anything (removing a flat triangle can open an edge that
    // then needs a T-junction split, and the reverse)
    for (int round = 0; round < 6; ++round) {
    const int merged_before = res.merged;
    // flat triangles anywhere (any material, 2026-11-29): three nearly collinear points
    // the band triangulation joined into a zero-area triangle instead of splitting an
    // edge (a T-junction).  Its middle vertex lies on its long edge; the triangle goes
    // and the neighbour across the long edge is split at the middle vertex, so every
    // material keeps its area and the mesh conforms.  (A spacer etch left one in the
    // oxide under the cut, slightly inverted: "triangles overlap", then SUPREM's cut
    // panicked.)  Without a neighbour the long edge is boundary and the triangle just goes.
    for (int pass = 0; pass < 8; ++pass) {
        std::vector<char> gone(out.triangle.size(), 0), touched(out.triangle.size(), 0);
        std::vector<Triangle> extra;
        int fixed = 0;
        for (int t = 0; t < (int)out.triangle.size(); ++t) {
            if (touched[t]) continue;
            const Triangle &tr = out.triangle[t];
            const Point &a = out.point[tr.v[0]], &b = out.point[tr.v[1]], &c = out.point[tr.v[2]];
            const double ar = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
            int j = 0; double lmax = -1;   // j: the middle vertex, opposite the long edge
            for (int k = 0; k < 3; ++k) {
                const Point &p = out.point[tr.v[(k + 1) % 3]], &q = out.point[tr.v[(k + 2) % 3]];
                const double l = std::hypot(q.x - p.x, q.y - p.y);
                if (l > lmax) { lmax = l; j = k; }
            }
            if (!(lmax > 0) || std::fabs(ar) / lmax >= 1e-6) continue;   // altitude >= 0.01 A
            const int n = tr.nb[j];
            const int va = tr.v[(j + 1) % 3], vb = tr.v[(j + 2) % 3], vm = tr.v[j];
            if (n >= 0) {
                if (touched[n] || gone[n]) continue;
                Triangle t1 = out.triangle[n], t2 = out.triangle[n];
                int ia = -1, ib = -1;
                for (int k = 0; k < 3; ++k) { if (t1.v[k] == va) ia = k; if (t1.v[k] == vb) ib = k; }
                if (ia < 0 || ib < 0) continue;
                t1.v[ib] = vm;   // (a, m, w)
                t2.v[ia] = vm;   // (m, b, w)
                auto pos = [&](const Triangle &q) {
                    const Point &p0 = out.point[q.v[0]], &p1 = out.point[q.v[1]], &p2 = out.point[q.v[2]];
                    return (p1.x - p0.x) * (p2.y - p0.y) - (p1.y - p0.y) * (p2.x - p0.x) > 0;
                };
                if (!pos(t1) || !pos(t2)) continue;
                gone[n] = 1; touched[n] = 1;
                extra.push_back(t1); extra.push_back(t2);
            }
            gone[t] = 1; touched[t] = 1;
            ++fixed;
        }
        if (!fixed) break;
        std::vector<Triangle> keep;
        for (int t = 0; t < (int)out.triangle.size(); ++t) if (!gone[t]) keep.push_back(out.triangle[t]);
        for (const Triangle &t : extra) keep.push_back(t);
        out.triangle = keep;
        res.merged += fixed;
        link();
    }
    // T-junctions anywhere (2026-11-29): a vertex of one unshared edge lying on another
    // unshared edge (within 0.1 A, strictly inside) splits that edge's triangle there, so
    // the two sides share the edge.  A spacer etch left a thin nitride wedge whose vertex
    // sat on the oxide's edge: "triangles overlap or touch at boundary".  Domain-side
    // edges qualify too (a band vertex on an old side edge).
    for (int pass = 0; pass < 6; ++pass) {
        std::unordered_map<uint64_t, std::pair<int, int>> open;   // unshared edge -> (triangle, j)
        std::vector<int> cand;
        {
            std::vector<char> seen(out.point.size(), 0);
            for (int t = 0; t < (int)out.triangle.size(); ++t)
                for (int j = 0; j < 3; ++j) {
                    if (out.triangle[t].nb[j] >= 0) continue;
                    const int a = out.triangle[t].v[(j + 1) % 3], b = out.triangle[t].v[(j + 2) % 3];
                    open[ekey(a, b)] = {t, j};
                    for (int v : {a, b}) if (!seen[v]) { seen[v] = 1; cand.push_back(v); }
                }
        }
        const double cs = 5e-3;
        std::unordered_map<uint64_t, std::vector<int>> cell;
        auto ckey = [&](int64_t ix, int64_t iy) { return ((uint64_t)(uint32_t)ix << 32) ^ (uint64_t)(uint32_t)iy; };
        for (int v : cand) cell[ckey((int64_t)std::floor(out.point[v].x / cs), (int64_t)std::floor(out.point[v].y / cs))].push_back(v);
        std::vector<char> changed(out.triangle.size(), 0);
        std::vector<Triangle> extra;
        int splits = 0;
        for (auto &[key, tj] : open) {
            const int t = tj.first, j = tj.second;
            if (changed[t]) continue;
            Triangle &tr = out.triangle[t];
            const int a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3], c = tr.v[j];
            const Point &A = out.point[a], &B = out.point[b];
            const double L2 = (B.x - A.x) * (B.x - A.x) + (B.y - A.y) * (B.y - A.y);
            if (L2 <= 0) continue;
            const double L = std::sqrt(L2);
            std::vector<std::pair<double, int>> on;
            const double pad = 1e-6;   // (2026-12-02) cells padded by the on-edge tolerance
            const int64_t x0 = (int64_t)std::floor((std::min(A.x, B.x) - pad) / cs), x1 = (int64_t)std::floor((std::max(A.x, B.x) + pad) / cs);
            const int64_t y0 = (int64_t)std::floor((std::min(A.y, B.y) - pad) / cs), y1 = (int64_t)std::floor((std::max(A.y, B.y) + pad) / cs);
            for (int64_t ix = x0; ix <= x1; ++ix)
                for (int64_t iy = y0; iy <= y1; ++iy) {
                    auto it = cell.find(ckey(ix, iy));
                    if (it == cell.end()) continue;
                    for (int q : it->second) {
                        if (q == a || q == b || q == c) continue;
                        const Point &P = out.point[q];
                        const double tq = ((P.x - A.x) * (B.x - A.x) + (P.y - A.y) * (B.y - A.y)) / L2;
                        const double dist = std::fabs((P.x - A.x) * (B.y - A.y) - (P.y - A.y) * (B.x - A.x)) / L;
                        if (tq * L > 1e-5 && (1 - tq) * L > 1e-5 && dist < 1e-5) on.push_back({tq, q});
                    }
                }
            if (on.empty()) continue;
            std::sort(on.begin(), on.end());
            std::vector<int> chain{a};
            for (auto &e : on) if (e.second != chain.back()) chain.push_back(e.second);
            chain.push_back(b);
            // (a, b, c) is counter-clockwise: every fan triangle must stay positive in float cm
            auto pos = [&](int p0, int p1, int p2) {
                const Point &u = out.point[p0], &v = out.point[p1], &w = out.point[p2];
                if ((v.x - u.x) * (w.y - u.y) - (v.y - u.y) * (w.x - u.x) <= 0) return false;
                const float fu[2] = {suprem_float(u.x), suprem_float(u.y)};
                const float fv[2] = {suprem_float(v.x), suprem_float(v.y)};
                const float fw[2] = {suprem_float(w.x), suprem_float(w.y)};
                return orient2d_float_sign(fu, fv, fw) > 0;
            };
            bool okfan = true;
            for (size_t k = 0; k + 1 < chain.size(); ++k) okfan &= pos(chain[k], chain[k + 1], c);
            if (!okfan) continue;
            const Triangle base_t = tr;
            int ia = (j + 1) % 3, ib = (j + 2) % 3;
            for (size_t k = 0; k + 1 < chain.size(); ++k) {
                Triangle nt = base_t;
                nt.v[ia] = chain[k]; nt.v[ib] = chain[k + 1]; nt.v[j] = c;
                if (k == 0) tr = nt; else extra.push_back(nt);
            }
            changed[t] = 1;
            ++splits;
        }
        if (!splits) break;
        for (const Triangle &t : extra) out.triangle.push_back(t);
        res.merged += splits;
        link();
    }
    if (res.merged == merged_before) break;
    }
    {   // points no triangle uses any more (shaved ear apexes) go
        std::vector<int> used(out.point.size(), -1);
        std::vector<Point> pts;
        for (Triangle &t : out.triangle)
            for (int &v : t.v) {
                if (used[v] < 0) { used[v] = (int)pts.size(); pts.push_back(out.point[v]); }
                v = used[v];
            }
        out.point = pts;
    }
    // Always merge touching same-material regions (e.g. deposited oxide on gate/LOCOS
    // oxide) before splitting disconnected components; otherwise a grazing dry etch along
    // an internal same-material seam splits seam slivers into > MAXREG tiny regions.
    merge_same_material_regions(out);
    res.split_regions += split_region_components(out);
    // Drop disconnected sub-resolution etched-material dust crumbs left by a grazing cut.
    {
        const int nr = (int)out.region_material.size();
        std::vector<double> rarea(nr, 0.0);
        for (const Triangle &t : out.triangle) {
            const Point &a = out.point[t.v[0]], &b = out.point[t.v[1]], &c = out.point[t.v[2]];
            rarea[t.region] += 0.5 * std::fabs((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x));
        }
        std::vector<char> drop_reg(nr, 0);
        int dropped_regs = 0;
        for (int r = 0; r < nr; ++r) {
            const int k = out.region_material[r];
            if (k != GAS && (material < 0 || k == material) && rarea[r] < min_area) {
                drop_reg[r] = 1;
                ++dropped_regs;
            }
        }
        if (dropped_regs > 0) {
            std::vector<int> rmap(nr, -1);
            std::vector<int> new_rmat;
            for (int r = 0; r < nr; ++r)
                if (!drop_reg[r]) { rmap[r] = (int)new_rmat.size(); new_rmat.push_back(out.region_material[r]); }
            std::vector<Triangle> keep_t;
            keep_t.reserve(out.triangle.size());
            for (Triangle t : out.triangle) {
                if (drop_reg[t.region]) continue;
                t.region = rmap[t.region];
                keep_t.push_back(t);
            }
            out.triangle = std::move(keep_t);
            out.region_material = std::move(new_rmat);
            std::vector<int> used(out.point.size(), -1);
            std::vector<Point> pts;
            for (Triangle &t : out.triangle)
                for (int &v : t.v) {
                    if (used[v] < 0) { used[v] = (int)pts.size(); pts.push_back(out.point[v]); }
                    v = used[v];
                }
            out.point = std::move(pts);
            link();
            res.crumbs += dropped_regs;
        }
    }
    // nodes: one per (point, material) of the incident triangles, values by transfer
    {
        std::set<std::pair<int, int>> pm;
        for (const Triangle &t : out.triangle)
            for (int v : t.v) pm.insert({v, out.region_material[t.region]});
        // gas nodes on exposed points (SUPREM keeps a GAS node at exposed surface points)
        for (const Triangle &t : out.triangle)
            for (int j = 0; j < 3; ++j)
                if (t.nb[j] == EXPOSED || t.nb[j] == BACKSIDE) { pm.insert({t.v[(j + 1) % 3], GAS}); pm.insert({t.v[(j + 2) % 3], GAS}); }
        for (auto &[p, k] : pm) {
            Node n; n.point = p; n.material = k; n.value.assign(m.species.size(), 0.0);
            out.node.push_back(n);
        }
        out.rebuild_index();
    }
    TransferReport tr;
    // no inventory restoration of the etched material: it takes its dopant with it (restoring
    // to the pre-etch inventory put the removed oxide's phosphorus back into the rest).
    // (2026-12-02, audit C7) the unetched materials keep their area exactly (finish_etch checks
    // it) but their band triangles were re-triangulated: their inventories are restored
    // (they were left with the interpolation error).  A relabel's target material grows: not
    // restored either; an etch of every material (material < 0) restores nothing.
    std::vector<int> no_restore{GAS, material};
    if (relabel) no_restore.push_back(opt.relabel_to);
    transfer_fields(m, out, tr, material >= 0, solver_p1_lumping(), Restore::WEIGHTED, &no_restore);
    res.inventory_error = tr.max_rel_final;
    if (relabel) {
        // the converted material's dopant goes with it: a node of the new material inside
        // an old triangle of the converted material takes the old field there
        std::set<int> from;
        for (int t = 0; t < nt; ++t) if (state[t] != 0) { const int k = m.material_of(t); if (k != GAS && (material < 0 || k == material)) from.insert(k); }
        // (2026-12-02, audit C7) only nodes the conversion created: a node of the new material at a
        // point that already carried that material (the old TiSi2 / Si interface, which lies on old
        // silicon triangles) keeps its own value instead of being overwritten with silicon's
        std::set<std::pair<double, double>> had_to;
        for (const Node &on : m.node)
            if (on.material == opt.relabel_to) had_to.insert({m.point[on.point].x, m.point[on.point].y});
        for (int k : from) {
            TriangleLocator lk(m, k);
            for (Node &n : out.node) {
                if (n.material != opt.relabel_to) continue;
                const Point &p = out.point[n.point];
                if (had_to.count({p.x, p.y})) continue;
                double bary[3];
                const int ot = lk.locate(p, bary);
                if (ot < 0 || m.material_of(ot) != k) continue;
                const Triangle &o = m.triangle[ot];
                const Point &p0 = m.point[o.v[0]], &p1 = m.point[o.v[1]], &p2 = m.point[o.v[2]];
                const double a = (p1.x - p0.x) * (p2.y - p0.y) - (p1.y - p0.y) * (p2.x - p0.x);
                const double tol = 1e-9 * std::fabs(a);
                auto orr = [](const Point &u, const Point &v, const Point &w) { return (v.x - u.x) * (w.y - u.y) - (v.y - u.y) * (w.x - u.x); };
                const double sg = a > 0 ? 1 : -1;
                if (sg * orr(p0, p1, p) < -tol || sg * orr(p1, p2, p) < -tol || sg * orr(p2, p0, p) < -tol) continue;
                int on[3];
                for (int j = 0; j < 3; ++j) on[j] = m.node_at(o.v[j], k);
                if (on[0] < 0 || on[1] < 0 || on[2] < 0) continue;
                for (size_t sl = 0; sl < n.value.size(); ++sl) {
                    // dopants only (SUPREM numbers: As 2, P 3, Sb 4, B 5, Au 13, Cs 18, the
                    // active parts 20-23, 25, and the extended dopants from 31).  Point
                    // defects, potential, carriers, velocities and stresses belong to the
                    // material: a converted silicon node kept silicon's vacancies, 1e12
                    // times TiSi2's equilibrium, and the arsenic diffusivity there (scaled
                    // by V/V*) went up by as much: the next anneal's step fell to 1e-16 s.
                    const int sp = sl < m.species.size() ? m.species[sl] : -1;
                    const bool dopant = (sp >= 2 && sp <= 5) || sp == 13 || sp == 18 || (sp >= 20 && sp <= 23) || sp == 25 || sp >= 31;
                    if (!dopant) continue;
                    n.value[sl] = bary[0] * m.node[on[0]].value[sl] + bary[1] * m.node[on[1]].value[sl] + bary[2] * m.node[on[2]].value[sl];
                }
            }
        }
    }
    res.points_kept = kept_points;
    res.triangles_kept = kept_tris;
    res.band_triangles_in = 0;
    for (int t = 0; t < nt; ++t) res.band_triangles_in += band[t];
    res.band_triangles_out = (int)out.triangle.size() - kept_tris;
    res.mesh = std::move(out);
    res.ok = true;
    res.changed = true;
    return res;
}

EtchResult polygon_etch(const Mesh &m, const std::vector<Point> &cutter, int material, const EtchOptions &opt)
{
    Path64 C;
    for (const Point &p : cutter) C.push_back(g64(p));
    if (C.size() < 3 || Area(C) == 0) { EtchResult r; r.message = "degenerate cutter"; return r; }
    return polygon_etch_paths(m, Paths64{C}, material, opt);
}

// Isotropic (wet) etch (2026-11-29): the material is removed within the etch depth of its
// exposed surface, i.e. the cutter is the union of the round-ended bands of half-width
// `thick` around every exposed edge of that material.  The front advances only from where
// the etchant touches the material: under a mask edge it undercuts by the depth, a corner
// rounds with that radius, and a material buried under another one is not reached.  The
// etch itself is the exact polygon etch above (unetched materials untouched).
EtchResult isotropic_etch(const Mesh &m, int material, double thick_um, const EtchOptions &opt)
{
    EtchResult res;
    if (!(thick_um > 0)) { res.message = "isotropic etch: thickness must be positive"; return res; }
    Paths64 segs;
    for (const Triangle &t : m.triangle) {
        const int k = m.region_material[t.region];
        if (k == GAS || (material >= 0 && k != material)) continue;
        for (int j = 0; j < 3; ++j)
            if (t.nb[j] == EXPOSED)
                segs.push_back(Path64{g64(m.point[t.v[(j + 1) % 3]]), g64(m.point[t.v[(j + 2) % 3]])});
    }
    if (segs.empty()) { res.ok = true; res.changed = false; res.message = "no exposed surface of the material"; return res; }
    // round joins and ends at a quarter of the resolution
    Paths64 cut = InflatePaths(segs, thick_um * S, JoinType::Round, EndType::Round, 2.0, 0.25 * opt.resolution_um * S);
    if (cut.empty()) { res.ok = true; res.changed = false; res.message = "empty etch region"; return res; }
    if (material >= 0) {
        // (2026-12-02, audit C8) the etch reaches the material only from its exposed surface: a
        // piece of (cut and material) not connected to an exposed edge lies behind another
        // material (a thin etch-stop mask the Euclidean disc reached through) and is not etched.
        // (Within a connected piece the distance is still Euclidean, not geodesic.)
        Paths64 mat;
        for (const Shape &sh : mesh_shapes_union(m))
            if (sh.material == material)
                for (const auto &l : sh.loops) {
                    Path64 q;
                    for (const Point &p : l) q.push_back(g64(p));
                    mat.push_back(q);
                }
        PolyTree64 tree;
        Clipper64 cl;
        cl.AddSubject(cut);
        cl.AddClip(mat);
        cl.Execute(ClipType::Intersection, FillRule::NonZero, tree);
        const double eps = std::max(4.0, 0.1 * opt.resolution_um * S);
        const Paths64 touch = InflatePaths(segs, eps, JoinType::Round, EndType::Round);
        Paths64 drop;
        std::vector<const PolyPath64 *> stack;
        for (size_t i = 0; i < tree.Count(); ++i) stack.push_back(tree.Child(i));
        while (!stack.empty()) {
            const PolyPath64 *o = stack.back(); stack.pop_back();
            Paths64 piece{o->Polygon()};
            for (size_t j = 0; j < o->Count(); ++j) {
                const PolyPath64 *h = o->Child(j);
                piece.push_back(h->Polygon());
                for (size_t c = 0; c < h->Count(); ++c) stack.push_back(h->Child(c));
            }
            if (Intersect(piece, touch, FillRule::NonZero).empty()) drop.insert(drop.end(), piece.begin(), piece.end());
        }
        if (!drop.empty()) {
            cut = Difference(cut, InflatePaths(drop, eps, JoinType::Round, EndType::Polygon), FillRule::NonZero);
            if (cut.empty()) { res.ok = true; res.changed = false; res.message = "no etch region reachable from the surface"; return res; }
        }
    }
    return polygon_etch_paths(m, cut, material, opt);
}

// Material near an interface (2026-11-29): `from` within d of its edges shared with `near`
// (GAS: its exposed edges) becomes `to`, through the exact relabelling etch.
EtchResult relabel_near(const Mesh &m, int from, int near, double d_um, int to, const EtchOptions &opt0)
{
    EtchResult res;
    if (!(d_um > 0)) { res.ok = true; res.changed = false; res.message = "zero depth"; return res; }
    Paths64 segs;
    for (const Triangle &t : m.triangle) {
        if (m.region_material[t.region] != from) continue;
        for (int j = 0; j < 3; ++j) {
            const int n = t.nb[j];
            const bool hit = near == GAS ? n == EXPOSED : (n >= 0 && m.material_of(n) == near);
            if (hit) segs.push_back(Path64{g64(m.point[t.v[(j + 1) % 3]]), g64(m.point[t.v[(j + 2) % 3]])});
        }
    }
    if (segs.empty()) { res.ok = true; res.changed = false; res.message = "no interface"; return res; }
    EtchOptions opt = opt0;
    opt.relabel_to = to;
    const Paths64 cut = InflatePaths(segs, d_um * S, JoinType::Round, EndType::Round, 2.0, 0.25 * opt.resolution_um * S);
    if (cut.empty()) { res.ok = true; res.changed = false; res.message = "empty region"; return res; }
    return polygon_etch_paths(m, cut, from, opt);
}

// Total length of the edges between materials a and b (b = GAS: a's exposed edges), um.
double interface_length(const Mesh &m, int a, int b)
{
    double L = 0;
    for (const Triangle &t : m.triangle) {
        if (m.region_material[t.region] != a) continue;
        for (int j = 0; j < 3; ++j) {
            const int n = t.nb[j];
            if (b == GAS ? n == EXPOSED : (n >= 0 && m.material_of(n) == b)) {
                const Point &p = m.point[t.v[(j + 1) % 3]], &q = m.point[t.v[(j + 2) % 3]];
                L += std::hypot(q.x - p.x, q.y - p.y);
            }
        }
    }
    return L;
}

// Polygon deposit (2026-11-28): coat = (structure grown by the thickness, round joins,
// clipped to the domain width) minus the structure; triangulated like an etch band and
// stitched onto the unchanged mesh.  The film's nodes start at zero (the caller sets a
// deposit concentration); interpolating them from the old mesh put substrate dopant into
// new films (a spacer oxide deposit added 1.3e14 P/cm2).  Returns the film's first region.
EtchResult polygon_deposit(const Mesh &m, int material, double thick_um, double space_um, int layers)
{
    EtchResult res;
    if (!(thick_um > 0)) { res.message = "no thickness"; return res; }
    double xmin = 1e300, xmax = -1e300, ymin = 1e300, ymax = -1e300;
    for (const Point &p : m.point) { xmin = std::min(xmin, p.x); xmax = std::max(xmax, p.x); ymin = std::min(ymin, p.y); ymax = std::max(ymax, p.y); }
    Paths64 occ;
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        if (m.material_of(t) == GAS) continue;
        const Triangle &tr = m.triangle[t];
        Path64 p{g64(m.point[tr.v[0]]), g64(m.point[tr.v[1]]), g64(m.point[tr.v[2]])};
        if (Area(p) < 0) std::reverse(p.begin(), p.end());
        if (Area(p) != 0) occ.push_back(p);
    }
    std::map<int, Paths64> dummy;
    occ = boolop(ClipType::Union, occ, {});
    // extend the structure below its bottom so the growth only acts upwards and sideways
    Path64 below{Point64(g64({xmin - 10 * thick_um, ymax})), Point64(g64({xmax + 10 * thick_um, ymax})),
                 Point64(g64({xmax + 10 * thick_um, ymax + 10 * thick_um})), Point64(g64({xmin - 10 * thick_um, ymax + 10 * thick_um}))};
    Paths64 base = boolop(ClipType::Union, occ, Paths64{below});
    const double arc = std::min(space_um * space_um / (8 * thick_um), 0.1 * thick_um) * S;
    Paths64 grown = InflatePaths(base, thick_um * S, JoinType::Round, EndType::Polygon, 2.0, std::max(arc, 1.0));
    Path64 window{g64({xmin, ymin - 2 * thick_um - 1}), g64({xmax, ymin - 2 * thick_um - 1}), g64({xmax, ymax}), g64({xmin, ymax})};
    Paths64 free_space = boolop(ClipType::Difference, Paths64{window}, base);
    Paths64 coat = boolop(ClipType::Intersection, grown, free_space);
    // pinches (a film closing over a narrow window touches itself at a point, which
    // SUPREM's regions cannot represent): grow by half the resolution and clip back to
    // the free space, so touching parts overlap
    {   // only where the coat touches itself: a vertex repeated anywhere in its loops
        // (a void closing over a narrow gap touches the outer boundary at one point)
        bool touch = false;
        std::set<std::pair<int64_t, int64_t>> seen;
        for (const Path64 &p : coat) {
            for (const Point64 &q : p) if (!seen.insert({q.x, q.y}).second) { touch = true; break; }
            if (touch) break;
        }
        // a void touching the coat at a point (a film closing over a narrow gap): closing by
        // the resolution (grow, shrink) fills sub-resolution keyholes; clipped to the free
        // space so the inner boundary stays the structure's surface
        if (touch) {
            const double r = kResolutionUm * S;
            coat = boolop(ClipType::Intersection,
                          InflatePaths(InflatePaths(coat, r, JoinType::Round, EndType::Polygon), -r, JoinType::Round, EndType::Polygon), free_space);
        }
        res.cleaned = touch;
    }
    std::vector<Shape> shapes;
    const double min_area = kResolutionUm * kResolutionUm;
    {
        PolyTree64 tree;
        Clipper64 cl;
        cl.PreserveCollinear(true);
        cl.AddSubject(coat);
        cl.Execute(ClipType::Union, FillRule::NonZero, tree);
        std::vector<const PolyPath64 *> stack;
        for (size_t i = 0; i < tree.Count(); ++i) stack.push_back(tree.Child(i));
        while (!stack.empty()) {
            const PolyPath64 *o = stack.back(); stack.pop_back();
            Shape sh; sh.material = material;
            std::vector<Point> outer;
            for (const Point64 &q : o->Polygon()) outer.push_back(gf(q));
            for (size_t j = 0; j < o->Count(); ++j) {
                const PolyPath64 *h = o->Child(j);
                std::vector<Point> hole;
                for (const Point64 &q : h->Polygon()) hole.push_back(gf(q));
                sh.loops.push_back(hole);
                for (size_t c = 0; c < h->Count(); ++c) stack.push_back(h->Child(c));
            }
            if (std::fabs(Area(o->Polygon())) / (S * S) < min_area) { ++res.crumbs; continue; }
            sh.loops.insert(sh.loops.begin(), outer);
            shapes.push_back(sh);
        }
    }
    if (shapes.empty()) { res.message = "empty coat"; return res; }
    std::map<std::pair<int64_t, int64_t>, Point> exact;
    for (const Point &p : m.point) { const Point64 q = g64(p); exact[{q.x, q.y}] = p; }
    // the coat's inner boundary is the exposed surface: an old point that is not on it
    // (an interior point that grid rounding put on the surface line, beside a sliver lying
    // along the surface) is not a coat vertex - else a coat edge shares an old interior edge
    {
        std::set<std::pair<int64_t, int64_t>> surface;
        for (const Triangle &t : m.triangle)
            for (int j = 0; j < 3; ++j)
                if (t.nb[j] == EXPOSED)
                    for (int v : {t.v[(j + 1) % 3], t.v[(j + 2) % 3]}) { const Point64 q = g64(m.point[v]); surface.insert({q.x, q.y}); }
        for (Shape &sh : shapes)
            for (auto &loop : sh.loops) {
                std::vector<Point> kept;
                for (const Point &p : loop) {
                    const Point64 q = g64(p);
                    if (exact.count({q.x, q.y}) && !surface.count({q.x, q.y})) { ++res.merged; continue; }
                    kept.push_back(p);
                }
                loop = kept;
            }
    }
    // outline vertices that are not old points and lie within 0.1 A of the line through their
    // neighbours (offset-curve chords, closing debris, near-duplicates) go: they made zero-area
    // ears at the film surface ("border touches itself") and float-flat triangles (audit R1)
    {
        const double eps = 1e-5;
        for (Shape &sh : shapes)
            for (auto &loop : sh.loops)
                for (bool again = true; again && loop.size() > 3;) {
                    again = false;
                    for (size_t i = 0; i < loop.size() && loop.size() > 3; ++i) {
                        const Point &v = loop[i];
                        const Point64 q = g64(v);
                        if (exact.count({q.x, q.y})) continue;
                        const Point &a = loop[(i + loop.size() - 1) % loop.size()], &b = loop[(i + 1) % loop.size()];
                        const double L = std::hypot(b.x - a.x, b.y - a.y);
                        const double dev = L > 0 ? std::fabs((v.x - a.x) * (b.y - a.y) - (v.y - a.y) * (b.x - a.x)) / L : std::hypot(v.x - a.x, v.y - a.y);
                        const double near = std::min(std::hypot(v.x - a.x, v.y - a.y), std::hypot(v.x - b.x, v.y - b.y));
                        // collinear and between its neighbours, or a near-duplicate
                        const double t = L > 0 ? ((v.x - a.x) * (b.x - a.x) + (v.y - a.y) * (b.y - a.y)) / (L * L) : 0;
                        if ((dev < eps && t > 0 && t < 1) || near < eps) { loop.erase(loop.begin() + (long)i); again = true; ++res.cleaned; --i; }
                    }
                }
    }
    if (const char *dbg = std::getenv("SUPREM4_DEP_DEBUG")) {
        double x0, x1, y0, y1;
        if (std::sscanf(dbg, "%lf %lf %lf %lf", &x0, &x1, &y0, &y1) == 4)
            for (size_t si = 0; si < shapes.size(); ++si)
                for (size_t li = 0; li < shapes[si].loops.size(); ++li) {
                    const auto &loop = shapes[si].loops[li];
                    for (size_t i = 0; i < loop.size(); ++i)
                        if (loop[i].x >= x0 && loop[i].x <= x1 && loop[i].y >= y0 && loop[i].y <= y1) {
                            const Point64 q = g64(loop[i]);
                            std::fprintf(stderr, "[dep-debug] shape %zu loop %zu i %zu/%zu (%.7f, %.7f)%s\n", si, li, i, loop.size(), loop[i].x, loop[i].y,
                                         exact.count({q.x, q.y}) ? " old" : "");
                        }
                }
    }
    // Subdivide reflecting side-wall edges of the coat (x == xmin or x == xmax) at
    // thick_um / divisions on narrow columns (thick_um > 0.5 * width) where interior
    // point placement is blocked by wall clearance, so thick epitaxial films get the
    // requested vertical layers instead of 2 giant triangles that smear substrate dopants
    // across the entire film when same-material regions merge.
    // (2026-12-09) every film, not only narrow columns: the extruded layers end on the walls
    if (layers > 1) {
        const double step = thick_um / std::max(1, layers);
        const double xtol = 1e-5;
        for (Shape &sh : shapes) {
            for (auto &loop : sh.loops) {
                std::vector<Point> sub;
                sub.reserve(loop.size() + 2 * (size_t)layers);
                for (size_t i = 0; i < loop.size(); ++i) {
                    const Point &a = loop[i], &b = loop[(i + 1) % loop.size()];
                    sub.push_back(a);
                    const bool on_left  = std::fabs(a.x - xmin) < xtol && std::fabs(b.x - xmin) < xtol;
                    const bool on_right = std::fabs(a.x - xmax) < xtol && std::fabs(b.x - xmax) < xtol;
                    const double len = std::fabs(b.y - a.y);
                    if ((on_left || on_right) && len > 1.5 * step) {
                        const int n = std::max(2, (int)std::round(len / step));
                        for (int k = 1; k < n; ++k) {
                            const double f = (double)k / (double)n;
                            sub.push_back(Point{a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f});
                        }
                    }
                }
                loop = std::move(sub);
            }
        }
    }
    // interior points (2026-12-09): the film is extruded from the surface it covers.  Every
    // old surface node of the coat's outline gets a column of points along its normal, one per
    // layer (thickness / divisions apart), and the top outline is split at the column heads.
    // The film's lateral size is then the substrate's and its layers are the deck's divisions;
    // no point lies inside the diametral circle of a substrate surface edge, so the conforming
    // pass splits nothing below.  The isotropic graded cloud used before (points at
    // min(step, space) everywhere) put 12.5 nm points along a 25 nm film over a 60 um mesa:
    // 20-100k film triangles, and their encroachment split the substrate surface by 9.5k points.
    std::vector<Point> interior;
    {
        const int L = std::max(1, layers);
        const double step = thick_um / L;
        std::set<std::pair<int64_t, int64_t>> surface;
        // exposed edges where no extra column feet may go: semiconductor surfaces (columns
        // of the silicon grid) and flat/thin-film triangles (altitude < 0.5 * edge length,
        // e.g. 50 nm gate oxide over 2 um silicon columns) where splitting the long edge
        // places vertices right above the opposite interface and cascades encroachment.
        std::set<std::pair<std::pair<int64_t, int64_t>, std::pair<int64_t, int64_t>>> no_split_edge;
        for (const Triangle &t : m.triangle)
            for (int j2 = 0; j2 < 3; ++j2)
                if (t.nb[j2] == EXPOSED) {
                    const Point &pa = m.point[t.v[(j2 + 1) % 3]], &pb = m.point[t.v[(j2 + 2) % 3]], &pc = m.point[t.v[j2]];
                    const Point64 a = g64(pa), b = g64(pb);
                    surface.insert({a.x, a.y});
                    surface.insert({b.x, b.y});
                    const int mat = t.region >= 0 && t.region < (int)m.region_material.size() ? m.region_material[t.region] : -1;
                    const double elen = std::hypot(pb.x - pa.x, pb.y - pa.y);
                    const double area2 = std::fabs((pb.x - pa.x) * (pc.y - pa.y) - (pb.y - pa.y) * (pc.x - pa.x));
                    const double alt = elen > 0 ? area2 / elen : 0.0;
                    if (mat == SI || mat == POLY || (elen > 0 && alt < 0.5 * elen)) {
                        no_split_edge.insert({{a.x, a.y}, {b.x, b.y}});
                        no_split_edge.insert({{b.x, b.y}, {a.x, a.y}});
                    }
                }
        auto no_split = [&](const Point &a, const Point &b) {
            const Point64 qa = g64(a), qb = g64(b);
            return no_split_edge.count({{qa.x, qa.y}, {qb.x, qb.y}}) > 0;
        };
        auto is_surface = [&](const Point &p) { const Point64 q = g64(p); return exact.count({q.x, q.y}) && surface.count({q.x, q.y}); };
        auto inside = [&](const Point &p) {   // inside an outer loop and outside its holes, per shape
            const Point64 q = g64(p);
            for (const Shape &sh : shapes) {
                if (sh.loops.empty()) continue;
                Path64 o; for (const Point &v : sh.loops[0]) o.push_back(g64(v));
                if (PointInPolygon(q, o) != PointInPolygonResult::IsInside) continue;
                bool hole = false;
                for (size_t h = 1; h < sh.loops.size() && !hole; ++h) { Path64 hp; for (const Point &v : sh.loops[h]) hp.push_back(g64(v)); hole = PointInPolygon(q, hp) != PointInPolygonResult::IsOutside; }
                if (!hole) return true;
            }
            return false;
        };
        std::vector<std::pair<Point, Point>> segs;
        for (const Shape &sh : shapes)
            for (const auto &loop : sh.loops)
                for (size_t k = 0; k < loop.size(); ++k) segs.push_back({loop[k], loop[(k + 1) % loop.size()]});
        auto outline_dist = [&](const Point &p) {
            double d = 1e300;
            for (const auto &sg : segs) {
                const double vx = sg.second.x - sg.first.x, vy = sg.second.y - sg.first.y, l2 = vx * vx + vy * vy;
                double t = l2 > 0 ? ((p.x - sg.first.x) * vx + (p.y - sg.first.y) * vy) / l2 : 0;
                t = std::clamp(t, 0.0, 1.0);
                d = std::min(d, std::hypot(p.x - sg.first.x - t * vx, p.y - sg.first.y - t * vy));
            }
            return d;
        };
        // accepted points on a hash: a candidate closer than 0.7 of its own spacing to one is dropped
        const double ac = std::max(0.7 * step, 1e-4);
        std::map<std::pair<int64_t, int64_t>, std::vector<int>> acc;
        auto too_close = [&](const Point &p, double r) {
            const int64_t kx = (int64_t)std::floor(p.x / ac), ky = (int64_t)std::floor(p.y / ac);
            const int64_t reach = std::max<int64_t>(1, (int64_t)std::ceil(r / ac));
            for (int64_t dx = -reach; dx <= reach; ++dx)
                for (int64_t dy = -reach; dy <= reach; ++dy) {
                    auto it = acc.find({kx + dx, ky + dy});
                    if (it == acc.end()) continue;
                    for (int q : it->second) if (std::hypot(interior[q].x - p.x, interior[q].y - p.y) < r) return true;
                }
            return false;
        };
        struct Head { Point p; double r; };
        std::vector<Head> heads;   // column tops (on the film surface), for splitting the top outline
        // Oxide-like films (the viscous-flow materials) keep every angle above the update's
        // flow_min_angle (15 deg): columns at most 3 layer steps apart (>= 18 deg), the extra
        // columns rising from feet inserted into the surface edges; other films follow the
        // substrate's spacing.
        const bool flow_film = material == SIO2 || material == SINI || material == OXNI;
        const double max_col = flow_film ? 3.0 * step : 1e300;
        struct Column { Point p; double nx, ny, cs; int reach; };   // reach: its highest layer
        std::vector<Column> columns;
        auto column = [&](const Point &p, double nx, double ny, double cs) {
            const double probe = 0.25 * std::min(step, cs);
            if (!inside(Point{p.x + probe * nx, p.y + probe * ny})) { nx = -nx; ny = -ny; }
            if (!inside(Point{p.x + probe * nx, p.y + probe * ny})) return;
            columns.push_back({p, nx, ny, cs, 0});
        };
        for (Shape &sh : shapes)
            for (auto &loop : sh.loops) {
                const size_t n = loop.size();
                std::vector<Point> with_feet;
                for (size_t k = 0; k < n; ++k) {
                    const Point p = loop[k];
                    with_feet.push_back(p);
                    if (!is_surface(p)) continue;
                    const Point &a = loop[(k + n - 1) % n], &b = loop[(k + 1) % n];
                    const bool sa = is_surface(a), sb = is_surface(b);
                    // column spacing: the distance to the surface neighbours along the outline
                    double cs = 1e300;
                    if (sa) cs = std::min(cs, std::hypot(p.x - a.x, p.y - a.y));
                    if (sb) cs = std::min(cs, std::hypot(p.x - b.x, p.y - b.y));
                    if (!(cs < 1e299)) continue;
                    // normal of the surface at p (bisector of its surface edges)
                    double tx = 0, ty = 0;
                    if (sa) { const double l = std::hypot(p.x - a.x, p.y - a.y); tx += (p.x - a.x) / l; ty += (p.y - a.y) / l; }
                    if (sb) { const double l = std::hypot(b.x - p.x, b.y - p.y); tx += (b.x - p.x) / l; ty += (b.y - p.y) / l; }
                    const double tl = std::hypot(tx, ty);
                    if (!(tl > 1e-9)) continue;
                    column(p, -ty / tl, tx / tl, std::min(cs, max_col));
                    // extra columns along a long surface edge p -> b, their feet inserted into it;
                    // never into a semiconductor surface or a flat/thin-film surface (2026-12-10/11):
                    // splitting a long edge over silicon or a thin oxide over silicon fans through
                    // the silicon columns below; the film follows the substrate there.
                    if (sb && !no_split(p, b)) {
                        const double len = std::hypot(b.x - p.x, b.y - p.y);
                        const int parts = (int)std::ceil(len / max_col - 1e-9);
                        if (parts > 1) {
                            const double ex = (b.x - p.x) / len, ey = (b.y - p.y) / len;
                            for (int c = 1; c < parts; ++c) {
                                const Point f{p.x + (b.x - p.x) * c / parts, p.y + (b.y - p.y) * c / parts};
                                with_feet.push_back(f);
                                column(f, -ey, ex, len / parts);
                            }
                        }
                    }
                }
                loop = std::move(with_feet);
            }
        // Over a fine surface the film coarsens with the height d (cs + 0.5 d), until its columns are
        // one layer apart.  Two rules keep the layers whole (2026-12-22):
        //  - whole columns end, thinned from the top down: a column missing in one layer is missing
        //    in every layer above it and in the top outline;
        //  - columns never get further apart than a layer is thick: above the end of a column the
        //    Delaunay triangles fan out over half a column spacing, across every layer in reach.
        // Dropping points layer by layer up to any width broke both; a 2e16 implant into 0.5 um of
        // flat poly then kept 55-70 % of its dose, whatever `divisions` was.
        {
            auto at = [&](const Column &c, double d) { return Point{c.p.x + d * c.nx, c.p.y + d * c.ny}; };
            std::vector<int> standing;
            for (int k = 0; k < (int)columns.size(); ++k)   // the reflecting sides carry every layer
                if (std::fabs(columns[k].p.x - xmin) < 1e-5 || std::fabs(columns[k].p.x - xmax) < 1e-5) { columns[k].reach = L; standing.push_back(k); }
            for (int lev = L; lev >= 1; --lev) {
                const double d = lev * step;
                std::vector<Point> row;   // the standing columns' points of this layer
                for (int k : standing) row.push_back(at(columns[k], d));
                for (int k = 0; k < (int)columns.size(); ++k) {
                    Column &c = columns[k];
                    if (c.reach) continue;
                    const double clear = 0.7 * std::max(std::min(step, c.cs), std::min({step, c.cs + 0.5 * d, d}));
                    const Point q = at(c, d);
                    bool near_row = false;
                    for (const Point &o : row)
                        if (std::fabs(o.x - q.x) < clear && std::hypot(o.x - q.x, o.y - q.y) < clear) { near_row = true; break; }
                    if (near_row) continue;
                    c.reach = lev;
                    standing.push_back(k);
                    row.push_back(q);
                }
            }
            for (const Column &c : columns) {
                const double h = std::min(step, c.cs);
                for (int lev = 1; lev <= std::min(c.reach, L - 1); ++lev) {
                    const Point q = at(c, lev * step);
                    // any layer: the column's own size (converging normals at concave corners)
                    if (!inside(q) || outline_dist(q) < 0.3 * h || too_close(q, 0.7 * h)) continue;
                    acc[{(int64_t)std::floor(q.x / ac), (int64_t)std::floor(q.y / ac)}].push_back((int)interior.size());
                    interior.push_back(q);
                }
                if (c.reach == L) heads.push_back({at(c, thick_um), 0.7 * h});
            }
        }
        // the top outline (the film's new surface: outline edges between new points) takes a vertex
        // at the foot of every column head that lies on it
        for (Shape &sh : shapes)
            for (auto &loop : sh.loops) {
                std::vector<Point> out_loop;
                const size_t n = loop.size();
                for (size_t k = 0; k < n; ++k) {
                    const Point &a = loop[k], &b = loop[(k + 1) % n];
                    out_loop.push_back(a);
                    if (is_surface(a) || is_surface(b)) continue;
                    const double vx = b.x - a.x, vy = b.y - a.y, l2 = vx * vx + vy * vy, len = std::sqrt(l2);
                    if (!(len > 0)) continue;
                    std::vector<std::pair<double, double>> cut;   // (t, spacing)
                    for (const Head &hd : heads) {
                        double t = ((hd.p.x - a.x) * vx + (hd.p.y - a.y) * vy) / l2;
                        if (t <= 0 || t >= 1) continue;
                        const double off = std::fabs((hd.p.x - a.x) * vy - (hd.p.y - a.y) * vx) / len;
                        if (off > 0.25 * step) continue;
                        cut.push_back({t, hd.r});
                    }
                    std::sort(cut.begin(), cut.end());
                    double last = 0;
                    for (const auto &[t, r] : cut) {
                        if ((t - last) * len < r || (1 - t) * len < r) continue;
                        out_loop.push_back(Point{a.x + t * vx, a.y + t * vy});
                        last = t;
                    }
                }
                loop = std::move(out_loop);
            }
    }
    Mesh local;
    {
        std::string err;
        if (!band_cdt(shapes, exact, local, err, interior)) { res.message = "coat triangulation: " + err; return res; }
    }
    // stitch: every old triangle, then the coat
    Mesh out = m;
    out.triangle.clear();
    out.node.clear();
    std::map<std::pair<int64_t, int64_t>, int> grid;
    for (int i = 0; i < (int)m.point.size(); ++i) { const Point64 q = g64(m.point[i]); grid[{q.x, q.y}] = i; }
    // old surface points on a 1 A hash: a film vertex within 1 A of one takes it (audit
    // R1: grid-rounded near-duplicates left sub-angstrom slivers and float flips)
    const double snap = 1e-4;
    std::map<std::pair<int64_t, int64_t>, std::vector<int>> surf_hash;
    {
        std::vector<char> on(m.point.size(), 0);
        for (const Triangle &t : m.triangle)
            for (int j = 0; j < 3; ++j)
                if (t.nb[j] == EXPOSED) on[t.v[(j + 1) % 3]] = on[t.v[(j + 2) % 3]] = 1;
        for (int i = 0; i < (int)m.point.size(); ++i)
            if (on[i]) surf_hash[{(int64_t)std::floor(m.point[i].x / snap), (int64_t)std::floor(m.point[i].y / snap)}].push_back(i);
    }
    auto add_point = [&](const Point &p) {
        const Point64 q = g64(p);
        auto it = grid.find({q.x, q.y});
        if (it != grid.end()) return it->second;
        const int64_t hx = (int64_t)std::floor(p.x / snap), hy = (int64_t)std::floor(p.y / snap);
        int best = -1; double bd = snap;
        for (int64_t dx = -1; dx <= 1; ++dx)
            for (int64_t dy = -1; dy <= 1; ++dy) {
                auto h = surf_hash.find({hx + dx, hy + dy});
                if (h == surf_hash.end()) continue;
                for (int o : h->second) {
                    const double d = std::hypot(m.point[o].x - p.x, m.point[o].y - p.y);
                    if (d < bd) { bd = d; best = o; }
                }
            }
        if (best >= 0) { ++res.cleaned; grid[{q.x, q.y}] = best; return best; }
        const int i = (int)out.point.size();
        out.point.push_back(p);
        grid[{q.x, q.y}] = i;
        return i;
    };
    std::map<uint64_t, int> codes;
    for (const Triangle &t : m.triangle) {
        for (int j = 0; j < 3; ++j)
            if (t.nb[j] < 0 && t.nb[j] != EXPOSED) codes[ekey(t.v[(j + 1) % 3], t.v[(j + 2) % 3])] = t.nb[j];
        out.triangle.push_back(t);
    }
    const int film_region = (int)out.region_material.size();
    out.region_material.push_back(material);
    for (const Triangle &lt : local.triangle) {
        Triangle tr = lt;
        for (int v = 0; v < 3; ++v) tr.v[v] = add_point(local.point[lt.v[v]]);
        if (tr.v[0] == tr.v[1] || tr.v[1] == tr.v[2] || tr.v[0] == tr.v[2]) { ++res.merged; continue; }
        tr.region = film_region;
        out.triangle.push_back(tr);
    }
    // T-junctions (audit R1): a film vertex on an old exposed edge (where the coat outline
    // meets the surface away from an old vertex: domain sides, closings) splits the old
    // triangle there; otherwise film and structure overlap at the boundary
    // (2026-12-02, audit C1) a T-junction vertex q splits an old edge (a, b): the old material gets a
    // node at q, whose values are interpolated along (a, b) below (it started at zero for every field)
    std::map<int, std::tuple<int, int, double>> tjunction;
    {
        const int nold_pts = (int)m.point.size();
        std::unordered_set<uint64_t> surface;   // the structure's exposed edges, updated by splits
        for (const Triangle &t0 : m.triangle)
            for (int j = 0; j < 3; ++j)
                if (t0.nb[j] == EXPOSED) surface.insert(ekey(t0.v[(j + 1) % 3], t0.v[(j + 2) % 3]));
        const double cs = 5e-3;
        std::map<std::pair<int64_t, int64_t>, std::vector<int>> cell;
        for (int i = nold_pts; i < (int)out.point.size(); ++i)
            cell[{(int64_t)std::floor(out.point[i].x / cs), (int64_t)std::floor(out.point[i].y / cs)}].push_back(i);
        for (int pass = 0; pass < 6 && !cell.empty(); ++pass) {
            int splits = 0;
            std::vector<Triangle> extra;
            for (int t = 0; t < (int)out.triangle.size(); ++t) {
                Triangle &tr = out.triangle[t];
                if (tr.region == film_region) continue;
                for (int j = 0; j < 3; ++j) {
                    const int a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3], c = tr.v[j];
                    if (!surface.count(ekey(a, b))) continue;
                    const Point &A = out.point[a], &B = out.point[b];
                    const double L2 = (B.x - A.x) * (B.x - A.x) + (B.y - A.y) * (B.y - A.y);
                    if (L2 <= 0) continue;
                    const double L = std::sqrt(L2);
                    std::vector<std::pair<double, int>> on;
                    // (2026-12-02) cells padded by the on-edge tolerance: a point within it of the edge can sit
                    // in the next cell when the edge runs along a cell boundary
                    const int64_t x0 = (int64_t)std::floor((std::min(A.x, B.x) - 1e-6) / cs), x1 = (int64_t)std::floor((std::max(A.x, B.x) + 1e-6) / cs);
                    const int64_t y0 = (int64_t)std::floor((std::min(A.y, B.y) - 1e-6) / cs), y1 = (int64_t)std::floor((std::max(A.y, B.y) + 1e-6) / cs);
                    for (int64_t ix = x0; ix <= x1; ++ix)
                        for (int64_t iy = y0; iy <= y1; ++iy) {
                            auto it = cell.find({ix, iy});
                            if (it == cell.end()) continue;
                            for (int q : it->second) {
                                if (q == a || q == b) continue;
                                const Point &P = out.point[q];
                                const double tq = ((P.x - A.x) * (B.x - A.x) + (P.y - A.y) * (B.y - A.y)) / L2;
                                const double dist = std::fabs((P.x - A.x) * (B.y - A.y) - (P.y - A.y) * (B.x - A.x)) / L;
                                if (tq > 1e-9 && tq < 1 - 1e-9 && dist < 1e-6) on.push_back({tq, q});
                            }
                        }
                    if (on.empty()) continue;
                    std::sort(on.begin(), on.end());
                    {   // the fan must stay positively oriented, else leave this edge alone
                        bool okfan = true;
                        int prev = a;
                        for (size_t k = 0; k <= on.size() && okfan; ++k) {
                            const int nxt = k < on.size() ? on[k].second : b;
                            const Point &P = out.point[prev], &Q = out.point[nxt], &C = out.point[c];
                            okfan = (Q.x - P.x) * (C.y - P.y) - (Q.y - P.y) * (C.x - P.x) > 0;
                            prev = nxt;
                        }
                        if (!okfan) continue;
                    }
                    for (auto &e : on)
                        if (!tjunction.count(e.second)) tjunction[e.second] = {a, b, e.first};
                    std::vector<int> chain{a};
                    for (auto &e : on) chain.push_back(e.second);
                    chain.push_back(b);
                    surface.erase(ekey(a, b));
                    for (size_t k = 0; k + 1 < chain.size(); ++k) surface.insert(ekey(chain[k], chain[k + 1]));
                    const Triangle base_t = tr;   // (a, b, c) counter-clockwise: fan (chain[k], chain[k+1], c)
                    tr.v[0] = chain[0]; tr.v[1] = chain[1]; tr.v[2] = c;
                    for (size_t k = 1; k + 1 < chain.size(); ++k) {
                        Triangle nt = base_t;
                        nt.v[0] = chain[k]; nt.v[1] = chain[k + 1]; nt.v[2] = c;
                        extra.push_back(nt);
                    }
                    ++splits;
                    break;   // this triangle changed: its other edges in the next pass
                }
            }
            for (const Triangle &t : extra) out.triangle.push_back(t);
            res.merged += splits;
            if (!splits) break;
        }
    }
    // A film triangle on an old exposed edge must lie on the far side of it from the old
    // triangle, in exact coordinates; near-zero-area film triangles between a chord and a
    // surface bulging a hair into the coat were labelled film by their grid-rounded centroid
    // and overlapped the structure (an edge shared by 3 triangles).  Dropped here.
    {
        std::unordered_map<uint64_t, int> apex;   // old exposed edge -> its triangle's third vertex
        for (const Triangle &t : m.triangle)
            for (int j = 0; j < 3; ++j)
                if (t.nb[j] == EXPOSED) apex[ekey(t.v[(j + 1) % 3], t.v[(j + 2) % 3])] = t.v[j];
        auto side = [&](int a, int b, int c) {
            const Point &A = out.point[a], &B = out.point[b], &C = out.point[c];
            const double v = (B.x - A.x) * (C.y - A.y) - (B.y - A.y) * (C.x - A.x);
            return (v > 0) - (v < 0);
        };
        std::vector<Triangle> keep;
        const int nold = (int)m.triangle.size();
        for (int t = 0; t < (int)out.triangle.size(); ++t) {
            const Triangle &tr = out.triangle[t];
            bool bad = false;
            if (t >= nold && tr.region == film_region)
                for (int j = 0; j < 3 && !bad; ++j) {
                    const int a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3];
                    auto it = apex.find(ekey(a, b));
                    if (it == apex.end()) continue;
                    const int so = side(a, b, it->second), sn = side(a, b, tr.v[j]);
                    bad = sn == 0 || sn == so;
                }
            if (bad) { ++res.merged; continue; }
            keep.push_back(tr);
        }
        out.triangle = keep;
    }
    // film cleanup, repeated until stable (audit R1): (1) flat film triangles (altitude below
    // 0.01 A) with an edge no other triangle shares are ears across a notch mouth or along a
    // chord ("border touches itself"); (2) edge-connected film pieces below the resolution in
    // area, or made only of old points (a hair-thin gap the grid rounding left inside the
    // structure's union), overlap the structure.  Film triangles are those of film_region.
    for (int round = 0; round < 6; ++round) {
        int removed = 0;
        std::unordered_map<uint64_t, int> uses;
        for (const Triangle &t : out.triangle)
            for (int j = 0; j < 3; ++j) ++uses[ekey(t.v[(j + 1) % 3], t.v[(j + 2) % 3])];
        std::vector<Triangle> keep;
        for (const Triangle &t : out.triangle) {
            if (t.region == film_region) {
                const Point &A = out.point[t.v[0]], &B = out.point[t.v[1]], &C = out.point[t.v[2]];
                const double ar2 = std::fabs((B.x - A.x) * (C.y - A.y) - (B.y - A.y) * (C.x - A.x));
                double lmax = 0;
                for (int k = 0; k < 3; ++k) lmax = std::max(lmax, std::hypot(out.point[t.v[(k + 1) % 3]].x - out.point[t.v[k]].x, out.point[t.v[(k + 1) % 3]].y - out.point[t.v[k]].y));
                bool open = false;
                for (int j = 0; j < 3; ++j) open |= uses[ekey(t.v[(j + 1) % 3], t.v[(j + 2) % 3])] == 1;
                if (lmax > 0 && ar2 / lmax < 1e-6 && open) { ++removed; continue; }
            }
            keep.push_back(t);
        }
        out.triangle = keep;
        {
            const int nold_pts = (int)m.point.size();
            std::vector<int> film;
            for (int t = 0; t < (int)out.triangle.size(); ++t) if (out.triangle[t].region == film_region) film.push_back(t);
            std::unordered_map<uint64_t, std::vector<int>> by_edge;
            for (int k = 0; k < (int)film.size(); ++k)
                for (int j = 0; j < 3; ++j) by_edge[ekey(out.triangle[film[k]].v[(j + 1) % 3], out.triangle[film[k]].v[(j + 2) % 3])].push_back(k);
            std::vector<int> comp(film.size(), -1);
            std::vector<char> drop(out.triangle.size(), 0);
            for (int k0 = 0; k0 < (int)film.size(); ++k0) {
                if (comp[k0] >= 0) continue;
                std::vector<int> members{k0};
                comp[k0] = k0;
                for (size_t q = 0; q < members.size(); ++q) {
                    const Triangle &t = out.triangle[film[members[q]]];
                    for (int j = 0; j < 3; ++j)
                        for (int k : by_edge[ekey(t.v[(j + 1) % 3], t.v[(j + 2) % 3])])
                            if (comp[k] < 0) { comp[k] = k0; members.push_back(k); }
                }
                double area = 0;
                bool any_new = false;
                for (int k : members) {
                    const Triangle &t = out.triangle[film[k]];
                    const Point &A = out.point[t.v[0]], &B = out.point[t.v[1]], &C = out.point[t.v[2]];
                    area += 0.5 * std::fabs((B.x - A.x) * (C.y - A.y) - (B.y - A.y) * (C.x - A.x));
                    for (int v : t.v) any_new |= v >= nold_pts;
                }
                if (area < kResolutionUm * kResolutionUm || !any_new)
                    for (int k : members) { drop[film[k]] = 1; ++removed; }
            }
            if (removed) {
                std::vector<Triangle> k2;
                for (int t = 0; t < (int)out.triangle.size(); ++t) if (!drop[t]) k2.push_back(out.triangle[t]);
                out.triangle = k2;
            }
        }
        res.crumbs += removed;
        if (!removed) break;
    }

    {
        std::unordered_map<uint64_t, std::pair<int, int>> face;
        for (int t = 0; t < (int)out.triangle.size(); ++t)
            for (int j = 0; j < 3; ++j) {
                const uint64_t key = ekey(out.triangle[t].v[(j + 1) % 3], out.triangle[t].v[(j + 2) % 3]);
                auto it = face.find(key);
                if (it == face.end()) { face[key] = {t, j}; out.triangle[t].nb[j] = -1; continue; }
                out.triangle[t].nb[j] = it->second.first;
                out.triangle[it->second.first].nb[it->second.second] = t;
                face.erase(it);
            }
        const double tol = 1e-6;
        for (auto &[key, tf] : face) {
            const Triangle &t = out.triangle[tf.first];
            const Point &a = out.point[t.v[(tf.second + 1) % 3]], &b = out.point[t.v[(tf.second + 2) % 3]];
            auto c = codes.find(key);
            int code = EXPOSED;
            if (c != codes.end()) code = c->second;
            else if ((std::fabs(a.x - xmin) < tol && std::fabs(b.x - xmin) < tol) || (std::fabs(a.x - xmax) < tol && std::fabs(b.x - xmax) < tol))
                code = BC_OFFSET;   // the film's ends on the reflecting domain sides
            out.triangle[tf.first].nb[tf.second] = code;
        }
    }
    {   // the crumb removal above drops film triangles but not their vertices: a new point no
        // triangle uses would have no node (SUPREM's mtest1 panics; the caller then fell back to
        // a full geometry pass, 46k -> 280k points on the CMOS180 LOCOS PSG).  Old points keep
        // their indices (node values are carried over by index).
        const int nold = (int)m.point.size();
        std::vector<char> used(out.point.size(), 0);
        for (const Triangle &t : out.triangle) for (int v : t.v) used[v] = 1;
        std::vector<int> to(out.point.size(), -1);
        std::vector<Point> kept;
        kept.reserve(out.point.size());
        for (int i = 0; i < (int)out.point.size(); ++i)
            if (i < nold || used[i]) { to[i] = (int)kept.size(); kept.push_back(out.point[i]); }
        if (kept.size() != out.point.size()) {
            res.crumbs += (int)(out.point.size() - kept.size());
            out.point = std::move(kept);
            for (Triangle &t : out.triangle) for (int &v : t.v) v = to[v];
            std::map<int, std::tuple<int, int, double>> remapped;
            for (auto &[p, ab] : tjunction) {
                const int np = to[p], na = to[std::get<0>(ab)], nb = to[std::get<1>(ab)];
                if (np >= 0 && na >= 0 && nb >= 0) remapped[np] = {na, nb, std::get<2>(ab)};
            }
            tjunction = std::move(remapped);
        }
    }
    std::vector<char> is_film(out.triangle.size(), 0);
    for (size_t t = 0; t < out.triangle.size(); ++t) is_film[t] = (out.triangle[t].region == film_region);
    res.split_regions += split_region_components(out);
    {
        std::set<std::pair<int, int>> pm;
        for (const Triangle &t : out.triangle)
            for (int v : t.v) pm.insert({v, out.region_material[t.region]});
        for (const Triangle &t : out.triangle)
            for (int j = 0; j < 3; ++j)
                if (t.nb[j] == EXPOSED || t.nb[j] == BACKSIDE) { pm.insert({t.v[(j + 1) % 3], GAS}); pm.insert({t.v[(j + 2) % 3], GAS}); }
        for (auto &[p, k] : pm) { Node n; n.point = p; n.material = k; n.value.assign(m.species.size(), 0.0); out.node.push_back(n); }
        out.rebuild_index();
    }
    // old nodes keep their values; new nodes (the film, and new gas nodes) start at zero, except
    // old-material nodes at T-junction vertices, interpolated along the split old edge
    for (Node &n : out.node) {
        const int o = n.point < (int)m.point.size() ? m.node_at(n.point, n.material) : -1;
        if (o >= 0) { n.value = m.node[o].value; continue; }
        if (!tjunction.count(n.point)) continue;
        // values at a point of the old material: an old node, or a T-junction resolved along its
        // (possibly already split) parent edge
        std::function<bool(int, std::vector<double> &, int)> value_at = [&](int p, std::vector<double> &v, int depth) {
            if (p < (int)m.point.size()) {
                const int o2 = m.node_at(p, n.material);
                if (o2 < 0) return false;
                v = m.node[o2].value;
                return true;
            }
            auto it = tjunction.find(p);
            if (it == tjunction.end() || depth > 64) return false;
            const auto [a, b, t] = it->second;
            std::vector<double> va, vb;
            if (!value_at(a, va, depth + 1) || !value_at(b, vb, depth + 1)) return false;
            v.resize(va.size());
            for (size_t k = 0; k < va.size(); ++k) v[k] = (1 - t) * va[k] + t * vb[k];
            return true;
        };
        std::vector<double> v;
        if (value_at(n.point, v, 0) && v.size() == n.value.size()) n.value = v;
    }
    if (!tjunction.empty() && !m.species.empty()) {
        // Splitting an old surface edge at a column foot shifts mixed-Voronoi control volume
        // between the high-concentration surface and the interior of the split triangle.
        // Restore each conserved species' solver-measure inventory on the split triangles' nodes
        // (counting old triangles only, before deposit_share_dose shares the seam with the film).
        Mesh old_only;
        old_only.point = out.point;
        old_only.region_material = out.region_material;
        old_only.species = out.species;
        old_only.node = out.node;
        for (size_t t = 0; t < out.triangle.size(); ++t)
            if (!is_film[t]) old_only.triangle.push_back(out.triangle[t]);
        old_only.rebuild_index();
        const bool p1 = solver_p1_lumping();
        const std::vector<double> vo = node_volumes(m, p1);
        const std::vector<double> vn = node_volumes(old_only, p1);
        std::vector<char> changed(out.node.size(), 0);
        for (size_t n = 0; n < out.node.size(); ++n) {
            if (vn[n] <= 0.0) continue;
            const int o = out.node[n].point < (int)m.point.size() ? m.node_at(out.node[n].point, out.node[n].material) : -1;
            if (o < 0 || std::fabs(vn[n] - vo[o]) > 1e-12 * std::max(vn[n], vo[o])) changed[n] = 1;
        }
        for (size_t s = 0; s < m.species.size(); ++s) {
            if (!conserved_species(m.species[s])) continue;
            std::map<int, double> inv_o, inv_n;
            for (size_t n = 0; n < out.node.size(); ++n) {
                if (!changed[n]) continue;
                const int mat = out.node[n].material;
                inv_n[mat] += out.node[n].value[s] * vn[n];
                const int o = out.node[n].point < (int)m.point.size() ? m.node_at(out.node[n].point, mat) : -1;
                if (o >= 0) inv_o[mat] += m.node[o].value[s] * vo[o];
            }
            for (auto &[mat, inew] : inv_n) {
                if (!(inew > 0.0)) continue;
                const double f = inv_o[mat] / inew;
                if (std::fabs(f - 1.0) <= 1e-14) continue;
                for (size_t n = 0; n < out.node.size(); ++n) {
                    if (!changed[n] || out.node[n].material != mat) continue;
                    out.node[n].value[s] *= f;
                    for (size_t sa = 0; sa < m.species.size(); ++sa)
                        if (total_of_active(m.species[sa]) == m.species[s]) out.node[n].value[sa] *= f;
                }
            }
        }
    }
    // the film's region after the region split / renumbering: the region of the first
    // film triangle
    res.new_region = film_region;
    for (size_t t = 0; t < out.triangle.size(); ++t)
        if (is_film[t]) { res.new_region = out.triangle[t].region; break; }
    res.mesh = std::move(out);
    res.band_triangles_out = (int)local.triangle.size();
    for (const Triangle &t : local.triangle) {
        const Point &A = local.point[t.v[0]], &B = local.point[t.v[1]], &C = local.point[t.v[2]];
        res.film_area += 0.5 * std::fabs((B.x - A.x) * (C.y - A.y) - (B.y - A.y) * (C.x - A.x));
    }
    res.ok = res.changed = true;
    return res;
}

}  // namespace suprem_core
