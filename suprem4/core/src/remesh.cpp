#include "round_merge.hpp"
#include "suprem_core/remesh.hpp"

#include <algorithm>
#include <cstdlib>
#include <array>
#include <chrono>
#include <functional>
#include <cmath>
#include <cstdint>
#include <map>
#include <memory>
#include <set>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>

#include <CDT.h>
#include "mmg/mmg2d/libmmg2d.h"

#include "suprem_core/brep.hpp"
#include "suprem_core/locate.hpp"
#include "suprem_core/transfer.hpp"
#include "suprem_core/suprem_check.hpp"

namespace suprem_core {
namespace {

constexpr double PI = 3.14159265358979323846;

// Coordinate grid of the consumer.  SUPREM stores float cm: every point the
// remesher creates is put on that grid before it is triangulated, so the
// exact predicates see the coordinates SUPREM will hold.
thread_local bool g_float_cm = false;
Point snap(Point p)
{
    if (g_float_cm) {
        p.x = (double)(float)(1e-4 * p.x) * 1e4;
        p.y = (double)(float)(1e-4 * p.y) * 1e4;
    }
    return p;
}

uint64_t dkey(int a, int b) { return ((uint64_t)(uint32_t)a << 32) | (uint32_t)b; }
uint64_t ukey(int a, int b) { return a < b ? dkey(a, b) : dkey(b, a); }

double cross(const Point &o, const Point &a, const Point &b)
{
    return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
}
// (2026-12-02, audit C4) (o, a, b) counter-clockwise where the consumer evaluates it: SUPREM's
// exact float predicate on the float cm grid, else the double cross product
bool positive(const Point &o, const Point &a, const Point &b)
{
    if (g_float_cm) {
        const float fo[2] = {suprem_float(o.x), suprem_float(o.y)}, fa[2] = {suprem_float(a.x), suprem_float(a.y)},
                    fb[2] = {suprem_float(b.x), suprem_float(b.y)};
        return orient2d_float_sign(fo, fa, fb) > 0;
    }
    return cross(o, a, b) > 0;
}
double dist(const Point &a, const Point &b) { return std::hypot(b.x - a.x, b.y - a.y); }
Point unit(double x, double y)
{
    double l = std::hypot(x, y);
    return l > 0 ? Point{x / l, y / l} : Point{0, 0};
}
// angle (radians) at a in triangle a b c
double angle_at(const Point &a, const Point &b, const Point &c)
{
    double ux = b.x - a.x, uy = b.y - a.y, vx = c.x - a.x, vy = c.y - a.y;
    return std::atan2(std::fabs(ux * vy - uy * vx), ux * vx + uy * vy);
}

double min_angle(const Point &a, const Point &b, const Point &c)
{
    return std::min({angle_at(a, b, c), angle_at(b, c, a), angle_at(c, a, b)});
}

// Largest minimum angle (radians) over all triangulations of the simple
// polygon P (counter-clockwise), by dynamic programming over its diagonals;
// -1 if P has more than max_n vertices or no valid triangulation.  Used for
// the cavity a removed point leaves (star polygon, typically 4-12 vertices).
double best_cavity_angle(const std::vector<Point> &P, size_t max_n = 24)
{
    const int n = (int)P.size();
    if (n < 3 || (size_t)n > max_n) return -1;
    auto proper = [](const Point &a, const Point &b, const Point &c, const Point &d) {
        double d1 = cross(a, b, c), d2 = cross(a, b, d), d3 = cross(c, d, a), d4 = cross(c, d, b);
        return ((d1 > 0) != (d2 > 0)) && ((d3 > 0) != (d4 > 0)) && d1 != 0 && d2 != 0 && d3 != 0 && d4 != 0;
    };
    auto inside = [&](const Point &q) {   // even-odd rule
        bool in = false;
        for (int i = 0, j = n - 1; i < n; j = i++)
            if ((P[i].y > q.y) != (P[j].y > q.y) && q.x < (P[j].x - P[i].x) * (q.y - P[i].y) / (P[j].y - P[i].y) + P[i].x)
                in = !in;
        return in;
    };
    std::vector<char> diag(n * n, 0);
    for (int i = 0; i < n; ++i)
        for (int j = i + 1; j < n; ++j) {
            if (j == i + 1 || (i == 0 && j == n - 1)) { diag[i * n + j] = 1; continue; }
            bool ok = inside({0.5 * (P[i].x + P[j].x), 0.5 * (P[i].y + P[j].y)});
            for (int k = 0; ok && k < n; ++k) {
                int l = (k + 1) % n;
                if (k == i || k == j || l == i || l == j) continue;
                if (proper(P[i], P[j], P[k], P[l])) ok = false;
            }
            diag[i * n + j] = ok;
        }
    std::vector<double> best(n * n, -1);
    for (int i = 0; i + 1 < n; ++i) best[i * n + i + 1] = 1e9;
    for (int len = 2; len < n; ++len)
        for (int i = 0; i + len < n; ++i) {
            const int j = i + len;
            if (!diag[i * n + j]) continue;
            double b = -1;
            for (int k = i + 1; k < j; ++k) {
                if (!diag[i * n + k] || !diag[k * n + j] || best[i * n + k] < 0 || best[k * n + j] < 0) continue;
                if (cross(P[i], P[k], P[j]) <= 0) continue;
                b = std::max(b, std::min({best[i * n + k], best[k * n + j], min_angle(P[i], P[k], P[j])}));
            }
            best[i * n + j] = b;
        }
    return best[n - 1];
}

// ---------------------------------------------------------------- segment grid
struct SegGrid {
    double x0 = 0, y0 = 0, cell = 1;
    int nx = 1, ny = 1;
    std::vector<std::vector<int>> cells;
    mutable std::vector<int> stamp;
    mutable int cur = 0;

    void build(const std::vector<std::pair<Point, Point>> &s)
    {
        double x1 = -1e300, y1 = -1e300, total = 0;
        x0 = y0 = 1e300;
        for (auto &e : s) {
            for (const Point *p : {&e.first, &e.second}) {
                x0 = std::min(x0, p->x); y0 = std::min(y0, p->y);
                x1 = std::max(x1, p->x); y1 = std::max(y1, p->y);
            }
            total += dist(e.first, e.second);
        }
        if (s.empty()) { x0 = y0 = 0; x1 = y1 = 1; }
        cell = std::max(2 * total / std::max<size_t>(1, s.size()), 1e-9);
        // clamp in double: a tiny cell (zero-length segments) would overflow the int cast
        nx = (int)std::clamp(std::ceil((x1 - x0) / cell), 1.0, 2048.0);
        ny = (int)std::clamp(std::ceil((y1 - y0) / cell), 1.0, 2048.0);
        cell = std::max({(x1 - x0) / nx, (y1 - y0) / ny, 1e-9}) * (1 + 1e-12);
        cells.assign((size_t)nx * ny, {});
        stamp.assign(s.size(), -1);
        for (int i = 0; i < (int)s.size(); ++i) {
            const Point &a = s[i].first, &b = s[i].second;
            int i0, i1, j0, j1;
            range(std::min(a.x, b.x), std::min(a.y, b.y), std::max(a.x, b.x), std::max(a.y, b.y), i0, j0, i1, j1);
            for (int u = i0; u <= i1; ++u)
                for (int v = j0; v <= j1; ++v) cells[(size_t)v * nx + u].push_back(i);
        }
    }
    void range(double xa, double ya, double xb, double yb, int &i0, int &j0, int &i1, int &j1) const
    {
        i0 = std::clamp((int)std::floor((xa - x0) / cell), 0, nx - 1);
        i1 = std::clamp((int)std::floor((xb - x0) / cell), 0, nx - 1);
        j0 = std::clamp((int)std::floor((ya - y0) / cell), 0, ny - 1);
        j1 = std::clamp((int)std::floor((yb - y0) / cell), 0, ny - 1);
    }
    template <class F> void query(double xa, double ya, double xb, double yb, F f) const
    {
        ++cur;
        int i0, i1, j0, j1;
        range(std::min(xa, xb), std::min(ya, yb), std::max(xa, xb), std::max(ya, yb), i0, j0, i1, j1);
        for (int u = i0; u <= i1; ++u)
            for (int v = j0; v <= j1; ++v)
                for (int k : cells[(size_t)v * nx + u])
                    if (stamp[k] != cur) { stamp[k] = cur; f(k); }
    }
};

// proper or touching intersection of pq and rs
bool segments_touch(const Point &p, const Point &q, const Point &r, const Point &s)
{
    double d1 = cross(r, s, p), d2 = cross(r, s, q), d3 = cross(p, q, r), d4 = cross(p, q, s);
    if (((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))) return true;
    auto on = [](const Point &a, const Point &b, const Point &c, double d) {
        return d == 0 && std::min(a.x, b.x) <= c.x && c.x <= std::max(a.x, b.x) && std::min(a.y, b.y) <= c.y &&
               c.y <= std::max(a.y, b.y);
    };
    return on(r, s, p, d1) || on(r, s, q, d2) || on(p, q, r, d3) || on(p, q, s, d4);
}

// ---------------------------------------------------------------- geometry
struct Canon {
    std::vector<int> pt;
    int left = 0, right = 0;   // right: region (> left) or boundary code
};
struct LoopRef {
    int region = 0;
    std::vector<std::pair<int, bool>> part;   // (canon, reversed)
};
struct Seg {
    int a, b, region, canon, idx;   // directed a->b with region on the left; canon segment idx
    bool rev;
};

struct Geo {
    std::vector<Point> P;
    std::vector<Canon> C;
    std::vector<LoopRef> L;

    // directed segments of one loop, in loop order (segment k starts at vertex k)
    std::vector<Seg> loop_segments(const LoopRef &l) const
    {
        std::vector<Seg> s;
        for (auto [c, rev] : l.part) {
            const auto &v = C[c].pt;
            if (!rev)
                for (int i = 0; i + 1 < (int)v.size(); ++i) s.push_back({v[i], v[i + 1], l.region, c, i, false});
            else
                for (int i = (int)v.size() - 1; i > 0; --i) s.push_back({v[i], v[i - 1], l.region, c, i - 1, true});
        }
        return s;
    }
};

Geo build_geo(const Mesh &m, const Brep &b)
{
    Geo g;
    g.P = m.point;
    g.L.resize(b.loop.size());
    for (size_t i = 0; i < b.loop.size(); ++i) g.L[i].region = b.loop[i].region;
    std::map<std::vector<int>, int> canon_of;
    for (const Chain &c : b.chain) {
        std::vector<int> pts = c.point;
        if (pts.size() > 2 && pts.front() == pts.back()) {   // closed chain: start at the smallest index
            pts.pop_back();
            std::rotate(pts.begin(), std::min_element(pts.begin(), pts.end()), pts.end());
            pts.push_back(pts.front());
        }
        bool rev = c.right >= 0 && c.left_region > c.right;
        if (rev) std::reverse(pts.begin(), pts.end());
        auto it = canon_of.find(pts);
        int id;
        if (it != canon_of.end()) {
            id = it->second;
        } else {
            id = (int)g.C.size();
            Canon k;
            k.pt = pts;
            k.left = rev ? c.right : c.left_region;
            k.right = rev ? c.left_region : c.right;
            g.C.push_back(k);
            canon_of[pts] = id;
        }
        g.L[c.loop].part.push_back({id, rev});
    }
    return g;
}

// Distance from x to segment ab.
double seg_dist(const Point &x, const Point &a, const Point &b)
{
    double dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy;
    double t = l2 > 0 ? std::clamp(((x.x - a.x) * dx + (x.y - a.y) * dy) / l2, 0.0, 1.0) : 0;
    return std::hypot(a.x + t * dx - x.x, a.y + t * dy - x.y);
}

// Indices (into g.C) of chains with a segment that crosses or touches a
// segment of another chain (or of itself) other than at shared endpoints.
std::set<int> crossing_chains(const Geo &g)
{
    std::vector<std::pair<Point, Point>> geom;
    std::vector<std::array<int, 3>> id;   // a, b, canon
    for (int c = 0; c < (int)g.C.size(); ++c)
        for (size_t i = 0; i + 1 < g.C[c].pt.size(); ++i) {
            geom.push_back({g.P[g.C[c].pt[i]], g.P[g.C[c].pt[i + 1]]});
            id.push_back({g.C[c].pt[i], g.C[c].pt[i + 1], c});
        }
    SegGrid grid;
    grid.build(geom);
    std::set<int> bad;
    for (int i = 0; i < (int)geom.size(); ++i) {
        const Point &p = geom[i].first, &q = geom[i].second;
        grid.query(p.x, p.y, q.x, q.y, [&](int j) {
            if (j <= i) return;
            if (id[i][0] == id[j][0] || id[i][0] == id[j][1] || id[i][1] == id[j][0] || id[i][1] == id[j][1]) return;
            if (segments_touch(p, q, geom[j].first, geom[j].second)) { bad.insert(id[i][2]); bad.insert(id[j][2]); }
        });
    }
    return bad;
}

// After vertices were removed from chains: chains that now intersect, duplicate
// another chain's segment or collapse/flip their loop get their original vertex
// lists back (repeated until none is left).  Returns the number of vertices
// restored.
int restore_invalid_chains(Geo &g, std::vector<std::vector<int>> original, RemeshReport &rep, const char *what)
{
    int restored_vertices = 0;
    auto loop_area = [&](const LoopRef &l) {
        double a = 0;
        for (const Seg &sg : g.loop_segments(l)) a += 0.5 * (g.P[sg.a].x * g.P[sg.b].y - g.P[sg.b].x * g.P[sg.a].y);
        return a;
    };
    std::vector<double> area0;
    for (int c = 0; c < (int)g.C.size(); ++c) std::swap(g.C[c].pt, original[c]);
    for (const LoopRef &l : g.L) area0.push_back(loop_area(l));
    for (int c = 0; c < (int)g.C.size(); ++c) std::swap(g.C[c].pt, original[c]);
    for (int round = 0; round < 10; ++round) {
        std::set<int> bad = crossing_chains(g);
        // duplicate segments (two chains collapsed onto each other) ...
        std::map<std::pair<int, int>, int> seen;
        for (int c = 0; c < (int)g.C.size(); ++c)
            for (size_t i = 0; i + 1 < g.C[c].pt.size(); ++i) {
                std::pair<int, int> k{std::min(g.C[c].pt[i], g.C[c].pt[i + 1]), std::max(g.C[c].pt[i], g.C[c].pt[i + 1])};
                auto it = seen.find(k);
                if (it != seen.end()) { bad.insert(c); bad.insert(it->second); }
                else seen[k] = c;
            }
        // ... and loops whose orientation flipped or area collapsed (a region
        // narrower than the tolerance)
        for (size_t li = 0; li < g.L.size(); ++li) {
            double a = loop_area(g.L[li]);
            if (a * area0[li] <= 0 || std::fabs(a) < 0.5 * std::fabs(area0[li]))
                for (auto &[c, rev] : g.L[li].part) bad.insert(c);
        }
        int restored = 0;
        for (int c : bad)
            if (g.C[c].pt != original[c]) {
                restored_vertices += (int)(original[c].size() - g.C[c].pt.size());
                g.C[c].pt = original[c];
                ++restored;
            }
        if (!restored) {
            if (!bad.empty()) throw std::runtime_error("input chains intersect or loops are degenerate");
            break;
        }
        rep.notes.push_back(std::string(what) + " of " + std::to_string(restored) +
                            " chains undone (intersection, duplicate or collapsed loop)");
    }
    return restored_vertices;
}

// Remove chain vertices that are not needed: a vertex goes when the chord
// that replaces it stays within tol of every removed vertex and is not
// longer than the target size.  Chain end points and vertices shared with
// other chains stay.  Chains whose simplification creates an intersection
// are restored.  Returns the number of removed vertices.
int coarsen_chains(Geo &g, const SizeField &h, double tol, RemeshReport &rep, double rel, bool any_length = false)
{
    if (tol <= 0 && rel <= 0) return 0;
    std::unordered_map<int, int> uses;
    for (const Canon &c : g.C)
        for (size_t i = 0; i + 1 < c.pt.size() || i < c.pt.size(); ++i) uses[c.pt[i]]++;
    for (const Canon &c : g.C) { uses[c.pt.front()] += 2; uses[c.pt.back()] += 2; }
    std::vector<std::vector<int>> original;
    for (const Canon &c : g.C) original.push_back(c.pt);
    int removed = 0;
    for (Canon &c : g.C) {
        const auto &v = c.pt;
        std::vector<int> out{v[0]};
        size_t i = 0;
        while (i + 1 < v.size()) {
            size_t j = i + 1;
            while (j + 1 < v.size() && uses[v[j]] == 1) {
                const Point &a = g.P[v[i]], &b = g.P[v[j + 1]];
                Point mid{0.5 * (a.x + b.x), 0.5 * (a.y + b.y)};
                if (!any_length && dist(a, b) > std::min({h(a), h(mid), h(b)})) break;
                bool ok = true;
                const double tl = std::max(tol, rel * std::min({h(a), h(mid), h(b)}));
                for (size_t k = i + 1; k <= j && ok; ++k) ok = seg_dist(g.P[v[k]], a, b) <= tl;
                if (!ok) break;
                ++j;
            }
            removed += (int)(j - i - 1);
            out.push_back(v[j]);
            i = j;
        }
        c.pt = out;
    }
    removed -= restore_invalid_chains(g, original, rep, "coarsening");
    return removed;
}

// Device mesh: points on the boundary segments at multiples of `space` in the segment's main
// coordinate (every 2nd, 4th, ... where the size field is that much larger).  The two faces of a
// gate oxide get the same positions, so film_pass pairs them without inserting points in between.
int lattice_chains(Geo &g, const SizeField &h, double space,
                   const std::vector<int> *region_material = nullptr, double oxide_max = 0.0)
{
    auto is_oxide = [&](int r) {
        if (!region_material || r < 0 || r >= (int)region_material->size()) return false;
        const int m = (*region_material)[r];
        return m == SIO2 || m == OXNI;
    };
    int added = 0;
    for (Canon &c : g.C) {
        const double cap = (oxide_max > 0.0 && (is_oxide(c.left) || is_oxide(c.right))) ? oxide_max : 1e300;
        std::vector<int> out{c.pt[0]};
        for (size_t i = 0; i + 1 < c.pt.size(); ++i) {
            const Point a = g.P[c.pt[i]], b = g.P[c.pt[i + 1]];
            const bool along_x = std::fabs(b.x - a.x) >= std::fabs(b.y - a.y);
            const double u0 = along_x ? a.x : a.y, u1 = along_x ? b.x : b.y, len = dist(a, b);
            const double lo = std::min(u0, u1), hi = std::max(u0, u1);
            std::vector<std::pair<double, Point>> in;
            for (long k = (long)std::ceil(lo / space); k * space < hi; ++k) {
                const double t = (k * space - u0) / (u1 - u0);
                const Point p{a.x + t * (b.x - a.x), a.y + t * (b.y - a.y)};
                if (std::min(t, 1 - t) * len < 0.6 * space) continue;
                const double target = std::min(h(p), cap);
                long every = 1;
                while (every < 1024 && 2 * every * space <= target) every *= 2;
                if (k % every == 0) in.push_back({t, snap(p)});
            }
            std::sort(in.begin(), in.end(), [](const auto &x, const auto &y) { return x.first < y.first; });
            for (const auto &q : in) { g.P.push_back(q.second); out.push_back((int)g.P.size() - 1); ++added; }
            out.push_back(c.pt[i + 1]);
        }
        c.pt = out;
    }
    return added;
}

void refine_chains(Geo &g, const SizeField &h)
{
    for (Canon &c : g.C) {
        std::vector<int> out{c.pt[0]};
        for (size_t i = 0; i + 1 < c.pt.size(); ++i) {
            Point a = g.P[c.pt[i]], b = g.P[c.pt[i + 1]];
            Point mid{0.5 * (a.x + b.x), 0.5 * (a.y + b.y)};
            double hh = std::min({h(a), h(mid), h(b)});
            int n = std::max(1, (int)std::lround(dist(a, b) / hh));
            for (int k = 1; k < n; ++k) {
                double t = (double)k / n;
                g.P.push_back(snap({a.x + t * (b.x - a.x), a.y + t * (b.y - a.y)}));
                out.push_back((int)g.P.size() - 1);
            }
            out.push_back(c.pt[i + 1]);
        }
        c.pt = out;
    }
}

// ---------------------------------------------------------------- thin films
struct Pair { int v, w, region; };

// One scan over the current region-loop vertices (a snapshot: points
// inserted by this scan are never projected again, so the construction
// terminates and cannot cascade in wedges).  From each vertex a ray is cast
// along the inward normal; a facing boundary of the same region closer than
// the film threshold makes the vertex a film vertex.  The hit is matched to
// an end vertex of the hit segment if that is within the matching tolerance,
// otherwise a vertex is inserted on the hit segment.  Every match is
// recorded as a pair (source vertex, target vertex).
void film_pass(Geo &g, const std::vector<int> &region_material, const RemeshOptions &o, std::vector<Pair> &pairs)
{
    if (o.film_threshold <= 0) return;
    auto is_diel = [&](int r) {
        if (r < 0 || r >= (int)region_material.size()) return false;
        const int mat = region_material[r];
        return mat == SIO2 || mat == OXNI;
    };
    auto is_semi = [&](int r) {
        if (r < 0 || r >= (int)region_material.size()) return false;
        const int mat = region_material[r];
        return mat == SI || mat == POLY || mat == GAAS;
    };
    // the two sides of a barrier: two semiconductor regions, or (film_metal_gates, 2026-12-24) silicon
    // and a metal.  Aluminum and molybdenum gates had no pairs, so the device mesh had no rows under
    // them: the first silicon point of RIT's PMOS150 lay 94 nm below its gate oxide.
    auto is_metal = [&](int r) {
        if (!o.film_metal_gates || r < 0 || r >= (int)region_material.size()) return false;
        const int mat = region_material[r];
        return mat == AL || mat == TI || mat == TISI2 || mat == MO;
    };
    auto is_si = [&](int r) { return r >= 0 && r < (int)region_material.size() && region_material[r] == SI; };
    auto barrier = [&](int r1, int r2) {
        return r1 != r2 && ((is_semi(r1) && is_semi(r2)) || (is_si(r1) && is_metal(r2)) || (is_metal(r1) && is_si(r2)));
    };
    auto other_reg = [&](const Seg &s) {
        const Canon &c = g.C[s.canon];
        return c.left == s.region ? c.right : c.left;
    };
    std::vector<std::vector<Seg>> LS;
    std::vector<Seg> all;
    for (const LoopRef &l : g.L) {
        LS.push_back(g.loop_segments(l));
        all.insert(all.end(), LS.back().begin(), LS.back().end());
    }
    std::vector<std::pair<Point, Point>> geom;
    for (const Seg &s : all) geom.push_back({g.P[s.a], g.P[s.b]});
    SegGrid grid;
    grid.build(geom);
    const double thr = o.film_threshold, cos_corner = std::cos(20 * PI / 180), cos_face = std::cos(30 * PI / 180);
    struct Ins { double p, sep; int source, region; };
    std::map<int, std::map<int, std::vector<Ins>>> ins;   // canon -> segment idx -> insertions
    for (const auto &segs : LS) {
        const int n = (int)segs.size();
        for (int k = 0; k < n; ++k) {
            int src_other = -1;
            const int v = segs[k].a, u = segs[(k + n - 1) % n].a, w = segs[k].b;
            const Point &pv = g.P[v];
            Point d1 = unit(pv.x - g.P[u].x, pv.y - g.P[u].y), d2 = unit(g.P[w].x - pv.x, g.P[w].y - pv.y);
            const bool corner = d1.x * d2.x + d1.y * d2.y < cos_corner;
            Point nr = unit(-d1.y - d2.y, d1.x + d2.x);
            if (o.film_barriers_only) {
                if (!is_diel(segs[k].region)) continue;
                src_other = other_reg(segs[k]);
                // Device mesh: a gate's lower corner over an oxide that goes on past the gate looks along the
                // normal of the gate's bottom.  Without a partner below it the conforming pass split the
                // silicon there, and the gate edge was the one channel point without rows.
                if (corner && o.surface_first > 0) {
                    const int before = other_reg(segs[(k + n - 1) % n]);
                    if (is_si(src_other) || is_si(before)) continue;
                    if (!is_semi(src_other) && !is_metal(src_other)) src_other = before;
                    if (!is_semi(src_other) && !is_metal(src_other)) continue;
                    const Point n1{-d1.y, d1.x}, n2{-d2.y, d2.x};
                    auto to_silicon = [&](const Point &d) {
                        const Point e{pv.x + thr * d.x, pv.y + thr * d.y};
                        double first = 2; bool si = false;
                        grid.query(pv.x, pv.y, e.x, e.y, [&](int i) {
                            const Seg &t = all[i];
                            if (t.region != segs[k].region || t.a == v || t.b == v) return;
                            const Point &a = g.P[t.a], &b = g.P[t.b];
                            const double rx = e.x - pv.x, ry = e.y - pv.y, dx = b.x - a.x, dy = b.y - a.y, den = rx * dy - ry * dx;
                            if (den == 0) return;
                            const double sp = ((a.x - pv.x) * dy - (a.y - pv.y) * dx) / den, tp = ((a.x - pv.x) * ry - (a.y - pv.y) * rx) / den;
                            if (sp > 1e-9 && sp <= 1 && tp >= 0 && tp <= 1 && sp < first) { first = sp; si = is_si(other_reg(t)); }
                        });
                        return si ? first : 2.0;
                    };
                    // not along the corner's own other edge: that is the film's end (film_caps)
                    const double s1 = n1.x * d2.x + n1.y * d2.y > 0.9 ? 2 : to_silicon(n1);
                    const double s2 = -n2.x * d1.x - n2.y * d1.y > 0.9 ? 2 : to_silicon(n2);
                    if (s1 > 1 && s2 > 1) continue;
                    nr = s1 <= s2 ? n1 : n2;
                } else if (corner || (!is_semi(src_other) && !is_metal(src_other))) continue;
            } else if (corner) continue;
            Point end{pv.x + thr * nr.x, pv.y + thr * nr.y};
            int best = -1; double bs = 2, bt = 0;
            grid.query(pv.x, pv.y, end.x, end.y, [&](int i) {
                const Seg &s = all[i];
                if (s.region != segs[k].region || s.a == v || s.b == v) return;
                const Point &a = g.P[s.a], &b = g.P[s.b];
                double rx = end.x - pv.x, ry = end.y - pv.y, dx = b.x - a.x, dy = b.y - a.y;
                double den = rx * dy - ry * dx;
                if (den == 0) return;
                double ax = a.x - pv.x, ay = a.y - pv.y;
                double sp = (ax * dy - ay * dx) / den, tp = (ax * ry - ay * rx) / den;
                if (sp <= 1e-9 || sp > 1 || tp < 0 || tp > 1) return;
                if (sp < bs) { bs = sp; best = i; bt = tp; }
            });
            if (best < 0) continue;
            const Seg &s = all[best];
            if (o.film_barriers_only) {
                if (!barrier(src_other, other_reg(s))) continue;
            }
            const Point &a = g.P[s.a], &b = g.P[s.b];
            Point ns = unit(-(b.y - a.y), b.x - a.x);
            if (ns.x * nr.x + ns.y * nr.y > -cos_face) continue;
            // Matching tolerance: small against the film thickness (bounded
            // skew) and against the vertex spacing on both sides (one-to-one).
            double thick = bs * thr, len = dist(a, b), off_a = bt * len, off_b = (1 - bt) * len;
            double src = std::min(dist(g.P[u], pv), dist(pv, g.P[w]));
            double tol = std::min({0.2 * thick, 0.3 * src, 0.3 * len});
            double min_sep = std::max(tol, kResolutionUm);
            if (off_a <= tol && off_a <= off_b) pairs.push_back({v, s.a, segs[k].region});
            else if (off_b <= tol) pairs.push_back({v, s.b, segs[k].region});
            else if (len > 2 * min_sep) ins[s.canon][s.idx].push_back({s.rev ? 1 - bt : bt, min_sep / len, v, segs[k].region});
        }
    }
    for (auto &[c, idxs] : ins) {
        Canon &K = g.C[c];
        std::vector<int> out{K.pt[0]};
        for (int i = 0; i + 1 < (int)K.pt.size(); ++i) {
            auto it = idxs.find(i);
            if (it != idxs.end()) {
                auto ps = it->second;
                std::sort(ps.begin(), ps.end(), [](const Ins &x, const Ins &y) { return x.p < y.p; });
                double last = 0;
                Point a = g.P[K.pt[i]], b = g.P[K.pt[i + 1]];
                for (const Ins &q : ps) {
                    if (q.p - last < q.sep || 1 - q.p < q.sep) continue;   // would make a sliver segment: unpaired
                    g.P.push_back(snap({a.x + q.p * (b.x - a.x), a.y + q.p * (b.y - a.y)}));
                    out.push_back((int)g.P.size() - 1);
                    pairs.push_back({q.source, (int)g.P.size() - 1, q.region});
                    last = q.p;
                }
            }
            out.push_back(K.pt[i + 1]);
        }
        K.pt = out;
    }
}

// Device mesh: the ends of a barrier film.  At a gate edge the film can stop between silicon and gate
// (a gate dielectric etched with the gate); its corners have no facing vertex, so the last cell was not a
// film cell: Mmg put a point into it and the conforming pass split the channel's last edge.  The vertices
// along the end join the film, as pairs without points of their own between them.
void film_caps(const Geo &g, const std::vector<int> &region_material, const RemeshOptions &o, std::vector<Pair> &pairs)
{
    auto mat = [&](int r) { return r >= 0 && r < (int)region_material.size() ? region_material[r] : -1; };
    auto gate = [&](int m) { return m == POLY || (o.film_metal_gates && (m == AL || m == TI || m == TISI2 || m == MO)); };
    for (const LoopRef &l : g.L) {
        if (mat(l.region) != SIO2 && mat(l.region) != OXNI) continue;
        const std::vector<Seg> segs = g.loop_segments(l);
        const int n = (int)segs.size();
        auto facing = [&](const Seg &s) { const Canon &c = g.C[s.canon]; return mat(c.left == s.region ? c.right : c.left); };
        for (int k = 0; k < n; ++k) {
            const int from = facing(segs[k]);
            if (from != SI && !gate(from)) continue;
            double len = 0;
            int j = 1;
            for (; j < n; ++j) {
                const int f = facing(segs[(k + j) % n]);
                if (f == SI || gate(f)) break;
                len += dist(g.P[segs[(k + j) % n].a], g.P[segs[(k + j) % n].b]);
                if (len > o.film_threshold) break;
            }
            if (j == 1 || j >= n || len > o.film_threshold) continue;
            const int to = facing(segs[(k + j) % n]);
            if (!(from == SI && gate(to)) && !(gate(from) && to == SI)) continue;
            for (int i = 1; i < j; ++i) pairs.push_back({segs[(k + i) % n].a, segs[(k + i) % n].b, l.region});
        }
    }
}

// Film pairs (deduplicated, mutually non-crossing, not crossing the boundary)
// and their interior layer points (paired with the film region they belong to).
std::vector<Pair> film_pairs(Geo &g, const std::vector<int> &region_material, const RemeshOptions &o,
                             std::vector<std::pair<int, int>> &layer_points)
{
    std::vector<Pair> raw, pairs;
    film_pass(g, region_material, o, raw);
    std::unordered_set<uint64_t> seen;
    std::vector<std::pair<Point, Point>> bnd;
    for (const LoopRef &l : g.L)
        for (const Seg &s : g.loop_segments(l)) bnd.push_back({g.P[s.a], g.P[s.b]});
    std::vector<std::array<int, 2>> bnd_ids;
    for (const LoopRef &l : g.L)
        for (const Seg &s : g.loop_segments(l)) bnd_ids.push_back({s.a, s.b});
    SegGrid grid;
    grid.build(bnd);
    std::vector<std::pair<Point, Point>> kept_geom;
    for (const Pair &p : raw) {
        if (p.v == p.w || !seen.insert(ukey(p.v, p.w)).second) continue;
        const Point &a = g.P[p.v], &b = g.P[p.w];
        bool bad = false;
        grid.query(a.x, a.y, b.x, b.y, [&](int i) {
            if (bad) return;
            int s0 = bnd_ids[i][0], s1 = bnd_ids[i][1];
            if (s0 == p.v || s0 == p.w || s1 == p.v || s1 == p.w) return;
            if (segments_touch(a, b, bnd[i].first, bnd[i].second)) bad = true;
        });
        for (size_t j = 0; j < pairs.size() && !bad; ++j) {
            const Pair &q = pairs[j];
            if (q.v == p.v || q.v == p.w || q.w == p.v || q.w == p.w) continue;
            if (segments_touch(a, b, g.P[q.v], g.P[q.w])) bad = true;
        }
        if (!bad) pairs.push_back(p);
    }
    for (const Pair &p : pairs) {
        const Point &a0 = g.P[p.v], &b0 = g.P[p.w];
        int n = std::max(1, std::min(o.film_layers, (int)std::floor(dist(a0, b0) / o.film_min_layer + 1e-9)));
        for (int k = 1; k < n; ++k) {
            double t = (double)k / n;
            const Point &a = g.P[p.v], &b = g.P[p.w];
            g.P.push_back(snap({a.x + t * (b.x - a.x), a.y + t * (b.y - a.y)}));
            layer_points.push_back({(int)g.P.size() - 1, p.region});
        }
    }
    if (o.surface_first > 0) film_caps(g, region_material, o, pairs);
    return pairs;
}


// Device mesh surface layer (2026-12-12).  Genius solves on the process mesh: under the gate its
// first row was 2-6 nm deep (one UCB mesh had no surface node at all) with 135-172 deg triangles in
// the current path, and the drive current of one 0.4 um NMOS spanned 2.3-3.5e-4 A/um across six
// meshes of the same converged doping.  Here every silicon vertex under a thin dielectric barrier
// (an endpoint of a film pair: the gate oxide between silicon and a poly / metal gate) gets rows of
// points along the silicon's inward normal, first row at surface_first, spacings growing by
// surface_growth, down to surface_depth or until a spacing reaches the surface's own vertex
// spacing.  Neighbouring columns form right-angled cells; the points join the film set, so the
// cells are required triangles through Mmg (no obtuse couplings in the inversion layer).
//
// The gate side gets the same rows (2026-12-24, v0.45).  A poly gate had none: Mmg left free points
// 2-4 nm above the film, the conforming pass split the poly's interface edge below each of them, the
// split went through the film's layers and came out as a channel vertex without rows: 4 or 5 of the 20
// channel points of a 100 nm gate, others on every process mesh.  The rows also resolve the depletion
// layer of the poly.
int surface_layer(Geo &g, const std::vector<int> &region_material, const std::vector<Pair> &pairs, const RemeshOptions &o,
                  std::vector<int> &layer, std::unordered_set<uint64_t> &film_reg)
{
    if (o.surface_first <= 0 || pairs.empty()) return 0;
    auto mat = [&](int r) { return r >= 0 && r < (int)region_material.size() ? region_material[r] : -1; };
    std::unordered_map<int, double> end_tox;
    for (const Pair &p : pairs) {
        const double t = dist(g.P[p.v], g.P[p.w]);
        for (int u : {p.v, p.w}) {
            auto it = end_tox.find(u);
            end_tox[u] = (it == end_tox.end()) ? t : std::min(it->second, t);
        }
    }
    std::vector<std::pair<Point, Point>> geom;
    std::vector<std::array<int, 2>> ids;
    for (const LoopRef &l : g.L)
        for (const Seg &s : g.loop_segments(l)) { geom.push_back({g.P[s.a], g.P[s.b]}); ids.push_back({s.a, s.b}); }
    SegGrid grid;
    grid.build(geom);
    const double cos_corner = std::cos(20 * PI / 180);
    int added = 0;
    std::unordered_set<int> done;
    for (const LoopRef &l : g.L) {
        if (mat(l.region) != SI && !(o.surface_poly && mat(l.region) == POLY)) continue;
        const std::vector<Seg> segs = g.loop_segments(l);
        const int n = (int)segs.size();
        auto other = [&](const Seg &s) { const Canon &c = g.C[s.canon]; return c.left == s.region ? c.right : c.left; };
        auto diel = [&](const Seg &s) { const int m = mat(other(s)); return m == SIO2 || m == OXNI; };
        // the silicon next to a gate edge, where the current leaves the channel: rows up to surface_edge past it
        std::unordered_set<int> beside;
        if (mat(l.region) == SI && o.surface_edge > 0)
            for (int k = 0; k < n; ++k) {
                if (!end_tox.count(segs[k].a)) continue;
                double len = 0;
                for (int j = 0; j < n && diel(segs[(k + j) % n]); ++j) {
                    len += dist(g.P[segs[(k + j) % n].a], g.P[segs[(k + j) % n].b]);
                    if (len > o.surface_edge) break;
                    beside.insert(segs[(k + j) % n].b);
                }
                len = 0;
                for (int j = 1; j < n && diel(segs[(k + n - j) % n]); ++j) {
                    len += dist(g.P[segs[(k + n - j) % n].a], g.P[segs[(k + n - j) % n].b]);
                    if (len > o.surface_edge) break;
                    beside.insert(segs[(k + n - j) % n].a);
                }
            }
        for (int k = 0; k < n; ++k) {
            const Seg &in = segs[(k + n - 1) % n], &out = segs[k];
            const int v = out.a;
            if ((!end_tox.count(v) && !beside.count(v)) || !diel(in) || !diel(out) || !done.insert(v).second) continue;
            const Point &pv = g.P[v];
            const Point d1 = unit(pv.x - g.P[in.a].x, pv.y - g.P[in.a].y), d2 = unit(g.P[out.b].x - pv.x, g.P[out.b].y - pv.y);
            if (d1.x * d2.x + d1.y * d2.y < cos_corner) {
                film_reg.insert(dkey(v, l.region));   // a gate's corner: no rows, but its cell with the next row is locked
                continue;
            }
            const Point nr = unit(-d1.y - d2.y, d1.x + d2.x);   // loops have their region on the left
            const double lateral = std::min(dist(g.P[in.a], pv), dist(pv, g.P[out.b]));
            // Scale surface-layer reach to at least 2x the local gate oxide thickness (capped at
            // 250 nm) so thick-oxide / lightly-doped channels (e.g. 70 nm oxide, 4e14 substrate)
            // resolve the full inversion-to-depletion tail without changing thin-oxide CMOS.
            const auto tox_it = end_tox.find(v);
            const double local_tox = (tox_it == end_tox.end()) ? 0.0 : tox_it->second;
            const double max_d = std::min(0.25, std::max(o.surface_depth, 2.0 * local_tox));
            std::vector<double> depth;
            for (double d = o.surface_first, step = o.surface_first; d <= max_d + 1e-12 && step <= lateral;
                 step *= o.surface_growth, d += step)
                depth.push_back(d);
            if (depth.empty()) continue;
            // the column must stay inside the silicon: no boundary segment within reach of it
            const Point end{pv.x + depth.back() * nr.x, pv.y + depth.back() * nr.y};
            bool clear = true;
            grid.query(std::min(pv.x, end.x), std::min(pv.y, end.y), std::max(pv.x, end.x), std::max(pv.y, end.y), [&](int i) {
                if (!clear || ids[i][0] == v || ids[i][1] == v) return;
                if (segments_touch(pv, end, geom[i].first, geom[i].second)) clear = false;
            });
            if (!clear) continue;
            film_reg.insert(dkey(v, l.region));
            for (double d : depth) {
                g.P.push_back(snap({pv.x + d * nr.x, pv.y + d * nr.y}));
                layer.push_back((int)g.P.size() - 1);
                film_reg.insert(dkey((int)g.P.size() - 1, l.region));
                ++added;
            }
        }
    }
    return added;
}

// ---------------------------------------------------------------- thin films over semiconductor
// Thin films aligned to a semiconductor interface (2026-12-10).  A film thinner than half the
// interface's vertex spacing (a 14 nm oxide left by an etch over 2 um silicon columns) whose far
// side has vertices offset from the interface vertices has triangles that see the interface
// edges under 160-170 deg: the conforming pass split the interface every few tens of nm, and
// every new interface vertex fanned through the silicon tensor grid below to nodes a micron
// deep.  Here the far side is made to face the interface vertex for vertex instead: from each
// interface vertex the film is crossed along the normal; a free vertex of the far side near the
// hit is replaced by the hit point (a new point: its values are interpolated), else the hit is
// inserted; free vertices between two aligned ones whose sources are neighbours on the interface
// are removed when the far side is straight there (within tol).  A far side that is itself a
// semiconductor interface (the gate oxide between poly and silicon) is left alone.  The film's cells are then
// rectangles of right triangles, which conform.  The interface itself is never changed, and
// only the geometry within tol.
struct FilmAlign { int moved = 0, inserted = 0, removed = 0; };
FilmAlign align_films(Geo &g, const std::vector<int> &region_material, double tol)
{
    FilmAlign r;
    auto semi = [&](int reg) {
        if (reg < 0 || reg >= (int)region_material.size()) return false;
        const int mat = region_material[reg];
        return mat == SI || mat == POLY;
    };
    std::unordered_map<int, int> uses;
    for (const Canon &c : g.C)
        for (size_t i = 0; i < c.pt.size(); ++i) uses[c.pt[i]] += (i == 0 || i + 1 == c.pt.size()) ? 2 : 1;
    // segments of every region loop, oriented with the region on the left
    std::map<int, std::vector<Seg>> region_segs;
    for (const LoopRef &l : g.L) {
        auto s = g.loop_segments(l);
        auto &v = region_segs[l.region];
        v.insert(v.end(), s.begin(), s.end());
    }
    struct Hit { int canon, idx; double t, dist; int src_canon, src_pos; Point at; };
    std::vector<Hit> hits;
    for (int ci = 0; ci < (int)g.C.size(); ++ci) {
        const Canon &c = g.C[ci];
        if (c.right < 0 || semi(c.left) == semi(c.right)) continue;   // a semiconductor interface with a film region
        const int film = semi(c.left) ? c.right : c.left;
        const double side = film == c.left ? 1 : -1;   // left normal points into c.left
        auto it = region_segs.find(film);
        if (it == region_segs.end()) continue;
        const int n = (int)c.pt.size();
        for (int i = 0; i < n; ++i) {
            const Point &pv = g.P[c.pt[i]];
            Point nr{0, 0};
            double L = 0;
            for (int j : {i - 1, i}) {
                if (j < 0 || j + 1 >= n) continue;
                const Point &a = g.P[c.pt[j]], &b = g.P[c.pt[j + 1]];
                const double len = dist(a, b);
                if (len <= 0) continue;
                nr.x += side * -(b.y - a.y) / len;
                nr.y += side * (b.x - a.x) / len;
                L = std::max(L, len);
            }
            if (i > 0 && i + 1 < n) {   // a corner of the interface: no single normal
                const Point d1 = unit(pv.x - g.P[c.pt[i - 1]].x, pv.y - g.P[c.pt[i - 1]].y);
                const Point d2 = unit(g.P[c.pt[i + 1]].x - pv.x, g.P[c.pt[i + 1]].y - pv.y);
                if (d1.x * d2.x + d1.y * d2.y < std::cos(10 * PI / 180)) continue;
            }
            const double nn = std::hypot(nr.x, nr.y);
            if (nn < 1e-12 || L <= 0) continue;
            nr = {nr.x / nn, nr.y / nn};
            const double reach = 0.5 * L;   // thinner than half the edge: a far vertex can encroach it
            const Point end{pv.x + reach * nr.x, pv.y + reach * nr.y};
            Hit best{-1, -1, 0, 1e300, ci, i, {}};
            for (const Seg &s : it->second) {
                if (s.canon == ci || s.a == c.pt[i] || s.b == c.pt[i]) continue;
                // the far side is never a semiconductor interface (a gate oxide between poly
                // and silicon): its vertices are a tensor grid's columns, not the film's
                if (semi(g.C[s.canon].left) || semi(g.C[s.canon].right)) continue;
                const Point &a = g.P[s.a], &b = g.P[s.b];
                const double rx = end.x - pv.x, ry = end.y - pv.y, dx = b.x - a.x, dy = b.y - a.y;
                const double den = rx * dy - ry * dx;
                if (den == 0) continue;
                const double ax = a.x - pv.x, ay = a.y - pv.y;
                const double sp = (ax * dy - ay * dx) / den, len = std::hypot(dx, dy);
                // a hit within tol of a segment end counts as that end: an interface tilted by
                // 1e-4 um over a 2 um column leans the ray of a chain-end vertex (x = 0, the cell's
                // symmetry wall) 0.1 A past the film corner above it, and the film was not aligned
                const double et = tol / std::max(len, 1e-12);
                const double tp = std::clamp((ax * ry - ay * rx) / den, -et - 1.0, 2.0 + et);
                if (sp <= 1e-9 || sp > 1 || tp < -et || tp > 1 + et) continue;
                // the far side faces the interface (its inward normal against the ray)
                if ((-dy * nr.x + dx * nr.y) / len > -std::cos(20 * PI / 180)) continue;
                if (sp * reach < best.dist) {
                    const double tc = std::clamp(tp, 0.0, 1.0);
                    const Point at{a.x + tc * dx, a.y + tc * dy};
                    // the canon's own direction (loop segments may run against it)
                    best = {s.canon, s.idx, s.rev ? 1 - tc : tc, sp * reach, ci, i, at};
                }
            }
            if (best.canon >= 0) hits.push_back(best);
        }
    }
    if (hits.empty()) return r;
    // per far-side canon: aligned positions after the changes, with their sources
    std::map<int, std::map<int, std::vector<Hit>>> by_seg;   // canon -> segment idx -> hits
    for (const Hit &h : hits) by_seg[h.canon][h.idx].push_back(h);
    std::set<int> aligned_pts;
    std::map<int, std::pair<int, int>> source_of;   // aligned point -> (interface canon, position)
    for (auto &[ck, segs] : by_seg) {
        Canon &D = g.C[ck];
        const std::vector<int> old = D.pt;
        std::vector<char> taken(old.size(), 0);
        std::vector<int> out{old[0]};
        auto free_vertex = [&](int pos) {
            return pos > 0 && pos + 1 < (int)old.size() && uses[old[pos]] == 1 && !taken[pos];
        };
        // a free vertex may move to the hit along the straight far side
        auto straight = [&](int pos) {
            const Point &p = g.P[old[pos - 1]], &q = g.P[old[pos]], &s = g.P[old[pos + 1]];
            return seg_dist(q, p, s) <= tol;
        };
        for (int i = 0; i + 1 < (int)old.size(); ++i) {
            auto it = segs.find(i);
            if (it != segs.end()) {
                auto hs = it->second;
                std::sort(hs.begin(), hs.end(), [](const Hit &x, const Hit &y) { return x.t < y.t; });
                const Point a = g.P[old[i]], b = g.P[old[i + 1]];
                const double len = dist(a, b);
                for (size_t hi = 0; hi < hs.size(); ++hi) {
                    const Hit &h = hs[hi];
                    const Point at = h.at;
                    const double da = h.t * len, db = (1 - h.t) * len;
                    const double match = std::max(2 * kResolutionUm, 0.05 * h.dist);
                    if (da <= match) {
                        aligned_pts.insert(out.back());
                        source_of[out.back()] = {h.src_canon, h.src_pos};
                        if (out.back() == old[i]) taken[i] = 1;
                        continue;
                    }
                    if (db <= match) {
                        const int end_id = taken[i + 1] && D.pt[i + 1] != old[i + 1] ? D.pt[i + 1] : old[i + 1];
                        aligned_pts.insert(end_id);
                        source_of[end_id] = {h.src_canon, h.src_pos};
                        taken[i + 1] = 1;
                        continue;
                    }
                    // move the nearer free end when the far side is straight there (geometry kept);
                    // only move i+1 on the last hit of this segment so later hits cannot land past it
                    const int near = da <= db ? i : i + 1;
                    const double dnear = std::min(da, db);
                    const bool can_move = (near == i) ? (out.back() == old[i]) : (hi + 1 == hs.size());
                    if (dnear <= 0.35 * len && free_vertex(near) && straight(near) && can_move) {
                        g.P.push_back(snap(at));
                        const int id = (int)g.P.size() - 1;
                        if (near == i) out.back() = id;
                        else D.pt[i + 1] = id;   // replaced when the loop reaches it
                        taken[near] = 1;
                        aligned_pts.insert(id);
                        source_of[id] = {h.src_canon, h.src_pos};
                        ++r.moved;
                        continue;
                    }
                    g.P.push_back(snap(at));
                    const int id = (int)g.P.size() - 1;
                    out.push_back(id);
                    aligned_pts.insert(id);
                    source_of[id] = {h.src_canon, h.src_pos};
                    ++r.inserted;
                }
            }
            out.push_back(taken[i + 1] && D.pt[i + 1] != old[i + 1] ? D.pt[i + 1] : old[i + 1]);
        }
        // inserted points must stay ordered along the segment: a moved end replaced in place
        D.pt = out;
        // free vertices between two aligned ones whose sources are neighbours on the interface
        std::vector<int> keep{D.pt[0]};
        int last_aligned = aligned_pts.count(D.pt[0]) ? 0 : -1;
        std::vector<int> pending;   // positions in keep after the last aligned one
        for (int k = 1; k < (int)D.pt.size(); ++k) {
            const int p = D.pt[k];
            if (aligned_pts.count(p) && last_aligned >= 0) {
                const auto sa = source_of[keep[last_aligned]], sb = source_of[p];
                bool drop = sa.first == sb.first && std::abs(sa.second - sb.second) == 1 && !pending.empty();
                for (int q : pending)
                    if (!drop || uses[keep[q]] != 1 || aligned_pts.count(keep[q]) ||
                        seg_dist(g.P[keep[q]], g.P[keep[last_aligned]], g.P[p]) > tol) drop = false;
                if (drop) {
                    r.removed += (int)pending.size();
                    keep.resize(last_aligned + 1);
                }
            }
            keep.push_back(p);
            if (aligned_pts.count(p)) { last_aligned = (int)keep.size() - 1; pending.clear(); }
            else if (last_aligned >= 0) pending.push_back((int)keep.size() - 1);
        }
        D.pt = keep;
    }
    return r;
}

// ---------------------------------------------------------------- working mesh
struct Work {
    std::vector<Point> P;
    std::vector<int> pid;                 // Geo point index, or -1 for points created by Mmg
    std::vector<std::array<int, 3>> T;    // counter-clockwise
    std::vector<int> R;                   // region
    std::vector<char> req;                // fixed film triangle
};

// edges on region boundaries (different regions on both sides, or one side)
std::vector<std::array<int, 2>> constrained_edges(const Work &w)
{
    std::unordered_map<uint64_t, int> first;
    std::vector<std::array<int, 2>> out;
    std::unordered_map<uint64_t, int> count;
    for (int t = 0; t < (int)w.T.size(); ++t)
        for (int k = 0; k < 3; ++k) {
            uint64_t key = ukey(w.T[t][k], w.T[t][(k + 1) % 3]);
            auto it = first.find(key);
            if (it == first.end()) first[key] = w.R[t];
            else if (it->second != w.R[t]) it->second = -1;
            count[key]++;
        }
    for (auto &kv : first)
        if (kv.second == -1 || count[kv.first] == 1) out.push_back({(int)(kv.first >> 32), (int)(kv.first & 0xffffffffu)});
    return out;
}

// extra: additional constraint edges (Geo point pairs) that do not bound
// regions, e.g. the edges of old triangles an update keeps as they are.
// film_reg: set of (Geo point id, region id) pairs belonging to a thin film;
// keying by region prevents a thick region sandwiched between two thin films
// (e.g. 220 nm poly between 8 nm gate oxide and 25 nm TiSi2) from having its
// initial CDT vertical chords locked as required film triangles.
Work triangulate(const Geo &g, const std::vector<int> &layer, const std::unordered_set<uint64_t> *film_reg, const RemeshOptions &o,
                 RemeshReport &rep, const std::vector<std::array<int, 2>> *extra = nullptr)
{
    std::vector<int> local(g.P.size(), -1);
    Work w;
    // points with identical coordinates (possible after snapping to the
    // consumer's coordinate grid) are one vertex
    std::map<std::pair<double, double>, int> at;
    auto use = [&](int p) {
        if (local[p] < 0) {
            auto it = at.find({g.P[p].x, g.P[p].y});
            if (it != at.end()) local[p] = it->second;
            else {
                local[p] = (int)w.P.size();
                at[{g.P[p].x, g.P[p].y}] = local[p];
                w.P.push_back(g.P[p]);
                w.pid.push_back(p);
            }
        }
        return local[p];
    };
    std::vector<CDT::Edge> edges;
    std::unordered_set<uint64_t> fixed;
    for (const Canon &c : g.C)
        for (size_t i = 0; i + 1 < c.pt.size(); ++i) {
            int a = use(c.pt[i]), b = use(c.pt[i + 1]);
            if (a != b && fixed.insert(ukey(a, b)).second) edges.push_back(CDT::Edge(a, b));
        }
    for (int p : layer) use(p);
    if (extra) {
        std::unordered_set<uint64_t> seen;
        for (auto &e : *extra) {
            int a = use(e[0]), b = use(e[1]);
            if (a != b && !fixed.count(ukey(a, b)) && seen.insert(ukey(a, b)).second) edges.push_back(CDT::Edge(a, b));
        }
    }
    CDT::Triangulation<double> cdt(CDT::VertexInsertionOrder::Auto, CDT::IntersectingConstraintEdges::NotAllowed, 0.0);
    std::vector<CDT::V2d<double>> V;
    for (const Point &p : w.P) V.push_back(CDT::V2d<double>(p.x, p.y));
    cdt.insertVertices(V);
    cdt.insertEdges(edges);
    cdt.eraseSuperTriangle();
    if (cdt.vertices.size() != w.P.size()) throw std::runtime_error("CDT changed the vertex set (duplicate points?)");
    std::vector<std::array<int, 3>> T;
    // (2026-12-02, audit C4) CDT's triangles are counter-clockwise by its own predicates on these
    // very coordinates: kept as they are.  Re-orienting by the inexact cross product turned a
    // nearly flat triangle the two disagree on into a fold (overlapping its neighbour); a flat
    // or inverted triangle is left to the float repair / contract checks instead.
    for (const auto &t : cdt.triangles) {
        std::array<int, 3> v{(int)t.vertices[0], (int)t.vertices[1], (int)t.vertices[2]};
        T.push_back(v);
    }
    std::unordered_map<uint64_t, int> dir;   // directed edge -> triangle on its left
    for (int t = 0; t < (int)T.size(); ++t)
        for (int k = 0; k < 3; ++k) dir[dkey(T[t][k], T[t][(k + 1) % 3])] = t;
    std::vector<int> label(T.size(), -1), stack;
    for (const LoopRef &l : g.L)
        for (const Seg &s : g.loop_segments(l)) {
            auto it = dir.find(dkey(local[s.a], local[s.b]));
            if (it == dir.end()) throw std::runtime_error("boundary segment missing from CDT");
            int t = it->second;
            if (label[t] >= 0 && label[t] != l.region) throw std::runtime_error("region labelling conflict");
            if (label[t] < 0) { label[t] = l.region; stack.push_back(t); }
        }
    while (!stack.empty()) {
        int t = stack.back(); stack.pop_back();
        for (int k = 0; k < 3; ++k) {
            int a = T[t][k], b = T[t][(k + 1) % 3];
            if (fixed.count(ukey(a, b))) continue;
            auto it = dir.find(dkey(b, a));
            if (it == dir.end()) continue;
            int n = it->second;
            if (label[n] == label[t]) continue;
            if (label[n] >= 0) throw std::runtime_error("region labelling conflict (unclosed boundary)");
            label[n] = label[t];
            stack.push_back(n);
        }
    }
    const double maxang = o.film_max_angle * PI / 180;
    for (int t = 0; t < (int)T.size(); ++t) {
        if (label[t] < 0) continue;
        w.T.push_back(T[t]);
        w.R.push_back(label[t]);
        bool f = film_reg != nullptr && !film_reg->empty();
        for (int v : T[t]) f = f && film_reg->count(dkey(w.pid[v], label[t]));
        if (f) {
            const Point &a = w.P[T[t][0]], &b = w.P[T[t][1]], &c = w.P[T[t][2]];
            f = std::max({angle_at(a, b, c), angle_at(b, c, a), angle_at(c, a, b)}) <= maxang;
        }
        w.req.push_back(f);
        rep.film_triangles += f;
    }
    // drop points only used by outside triangles (cannot happen for valid input, kept for safety)
    return w;
}

// Exact-coordinate restoration: Mmg rescales coordinates internally, so
// output vertices are matched to input vertices within a small tolerance.
struct PointHash {
    double cell;
    std::unordered_map<uint64_t, std::vector<int>> h;
    const std::vector<Point> *P;
    uint64_t key(long i, long j) const { return ((uint64_t)(uint32_t)i << 32) | (uint32_t)j; }
    PointHash(const std::vector<Point> &pts, double c) : cell(c), P(&pts)
    {
        for (int i = 0; i < (int)pts.size(); ++i) h[key(std::lround(pts[i].x / cell), std::lround(pts[i].y / cell))].push_back(i);
    }
    int find(const Point &p, double tol) const
    {
        long i0 = std::lround(p.x / cell), j0 = std::lround(p.y / cell);
        int best = -1; double bd = tol;
        for (long i = i0 - 1; i <= i0 + 1; ++i)
            for (long j = j0 - 1; j <= j0 + 1; ++j) {
                auto it = h.find(key(i, j));
                if (it == h.end()) continue;
                for (int k : it->second) {
                    double d = dist(p, (*P)[k]);
                    if (d <= bd) { bd = d; best = k; }
                }
            }
        return best;
    }
};

bool run_mmg(Work &w, const SizeField &h, const RemeshOptions &o, RemeshReport &rep)
{
    MMG5_pMesh mesh = nullptr;
    MMG5_pSol met = nullptr;
    MMG2D_Init_mesh(MMG5_ARG_start, MMG5_ARG_ppMesh, &mesh, MMG5_ARG_ppMet, &met, MMG5_ARG_end);
    auto E = constrained_edges(w);
    const int np = (int)w.P.size(), nt = (int)w.T.size(), na = (int)E.size();
    bool ok = MMG2D_Set_meshSize(mesh, np, nt, 0, na) == 1;
    for (int i = 0; ok && i < np; ++i) ok = MMG2D_Set_vertex(mesh, w.P[i].x, w.P[i].y, 0, i + 1) == 1;
    for (int t = 0; ok && t < nt; ++t) {
        ok = MMG2D_Set_triangle(mesh, w.T[t][0] + 1, w.T[t][1] + 1, w.T[t][2] + 1, w.R[t] + 1, t + 1) == 1;
        if (ok && w.req[t]) ok = MMG2D_Set_requiredTriangle(mesh, t + 1) == 1;
    }
    std::vector<char> on_edge(np, 0);
    std::vector<double> bnd_sum(np, 0.0);
    std::vector<int> bnd_cnt(np, 0);
    for (int e = 0; ok && e < na; ++e) {
        ok = MMG2D_Set_edge(mesh, E[e][0] + 1, E[e][1] + 1, 1, e + 1) == 1 && MMG2D_Set_requiredEdge(mesh, e + 1) == 1;
        on_edge[E[e][0]] = on_edge[E[e][1]] = 1;
        const double le = dist(w.P[E[e][0]], w.P[E[e][1]]);
        if (le > 0) {
            bnd_sum[E[e][0]] += le; bnd_cnt[E[e][0]]++;
            bnd_sum[E[e][1]] += le; bnd_cnt[E[e][1]]++;
        }
    }
    for (int i = 0; ok && i < np; ++i)
        if (on_edge[i]) ok = MMG2D_Set_requiredVertex(mesh, i + 1) == 1;
    ok = ok && MMG2D_Set_solSize(mesh, met, MMG5_Vertex, np, MMG5_Scalar) == 1;
    // Boundary-metric compatibility: at a required boundary vertex, a target size much larger
    // than its locked edge length makes Mmg2d connect dozens of fine boundary edges directly
    // to a single far interior vertex (star-burst fans in poly / thick films).  Capping the
    // vertex metric at 1.5x its mean required edge length lets hgrad grade smoothly inward.
    for (int i = 0; ok && i < np; ++i) {
        double hi = h(w.P[i]);
        if (bnd_cnt[i] > 0) {
            const double avg_le = bnd_sum[i] / bnd_cnt[i];
            hi = std::min(hi, std::max(2.0 * h.hmin(), 1.5 * avg_le));
        }
        ok = MMG2D_Set_scalarSol(met, hi, i + 1) == 1;
    }
    ok = ok && MMG2D_Set_iparameter(mesh, met, MMG2D_IPARAM_verbose, o.verbose > 1 ? 1 : -1) == 1;
    ok = ok && MMG2D_Set_iparameter(mesh, met, MMG2D_IPARAM_angle, 0) == 1;
    ok = ok && MMG2D_Set_iparameter(mesh, met, MMG2D_IPARAM_nosurf, 1) == 1;
    ok = ok && MMG2D_Set_dparameter(mesh, met, MMG2D_DPARAM_hmin, h.hmin()) == 1;
    ok = ok && MMG2D_Set_dparameter(mesh, met, MMG2D_DPARAM_hmax, h.hmax()) == 1;
    ok = ok && MMG2D_Set_dparameter(mesh, met, MMG2D_DPARAM_hgrad, o.hgrad) == 1;
    int status = ok ? MMG2D_mmg2dlib(mesh, met) : MMG5_STRONGFAILURE;
    if (status != MMG5_SUCCESS) {
        rep.mmg_failures++;
        rep.notes.push_back(std::string("Mmg2d ") + (status == MMG5_LOWFAILURE ? "low" : "strong") +
                            " failure; mesh kept from the previous stage");
        MMG2D_Free_all(MMG5_ARG_start, MMG5_ARG_ppMesh, &mesh, MMG5_ARG_ppMet, &met, MMG5_ARG_end);
        return false;
    }
    MMG5_int onp, ont, onq, ona;
    MMG2D_Get_meshSize(mesh, &onp, &ont, &onq, &ona);
    double x0 = 1e300, x1 = -1e300, y0 = 1e300, y1 = -1e300;
    for (const Point &p : w.P) { x0 = std::min(x0, p.x); x1 = std::max(x1, p.x); y0 = std::min(y0, p.y); y1 = std::max(y1, p.y); }
    const double tol = 1e-9 * std::max(x1 - x0, y1 - y0);
    PointHash ph(w.P, std::max(tol * 4, 1e-12));
    Work out;
    std::vector<Point> raw;   // Mmg's own coordinates (before snapping to the consumer grid)
    for (MMG5_int i = 0; i < onp; ++i) {
        double x, y; MMG5_int ref; int corner, required;
        MMG2D_Get_vertex(mesh, &x, &y, &ref, &corner, &required);
        raw.push_back({x, y});
        int k = ph.find({x, y}, tol);
        if (k >= 0) { out.P.push_back(w.P[k]); out.pid.push_back(w.pid[k]); }
        else { out.P.push_back(snap({x, y})); out.pid.push_back(-1); }
    }
    for (MMG5_int t = 0; t < ont; ++t) {
        MMG5_int a, b, c, ref; int required;
        MMG2D_Get_triangle(mesh, &a, &b, &c, &ref, &required);
        out.T.push_back({(int)a - 1, (int)b - 1, (int)c - 1});
        out.R.push_back((int)ref - 1);
        out.req.push_back((char)required);
        // (2026-12-02, audit C4) orientation from Mmg's coordinates; a triangle that snapping to
        // the float cm grid flattened or inverted is not swapped (that folded it over its
        // neighbour): merge_rounded_points() below repairs it or rejects this Mmg stage
        auto &v = out.T.back();
        if (cross(raw[v[0]], raw[v[1]], raw[v[2]]) < 0) std::swap(v[1], v[2]);
    }
    MMG2D_Free_all(MMG5_ARG_start, MMG5_ARG_ppMesh, &mesh, MMG5_ARG_ppMet, &met, MMG5_ARG_end);
    int merged = 0;
    const int snapped_bad = merge_rounded_points(out.P, out.pid, out.T, out.R, out.req, positive, merged);
    if (merged) rep.notes.push_back("Mmg2d: " + std::to_string(merged) + " points merged on the float cm grid");
    if (snapped_bad) {
        rep.notes.push_back("Mmg2d: " + std::to_string(snapped_bad) +
                            " triangles not positive on the float cm grid; mesh kept from the previous stage");
        rep.mmg_failures++;
        return false;
    }
    // every required edge must have survived exactly
    std::unordered_set<uint64_t> have;
    for (auto &t : out.T)
        for (int k = 0; k < 3; ++k) {
            int a = out.pid[t[k]], b = out.pid[t[(k + 1) % 3]];
            if (a >= 0 && b >= 0) have.insert(ukey(a, b));
        }
    for (auto &e : E)
        if (!have.count(ukey(w.pid[e[0]], w.pid[e[1]]))) {
            rep.notes.push_back("Mmg2d lost a required edge; mesh kept from the previous stage");
            rep.mmg_failures++;
            return false;
        }
    w = std::move(out);
    return true;
}

// Lawson flips of non-Delaunay edges inside regions.
using Triple = std::array<int, 3>;   // sorted Geo point indices of a triangle
Triple triple_of(const Work &w, int t)
{
    Triple k{w.pid[w.T[t][0]], w.pid[w.T[t][1]], w.pid[w.T[t][2]]};
    std::sort(k.begin(), k.end());
    return k;
}

// keep: triangles (Geo triples) whose shared edges are never flipped
int delaunay_flips(Work &w, const std::set<Triple> *keep = nullptr)
{
    int total = 0;
    for (int pass = 0; pass < 200; ++pass) {
        std::unordered_map<uint64_t, std::pair<int, int>> dir;   // directed edge -> (triangle, local index of edge start)
        for (int t = 0; t < (int)w.T.size(); ++t)
            for (int k = 0; k < 3; ++k) dir[dkey(w.T[t][k], w.T[t][(k + 1) % 3])] = {t, k};
        std::vector<char> touched(w.T.size(), 0);
        int flips = 0;
        for (int t = 0; t < (int)w.T.size(); ++t) {
            if (touched[t]) continue;
            for (int k = 0; k < 3 && !touched[t]; ++k) {
                int a = w.T[t][k], b = w.T[t][(k + 1) % 3], c = w.T[t][(k + 2) % 3];
                auto it = dir.find(dkey(b, a));
                if (it == dir.end()) continue;
                int u = it->second.first;
                if (touched[u] || w.R[u] != w.R[t]) continue;
                if (keep && keep->count(triple_of(w, t)) && keep->count(triple_of(w, u))) continue;
                int d = w.T[u][(it->second.second + 2) % 3];
                double ac = angle_at(w.P[c], w.P[a], w.P[b]), ad = angle_at(w.P[d], w.P[b], w.P[a]);
                if (ac + ad <= PI + 1e-9) continue;
                if (cross(w.P[a], w.P[d], w.P[c]) <= 0 || cross(w.P[d], w.P[b], w.P[c]) <= 0) continue;
                w.T[t] = {a, d, c};
                w.T[u] = {d, b, c};
                char rq = (char)(w.req[t] && w.req[u]);
                w.req[t] = w.req[u] = rq;
                touched[t] = touched[u] = 1;
                ++flips;
            }
        }
        total += flips;
        if (!flips) break;
    }
    return total;
}

// Region-boundary edges (as Geo point pairs) with an opposite angle above the limit.
std::vector<std::pair<int, int>> encroached(const Work &w, double limit_deg)
{
    std::unordered_set<uint64_t> con;
    for (auto &e : constrained_edges(w)) con.insert(ukey(e[0], e[1]));
    const double lim = limit_deg * PI / 180;
    std::set<std::pair<int, int>> out;
    for (int t = 0; t < (int)w.T.size(); ++t)
        for (int k = 0; k < 3; ++k) {
            int a = w.T[t][k], b = w.T[t][(k + 1) % 3], c = w.T[t][(k + 2) % 3];
            if (!con.count(ukey(a, b))) continue;
            if (angle_at(w.P[c], w.P[a], w.P[b]) <= lim) continue;
            int pa = w.pid[a], pb = w.pid[b];
            if (pa >= 0 && pb >= 0) out.insert({std::min(pa, pb), std::max(pa, pb)});
        }
    return {out.begin(), out.end()};
}

// One round of local encroachment repair (Ruppert): every region-boundary
// edge with an opposite angle above the limit is split at the foot of the
// perpendicular from that apex (inner 60 % of the edge, else midpoint) in the
// working mesh (both adjacent triangles split) and in its chain.  Returns the
// number of splits.
// Ruppert does not terminate near small input angles (the same edges are
// halved down to rounding); no split creates edges shorter than min_len.
// allow(pa, pb, apex, region): optional filter on the Geo points of the edge, its apex and the region of the encroached triangle
using SplitFilter = std::function<bool(int, int, int, int)>;
int split_encroached(Work &w, Geo &g, double limit_deg, double min_len, const SplitFilter &allow = nullptr, bool shells = false)
{
    std::unordered_set<uint64_t> con;
    std::unordered_map<int, std::vector<int>> cnb;   // boundary-edge neighbours of a vertex
    for (auto &e : constrained_edges(w)) {
        con.insert(ukey(e[0], e[1]));
        cnb[e[0]].push_back(e[1]);
        cnb[e[1]].push_back(e[0]);
    }
    // vertex v, where edge (v, o) meets another boundary edge below 60 deg
    auto small_corner = [&](int v, int o) {
        auto it = cnb.find(v);
        if (it == cnb.end()) return false;
        for (int x : it->second)
            if (x != o && angle_at(w.P[v], w.P[o], w.P[x]) < PI / 3) return true;
        return false;
    };
    // the shortest other boundary edge (v, x) of such a corner that cannot be
    // split (shorter than 2 min_len): its length is the corner's shell radius
    auto fixed_radius = [&](int v, int o) {
        double r = 0;
        auto it = cnb.find(v);
        if (it == cnb.end()) return r;
        for (int x : it->second) {
            if (x == o || angle_at(w.P[v], w.P[o], w.P[x]) >= PI / 3) continue;
            const double l = dist(w.P[v], w.P[x]);
            if (l < 2 * min_len && (r == 0 || l < r)) r = l;
        }
        return r;
    };
    std::unordered_map<uint64_t, std::pair<int, int>> dir;
    for (int t = 0; t < (int)w.T.size(); ++t)
        for (int k = 0; k < 3; ++k) dir[dkey(w.T[t][k], w.T[t][(k + 1) % 3])] = {t, k};
    const double lim = limit_deg * PI / 180;
    std::vector<char> touched(w.T.size(), 0);
    std::map<std::pair<int, int>, int> chain_split;   // (pa, pb) sorted -> new Geo point
    int n = 0;
    const int nt0 = (int)w.T.size();
    for (int t = 0; t < nt0; ++t)
        for (int k = 0; k < 3; ++k) {
            if (touched[t]) break;
            int a = w.T[t][k], b = w.T[t][(k + 1) % 3], c = w.T[t][(k + 2) % 3];
            if (!con.count(ukey(a, b)) || angle_at(w.P[c], w.P[a], w.P[b]) <= lim) continue;
            int pa = w.pid[a], pb = w.pid[b];
            if (pa < 0 || pb < 0) continue;
            if (allow && !allow(pa, pb, w.pid[c], w.R[t])) continue;
            auto other = dir.find(dkey(b, a));
            if (other != dir.end() && touched[other->second.first]) continue;
            if (dist(w.P[a], w.P[b]) < 2 * min_len) continue;   // no piece below min_len (sub-resolution: the weld's job)
            // split at the foot of the perpendicular from the encroaching
            // apex (clamped to the inner 60 %), not at the midpoint: the
            // apex then sees two near-right angles and is resolved by one
            // split.  A midpoint split leaves an apex close below a long
            // edge encroaching one half again, and the edge is halved down
            // to the apex's distance (a fan of needles on the other side:
            // LOCOS, silicon grid columns under the moving interface).
            const double ex = w.P[b].x - w.P[a].x, ey = w.P[b].y - w.P[a].y, L2 = ex * ex + ey * ey;
            double s = std::clamp(((w.P[c].x - w.P[a].x) * ex + (w.P[c].y - w.P[a].y) * ey) / L2, 0.2, 0.8);
            if (std::min(s, 1 - s) * std::sqrt(L2) < min_len) s = 0.5;
            // M1.4 termination near small angles (Ruppert/Shewchuk concentric
            // shells): an edge at a vertex where two boundary edges meet below
            // 60 deg is split at a power-of-two distance from that vertex, so
            // that both edges of the corner are cut at the same radii and the
            // corner's triangles become isosceles instead of being split
            // forever against each other.
            if (shells) {
                const bool ca = small_corner(a, b), cb = small_corner(b, a);
                if (ca != cb) {
                    const double L = std::sqrt(L2), unit = 1e-6;
                    double d = unit * std::exp2(std::round(std::log2(0.5 * L / unit)));
                    // the other edge of the corner cannot be cut at a shell radius: cut
                    // this one at that edge's length (isosceles corner triangle)
                    if (const double r = fixed_radius(ca ? a : b, ca ? b : a); r > 0 && r < L - min_len) d = r;
                    s = ca ? d / L : 1 - d / L;
                    if (std::min(s, 1 - s) * L < min_len) s = 0.5;   // never a piece below min_len
                } else if (ca) {
                    s = 0.5;
                }
            }
            Point mid = snap({w.P[a].x + s * ex, w.P[a].y + s * ey});
            {   // (2026-12-02, audit C4) the snapped split point must leave positive triangles on
                // both sides and no edge to the apex below min_len (an apex that close to the
                // edge is a gap event, not an encroachment a split resolves)
                bool ok = positive(w.P[a], mid, w.P[c]) && positive(mid, w.P[b], w.P[c]) && dist(mid, w.P[c]) >= min_len;
                if (ok && other != dir.end()) {
                    const int u = other->second.first, j = other->second.second;
                    const int d = w.T[u][(j + 2) % 3];
                    ok = positive(w.P[b], mid, w.P[d]) && positive(mid, w.P[a], w.P[d]) && dist(mid, w.P[d]) >= min_len;
                }
                if (!ok) continue;
            }
            g.P.push_back(mid);
            int m = (int)w.P.size();
            w.P.push_back(mid);
            w.pid.push_back((int)g.P.size() - 1);
            chain_split[{std::min(pa, pb), std::max(pa, pb)}] = (int)g.P.size() - 1;
            auto split = [&](int tri, int x, int y, int z) {   // triangle (x, y, z) with edge x->y
                w.T[tri] = {x, m, z};
                w.T.push_back({m, y, z});
                w.R.push_back(w.R[tri]);
                w.req.push_back(w.req[tri]);
                touched[tri] = 1;
                touched.push_back(1);
            };
            split(t, a, b, c);
            if (other != dir.end()) {
                int u = other->second.first, j = other->second.second;
                split(u, w.T[u][j], w.T[u][(j + 1) % 3], w.T[u][(j + 2) % 3]);
            }
            ++n;
        }
    for (Canon &c : g.C) {
        std::vector<int> out{c.pt[0]};
        for (size_t i = 0; i + 1 < c.pt.size(); ++i) {
            auto it = chain_split.find({std::min(c.pt[i], c.pt[i + 1]), std::max(c.pt[i], c.pt[i + 1])});
            if (it != chain_split.end()) out.push_back(it->second);
            out.push_back(c.pt[i + 1]);
        }
        c.pt = out;
    }
    return n;
}

// M1.4: boundary-conforming Delaunay per region, the core's mesh invariant
// with one owner.  Every edge inside a region is locally Delaunay (Lawson
// flips) and no boundary or interface edge is seen from its opposite vertex
// under more than limit_deg (encroachment splits at the perpendicular foot,
// concentric shells at small corners).  Together: no negative box coupling,
// whatever produced the encroachment (the core's own steps, SUPREM's motion,
// thin films of the input grid: their two sides get paired vertices, since
// each split lands at the foot of the vertex opposite).  Stops at min_len
// (features below it are events) and after max_splits; residual: boundary
// edges still encroached.
struct Conform { int splits = 0, flips = 0, residual = 0; std::string detail; };
Conform conform(Work &w, Geo &g, double limit_deg, double min_len, int max_splits)
{
    Conform r;
    r.flips += delaunay_flips(w);
    for (int round = 0; round < 400 && r.splits < max_splits; ++round) {
        const int n = split_encroached(w, g, limit_deg, min_len, nullptr, true);
        if (!n) break;
        r.splits += n;
        r.flips += delaunay_flips(w);
    }
    r.residual = (int)encroached(w, limit_deg).size();
    if (r.residual) {   // diagnosis: the first residual edge
        std::unordered_set<uint64_t> con;
        std::unordered_set<int> onchain;
        for (auto &e : constrained_edges(w)) { con.insert(ukey(e[0], e[1])); onchain.insert(e[0]); onchain.insert(e[1]); }
        const double lim = limit_deg * PI / 180;
        for (int t = 0; t < (int)w.T.size() && r.detail.empty(); ++t)
            for (int k = 0; k < 3; ++k) {
                int a = w.T[t][k], b = w.T[t][(k + 1) % 3], c = w.T[t][(k + 2) % 3];
                if (!con.count(ukey(a, b))) continue;
                const double ang = angle_at(w.P[c], w.P[a], w.P[b]);
                if (ang <= lim) continue;
                char buf[256];
                std::snprintf(buf, sizeof buf, "residual edge (%.6f,%.6f)-(%.6f,%.6f) length %.3g um, apex (%.6f,%.6f) %s at %.2f deg, region %d",
                              w.P[a].x, w.P[a].y, w.P[b].x, w.P[b].y, dist(w.P[a], w.P[b]), w.P[c].x, w.P[c].y,
                              onchain.count(c) ? "on a chain" : "interior", ang * 180 / PI, w.R[t]);
                r.detail = buf;
                break;
            }
    }
    return r;
}

Mesh assemble(const Mesh &old, const Geo &g, const Work &w, RemeshReport &rep)
{
    Mesh m;
    m.version = old.version; m.dim = old.dim; m.nvrt = old.nvrt; m.nedg = old.nedg;
    m.has_model = old.has_model; m.orientation = old.orientation; m.last_temperature = old.last_temperature;
    m.implanted = old.implanted; m.trailer = old.trailer; m.species = old.species;
    m.region_material = old.region_material;
    m.point = w.P;
    std::unordered_map<uint64_t, int> code;   // Geo segment -> boundary code
    for (const Canon &c : g.C)
        if (c.right < 0)
            for (size_t i = 0; i + 1 < c.pt.size(); ++i) code[ukey(c.pt[i], c.pt[i + 1])] = c.right;
    std::unordered_map<uint64_t, int> dir;
    for (int t = 0; t < (int)w.T.size(); ++t)
        for (int k = 0; k < 3; ++k) dir[dkey(w.T[t][k], w.T[t][(k + 1) % 3])] = t;
    int missing = 0;
    for (int t = 0; t < (int)w.T.size(); ++t) {
        Triangle tr;
        tr.region = w.R[t];
        for (int k = 0; k < 3; ++k) tr.v[k] = w.T[t][k];
        for (int j = 0; j < 3; ++j) {   // face j is opposite v[j]: edge v[j+1] -> v[j+2]
            int a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3];
            auto it = dir.find(dkey(b, a));
            if (it != dir.end()) { tr.nb[j] = it->second; continue; }
            auto c = (w.pid[a] >= 0 && w.pid[b] >= 0) ? code.find(ukey(w.pid[a], w.pid[b])) : code.end();
            if (c == code.end()) { tr.nb[j] = BC_OFFSET; ++missing; }
            else tr.nb[j] = c->second;
        }
        m.triangle.push_back(tr);
    }
    if (missing) rep.notes.push_back(std::to_string(missing) + " boundary faces without a boundary code");
    std::set<std::pair<int, int>> nodes;
    for (const Triangle &t : m.triangle)
        for (int k = 0; k < 3; ++k) {
            nodes.insert({t.v[k], m.region_material[t.region]});
            if (t.nb[k] == EXPOSED || t.nb[k] == BACKSIDE) {   // SUPREM: gas node on surface and backside points
                nodes.insert({t.v[(k + 1) % 3], GAS});
                nodes.insert({t.v[(k + 2) % 3], GAS});
            }
        }
    for (auto &[p, mat] : nodes) m.node.push_back({p, mat, std::vector<double>(m.species.size(), 0.0)});
    m.rebuild_index();
    return m;
}

}  // namespace

// ---------------------------------------------------------------- public API

Quality measure_quality(const Mesh &m)
{
    Quality q;
    q.points = (int)m.point.size();
    q.triangles = (int)m.triangle.size();
    std::map<std::pair<uint64_t, int>, double> coupling;   // (edge, region) -> sum of cot / 2
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        const Triangle &tr = m.triangle[t];
        double mn = PI, mx = 0;
        for (int k = 0; k < 3; ++k) {
            const Point &a = m.point[tr.v[k]], &b = m.point[tr.v[(k + 1) % 3]], &c = m.point[tr.v[(k + 2) % 3]];
            double ang = angle_at(a, b, c);
            mn = std::min(mn, ang); mx = std::max(mx, ang);
            coupling[{ukey(tr.v[(k + 1) % 3], tr.v[(k + 2) % 3]), tr.region}] += 0.5 / std::tan(ang);
            int nb = tr.nb[k];
            bool region_boundary = nb < 0 || m.triangle[nb].region != tr.region;
            if (region_boundary && ang > 90.5 * PI / 180) q.obtuse_boundary++;
        }
        q.min_angle = std::min(q.min_angle, mn * 180 / PI);
        q.max_angle = std::max(q.max_angle, mx * 180 / PI);
        q.below_20 += mn < 20 * PI / 180;
        q.below_10 += mn < 10 * PI / 180;
        q.above_120 += mx > 120 * PI / 180;
    }
    // couplings are normalised per edge length: cot sum / 2 is dimensionless
    for (auto &kv : coupling) {
        q.negative_couplings += kv.second < -1e-9;
        q.significant_negative += kv.second < -0.01;
        q.worst_coupling = std::min(q.worst_coupling, kv.second);
    }
    return q;
}

std::string format_quality(const Quality &q)
{
    char buf[512];
    std::snprintf(buf, sizeof buf,
                  "points %d triangles %d | min angle %.2f max angle %.2f | <20deg %d <10deg %d >120deg %d | "
                  "negative couplings %d | obtuse boundary edges %d | couplings < -0.01: %d worst %.3g",
                  q.points, q.triangles, q.min_angle, q.max_angle, q.below_20, q.below_10, q.above_120,
                  q.negative_couplings, q.obtuse_boundary, q.significant_negative, q.worst_coupling);
    return buf;
}

Mesh remesh(const Mesh &m, const RemeshOptions &o, RemeshReport &rep, const SizeField *size)
{
    struct Grid {
        bool old;
        explicit Grid(bool f) : old(g_float_cm) { g_float_cm = f; }
        ~Grid() { g_float_cm = old; }
    } grid_guard(o.float_cm_grid);
    std::vector<std::string> problems;
    Brep b = extract_brep(m, problems);
    auto bad = check_brep(m, b);
    bad.insert(bad.begin(), problems.begin(), problems.end());
    if (!bad.empty()) throw std::runtime_error("input B-rep invalid: " + bad.front());
    std::unique_ptr<SizeField> own;
    if (!size) {
        own = std::make_unique<SizeField>(m, o.size_mode == "min" ? SizeField::FINEST : o.size_mode == "area_si" ? SizeField::AREA_SI : SizeField::AREA, o.scale,
                                          o.hmin, o.hmax);
        if (o.material_aware) {
            const double floor = o.solution_floor > 0 ? o.solution_floor : o.si_floor;
            const int n = own->rebuild_material_aware(o.solution_decades, std::max(floor, o.hmin), o.film_across,
                                                      o.film_floor, o.film_thin, o.si_surface);
            rep.notes.push_back("material-aware size field (" + std::to_string(n) + " non-silicon points by thickness)");
        } else {
            if (o.coarsen_factor > 1 && o.solution_decades > 0) own->coarsen_to_solution(o.solution_decades, o.coarsen_factor);
            own->adapt_to_solution(o.solution_decades, o.solution_floor);
        }
        own->adapt_to_potential(o.device_dpsi);
        if (o.keep_chains && o.boundary_space > 0) own->coarsen_boundaries(o.boundary_space);
        if (o.max_points > 0) {
            const double est0 = own->estimate_points();
            if (est0 > 0.92 * o.max_points) {
                const double mult = own->enforce_point_budget(0.92 * o.max_points);
                rep.notes.push_back("point budget " + std::to_string((int)o.max_points) + " (est " +
                                    std::to_string((int)est0) + " -> " + std::to_string((int)own->estimate_points()) +
                                    ", x" + std::to_string(mult) + ")");
            }
        }
        size = own.get();
    }
    const SizeField &h = *size;
    Geo g = build_geo(m, b);
    if (!o.keep_chains) {
        rep.coarsened = coarsen_chains(g, h, o.coarsen_tol, rep, o.coarsen_rel);
        refine_chains(g, h);
    } else if (o.boundary_space > 0) {
        rep.coarsened = coarsen_chains(g, h, o.boundary_tol, rep, 0, true);
        const int added = lattice_chains(g, h, o.boundary_space, &m.region_material,
                                         o.surface_first > 0 ? 0.30 : 0.0);
        rep.notes.push_back("device boundaries: " + std::to_string(rep.coarsened) + " points replaced by " + std::to_string(added));
    }
    std::vector<std::pair<int, int>> layer_reg;
    std::vector<Pair> pairs = film_pairs(g, m.region_material, o, layer_reg);
    rep.film_pairs = (int)pairs.size();
    rep.film_points = (int)layer_reg.size();
    std::vector<int> layer;
    layer.reserve(layer_reg.size());
    std::unordered_set<uint64_t> film_reg;
    for (const Pair &p : pairs) {
        film_reg.insert(dkey(p.v, p.region));
        film_reg.insert(dkey(p.w, p.region));
    }
    for (auto [p, r] : layer_reg) {
        layer.push_back(p);
        film_reg.insert(dkey(p, r));
    }
    if (o.surface_first > 0) {
        const int sl = surface_layer(g, m.region_material, pairs, o, layer, film_reg);
        rep.notes.push_back("device surface layer: " + std::to_string(sl) + " points");
    }
    Work w = triangulate(g, layer, &film_reg, o, rep);
    if (o.mmg)
        for (int pass = 0; pass < o.mmg_passes; ++pass)
            if (!run_mmg(w, h, o, rep)) { rep.refined = pass > 0; break; }
    {
        const Conform c = conform(w, g, o.conform_angle, o.min_split_length, std::max(1000, (int)w.P.size()));
        rep.encroach_splits += c.splits;
        rep.flips += c.flips;
        if (c.residual) rep.notes.push_back(std::to_string(c.residual) + " boundary edges still above the conforming angle");
    }
    rep.chain_points = 0;
    for (const Canon &c : g.C) rep.chain_points += (int)c.pt.size() - 1;
    return assemble(m, g, w, rep);
}

std::vector<std::string> compare_geometry(const Mesh &before, const Mesh &after, double tol, size_t max_reports)
{
    std::vector<std::string> bad;
    auto report = [&](const std::string &s) { if (bad.size() < max_reports) bad.push_back(s); };
    if (before.region_material != after.region_material) report("region list differs");
    std::vector<std::string> pr;
    Brep b0 = extract_brep(before, pr), b1 = extract_brep(after, pr);
    std::vector<double> a0(before.region_material.size(), 0), a1(after.region_material.size(), 0),
        perim(before.region_material.size(), 0);
    for (int t = 0; t < (int)before.triangle.size(); ++t) a0[before.triangle[t].region] += 0.5 * orient2(before, t);
    for (int t = 0; t < (int)after.triangle.size(); ++t)
        if (after.triangle[t].region < (int)a1.size()) a1[after.triangle[t].region] += 0.5 * orient2(after, t);
    auto segs = [](const Mesh &m, const Brep &b, std::vector<std::pair<Point, Point>> &seg,
                   std::set<std::pair<double, double>> &pts, std::vector<double> *per) {
        for (const Loop &L : b.loop)
            for (size_t i = 0; i < L.point.size(); ++i) {
                const Point &p = m.point[L.point[i]], &q = m.point[L.point[(i + 1) % L.point.size()]];
                pts.insert({p.x, p.y});
                seg.push_back({p, q});
                if (per) (*per)[L.region] += dist(p, q);
            }
    };
    std::vector<std::pair<Point, Point>> s0, s1;
    std::set<std::pair<double, double>> p0, p1;
    segs(before, b0, s0, p0, &perim);
    segs(after, b1, s1, p1, nullptr);
    for (size_t r = 0; r < std::min(a0.size(), a1.size()); ++r)
        if (std::fabs(a0[r] - a1[r]) > 1e-12 * std::max(1.0, std::fabs(a0[r])) + 1e-15 + tol * perim[r])
            report("region " + std::to_string(r + 1) + " area " + std::to_string(a0[r]) + " -> " + std::to_string(a1[r]));
    // two-sided Hausdorff distance between the boundaries (vertex to segment)
    auto check = [&](const std::set<std::pair<double, double>> &pts, const std::set<std::pair<double, double>> &exact,
                     const std::vector<std::pair<Point, Point>> &seg, const char *what) {
        SegGrid grid;
        grid.build(seg);
        const double lim = tol + 1e-10, box = lim + 1e-9;
        for (auto &p : pts) {
            if (exact.count(p)) continue;
            Point x{p.first, p.second};
            double best = 1e300;
            grid.query(x.x - box, x.y - box, x.x + box, x.y + box,
                       [&](int i) { best = std::min(best, seg_dist(x, seg[i].first, seg[i].second)); });
            if (best > lim) report(std::string(what) + " boundary vertex (" + std::to_string(x.x) + ", " +
                                   std::to_string(x.y) + ") is " + std::to_string(best) + " um off the other boundary");
        }
    };
    check(p1, p0, s0, "new");
    check(p0, p1, s1, "old");
    return bad;
}

std::vector<std::string> check_gas_nodes(const Mesh &m, size_t max_reports)
{
    std::vector<std::string> bad;
    std::set<int> exposed, gas;
    for (const Triangle &t : m.triangle)
        for (int j = 0; j < 3; ++j)
            if (t.nb[j] == EXPOSED || t.nb[j] == BACKSIDE) { exposed.insert(t.v[(j + 1) % 3]); exposed.insert(t.v[(j + 2) % 3]); }
    for (const Node &n : m.node)
        if (n.material == GAS) gas.insert(n.point);
    for (int p : exposed)
        if (!gas.count(p) && bad.size() < max_reports) bad.push_back("exposed/backside point " + std::to_string(p + 1) + " has no gas node");
    for (int p : gas)
        if (!exposed.count(p) && bad.size() < max_reports) bad.push_back("gas node at a point neither exposed nor backside " + std::to_string(p + 1));
    return bad;
}

}  // namespace suprem_core

namespace suprem_core {
namespace {

// Bucket hash of points that grows while points are added.
struct RowHash {
    double cell;
    std::unordered_map<int64_t, std::vector<int>> b;
    std::vector<Point> at;
    explicit RowHash(double c) : cell(c) {}
    int64_t key(long i, long j) const { return (int64_t)i * 4000037LL + j; }
    void add(int id, const Point &p)
    {
        if ((int)at.size() <= id) at.resize(id + 1);
        at[id] = p;
        b[key(std::lround(std::floor(p.x / cell)), std::lround(std::floor(p.y / cell)))].push_back(id);
    }
    template <class F> void query(const Point &x, double r, F f) const
    {
        long i0 = std::lround(std::floor((x.x - r) / cell)), i1 = std::lround(std::floor((x.x + r) / cell));
        long j0 = std::lround(std::floor((x.y - r) / cell)), j1 = std::lround(std::floor((x.y + r) / cell));
        for (long i = i0; i <= i1; ++i)
            for (long j = j0; j <= j1; ++j)
                if (auto it = b.find(key(i, j)); it != b.end())
                    for (int id : it->second) f(id);
    }
};

// M1 interface boundary layer (UpdateOptions::interface_h): the interfaces
// between a consumed material (silicon, poly) and oxide, with the normal into
// the consumed material, and the row structure below them.
class Interface {
  public:
    struct Near {
        double d = 0, hn = 0, ht = 0;
        Point n{0, 0}, t{0, 0};
        double metric(const Point &a, const Point &b) const
        {
            const double dx = b.x - a.x, dy = b.y - a.y;
            return std::hypot((dx * n.x + dy * n.y) / hn, (dx * t.x + dy * t.y) / ht);
        }
    };
    struct Vertex { int p; Point n; int region; double ht; double adv = 0; };   // adv: look-ahead clearance (update_mesh)

    Interface(const Geo &g, const Mesh &m, const UpdateOptions &o, std::function<double(const Point &, int)> fine)
        : m_(m), o_(o), fine_(std::move(fine)), loc_(m)
    {
        if (o.interface_h <= 0) return;
        cap_ = 5 * std::max(o.interface_depth, o.interface_h);
        auto consumed = [&](int mat) { return mat == SI || mat == POLY; };
        for (const Canon &c : g.C) {
            const int ml = m.region_material[c.left], mr = c.right >= 0 ? m.region_material[c.right] : -1;
            int region = -1;
            if (consumed(ml) && mr == SIO2) region = c.left;
            else if (consumed(mr) && ml == SIO2) region = c.right;
            if (region < 0 || c.pt.size() < 2) continue;
            const size_t first = seg_.size();
            size_t longest = first;
            for (size_t i = 0; i + 1 < c.pt.size(); ++i) {
                const Point a = g.P[c.pt[i]], b = g.P[c.pt[i + 1]];
                const double len = dist(a, b);
                if (len <= 0) continue;
                const Point t{(b.x - a.x) / len, (b.y - a.y) / len};
                const Point nl{-t.y, t.x};
                const double s = region == c.left ? 1 : -1;
                seg_.push_back({a, b, {s * nl.x, s * nl.y}, t, len, region, c.pt[i], c.pt[i + 1]});
                if (len > seg_[longest].len) longest = seg_.size() - 1;
            }
            if (seg_.size() == first) continue;
            // orientation check on the longest segment (the left/right convention is not trusted blindly)
            const S &L = seg_[longest];
            const double e = std::min(0.25 * L.len, 1e-4);
            const Point mid{0.5 * (L.a.x + L.b.x), 0.5 * (L.a.y + L.b.y)};
            if (region_at({mid.x + e * L.n.x, mid.y + e * L.n.y}) != region &&
                region_at({mid.x - e * L.n.x, mid.y - e * L.n.y}) == region)
                for (size_t k = first; k < seg_.size(); ++k) seg_[k].n = {-seg_[k].n.x, -seg_[k].n.y};
            // vertices: all but the chain ends (junctions), unless the chain is closed
            const bool closed = c.pt.front() == c.pt.back();
            const size_t ns = seg_.size() - first;
            if (!closed) {   // chain ends: junctions with the other boundaries of the region
                ends_.push_back({seg_[first].p, seg_[first].n, region, seg_[first].len});
                ends_.push_back({seg_.back().q, seg_.back().n, region, seg_.back().len});
            }
            for (size_t k = 0; k < ns; ++k) {
                const size_t prev = k > 0 ? first + k - 1 : (closed ? seg_.size() - 1 : SIZE_MAX);
                if (prev == SIZE_MAX) continue;
                const S &s0 = seg_[prev], &s1 = seg_[first + k];
                if (s0.q != s1.p) continue;   // a zero-length segment was skipped
                Point n{s0.n.x + s1.n.x, s0.n.y + s1.n.y};
                const double nn = std::hypot(n.x, n.y);
                if (nn < 1e-6) continue;
                vert_.push_back({s1.p, {n.x / nn, n.y / nn}, region, 0.5 * (s0.len + s1.len)});
            }
        }
        std::vector<std::pair<Point, Point>> s;
        for (const S &x : seg_) s.push_back({x.a, x.b});
        grid_.build(s);
    }
    bool active() const { return !seg_.empty(); }
    const std::vector<Vertex> &vertices() const { return vert_; }
    const std::vector<Vertex> &ends() const { return ends_; }
    // the old triangle at x (-1: outside)
    int old_triangle(const Point &x) const
    {
        double bary[3];
        return loc_.locate(x, bary);
    }
    // x inside one of the interface segments (a chain vertex created after
    // construction, e.g. by an encroachment split): its column direction
    bool vertex_at(const Point &x, Vertex &v) const
    {
        const double e = 1e-9;
        bool found = false;
        grid_.query(x.x - e, x.y - e, x.x + e, x.y + e, [&](int k) {
            const S &q = seg_[k];
            if (found || seg_dist(x, q.a, q.b) > e || dist(x, q.a) <= e || dist(x, q.b) <= e) return;
            v = {-1, q.n, q.region, std::max(dist(x, q.a), dist(x, q.b))};
            found = true;
        });
        return found;
    }

    int region_at(const Point &x) const
    {
        double bary[3];
        const int t = loc_.locate(x, bary);
        if (t < 0 || std::min({bary[0], bary[1], bary[2]}) < -1e-9) return -1;
        return m_.triangle[t].region;
    }
    // normal spacing at depth d below the interface (hf: the material's own size there)
    double hn(double d, double hf) const
    {
        const double h0 = o_.interface_h;
        if (d <= o_.interface_depth) return h0;
        return std::min(std::max(hf, h0), h0 + (o_.interface_growth - 1) * (d - o_.interface_depth));
    }
    // x in the layer zone of an interface of its own region
    bool zone(const Point &x, int region, Near &z) const
    {
        if (seg_.empty() || region < 0) return false;
        double best = 1e300;
        const S *bs = nullptr;
        grid_.query(x.x - cap_, x.y - cap_, x.x + cap_, x.y + cap_, [&](int k) {
            if (seg_[k].region != region) return;
            const double d = seg_dist(x, seg_[k].a, seg_[k].b);
            if (d < best) { best = d; bs = &seg_[k]; }
        });
        if (!bs || best >= cap_) return false;
        // the same depth as the columns reach (rows()), also where the
        // material is already as fine as the layer: every point of the zone
        // is a target or is removed, never left to the isotropic rule
        const double hf = fine_(x, region);
        if (best > end(hf)) return false;
        z.d = best;
        z.n = bs->n;
        z.t = bs->t;
        z.hn = hn(best, hf);
        z.ht = std::max(bs->len, z.hn);
        return true;
    }
    // end of the zone where the material's own size is hf: half a step
    // below the last row rows() places (same grading and rounding)
    double end(double hf) const
    {
        const double h0 = o_.interface_h;
        double d = o_.interface_depth, s = h0 * o_.interface_growth;
        while (true) {
            const double step = std::max(h0, std::round(s / h0) * h0);
            if (step >= hf || d + step >= cap_) return d + 0.5 * std::min(step, hf);
            d += step;
            s *= o_.interface_growth;
        }
    }
    // Lattice coordinate along the normal: every row lies on a level that is a
    // multiple of interface_h in space, so neighbouring columns share their
    // levels (rectangular cells) whenever and wherever they were created.
    double lattice_offset(const Point &x, const Point &n) const
    {
        const double h0 = o_.interface_h, s = (x.x * n.x + x.y * n.y) / h0;
        return std::fabs(s - std::round(s)) * h0;
    }
    // depths of the rows below vertex v (at: its position), all on the lattice
    // phase: depth (mod interface_h) of the column's existing levels; NaN:
    // the absolute lattice (a new column)
    std::vector<double> rows(const Vertex &v, const Point &at, double phase = std::nan("")) const
    {
        std::vector<double> r;
        const double h0 = o_.interface_h, sv = at.x * v.n.x + at.y * v.n.y;
        const double clear = o_.near * h0 + v.adv;   // first level clear of the interface (and of its advance within the step)
        double d = std::isnan(phase) ? std::ceil((sv + clear) / h0) * h0 - sv
                                     : phase + std::ceil((clear - phase) / h0) * h0;
        for (; d <= o_.interface_depth * (1 + 1e-9); d += h0) r.push_back(d);
        double s = h0 * o_.interface_growth;
        d = (r.empty() ? d - h0 : r.back());
        while (true) {
            const double step = std::max(h0, std::round(s / h0) * h0);
            d += step;
            if (d >= cap_ || step >= fine_({at.x + d * v.n.x, at.y + d * v.n.y}, v.region)) break;
            r.push_back(d);
            s *= o_.interface_growth;
        }
        return r;
    }

  private:
    struct S { Point a, b, n, t; double len; int region, p, q; };
    const Mesh &m_;
    const UpdateOptions &o_;
    std::function<double(const Point &, int)> fine_;
    TriangleLocator loc_;
    std::vector<S> seg_;
    std::vector<Vertex> vert_, ends_;
    SegGrid grid_;
    double cap_ = 0;
};

}  // namespace

namespace {
// Box-method dose error of the current profiles (refinement indicator).  At a
// node p of a material, the box method stores value x box area; a profile
// linear in every triangle has, over the same (median-dual) box,
// sum_t area_t/3 x (22 f_p + 7 f_a + 7 f_b)/36.  Their difference, relative to
// the species' peak x box area, is how much dose the lumped representation
// misplaces at p (a discrete curvature): where it exceeds tol, the triangles
// around p want half their size.  Target per point (infinity: no request).
struct DoseErrorField {
    const Mesh &m;
    TriangleLocator loc;
    std::vector<double> target;
    int flagged = 0;
    DoseErrorField(const Mesh &mesh, double tol) : m(mesh), loc(mesh), target(mesh.point.size(), 1e300)
    {
        // (2026-12-02, audit C8) peaks per material (a heavily doped film masked the others)
        std::map<int, std::vector<double>> peaks;
        for (const Node &n : m.node) {
            auto &pk = peaks[n.material];
            pk.resize(m.species.size(), 0.0);
            for (size_t s = 0; s < m.species.size(); ++s) pk[s] = std::max(pk[s], std::fabs(n.value[s]));
        }
        std::map<std::pair<int, int>, std::array<double, 2>> acc;   // (point, material) -> box area, size sum
        std::map<std::pair<int, int>, std::vector<double>> err;     // (point, material) -> per species
        std::map<std::pair<int, int>, int> cnt;
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            const Triangle &tr = m.triangle[t];
            const int mat = m.material_of(t);
            const double area = 0.5 * std::fabs(orient2(m, t));
            if (area <= 0) continue;
            const double h = std::sqrt(4 * area / std::sqrt(3.0));
            int n[3];
            for (int k = 0; k < 3; ++k) n[k] = m.node_at(tr.v[k], mat);
            if (n[0] < 0 || n[1] < 0 || n[2] < 0) continue;
            const std::vector<double> &peak = peaks[mat];
            for (int k = 0; k < 3; ++k) {
                const std::pair<int, int> key{tr.v[k], mat};
                auto &a = acc[key];
                a[0] += area / 3;
                a[1] += h;
                ++cnt[key];
                auto &e = err[key];
                e.resize(m.species.size(), 0.0);
                for (size_t s = 0; s < m.species.size(); ++s) {
                    if (!conserved_species(m.species[s]) || peak[s] <= 0) continue;
                    const double fp = m.node[n[k]].value[s], fa = m.node[n[(k + 1) % 3]].value[s], fb = m.node[n[(k + 2) % 3]].value[s];
                    e[s] += area / 3 * 7 * (fa + fb - 2 * fp) / 36;
                }
            }
        }
        for (auto &[key, e] : err) {
            const auto &a = acc[key];
            const std::vector<double> &peak = peaks[key.second];
            double worst = 0;
            for (size_t s = 0; s < e.size(); ++s)
                if (peak[s] > 0) worst = std::max(worst, std::fabs(e[s]) / (peak[s] * a[0]));
            if (worst > tol) {
                target[key.first] = std::min(target[key.first], 0.5 * a[1] / cnt[key]);
                ++flagged;
            }
        }
    }
    // smallest request among the vertices of the triangle containing x
    double operator()(const Point &x) const
    {
        double b[3];
        const int t = loc.locate(x, b);
        if (t < 0) return 1e300;
        double h = 1e300;
        for (int v : m.triangle[t].v) h = std::min(h, target[v]);
        return h;
    }
};
}  // namespace

Mesh update_mesh(const Mesh &m, const Mesh &reference, const UpdateOptions &o, UpdateReport &rep)
{
    // Size fields per material of the reference (each material keeps the
    // spacing it had, also where it has moved: growing oxide is measured
    // against the reference oxide, not the silicon it replaced); fallback:
    // all materials.
    struct Fields { std::unique_ptr<SizeField> fine, area, longest; };
    std::map<int, Fields> fields;
    {
        std::set<int> mats{-1};
        for (int t = 0; t < (int)reference.triangle.size(); ++t) mats.insert(reference.material_of(t));
        for (int mat : mats) {
            Fields &f = fields[mat];
            f.fine = std::make_unique<SizeField>(reference, SizeField::FINEST, o.scale, o.hmin, o.hmax, mat);
            f.area = std::make_unique<SizeField>(reference, SizeField::AREA, o.scale, o.hmin, o.hmax, mat);
            f.longest = std::make_unique<SizeField>(reference, SizeField::LONGEST, o.scale, o.hmin, o.hmax, mat);
            f.fine->uncap();   // the reference's own sizes are the target (hmax: outside it only)
            f.area->uncap();
            f.longest->uncap();
            f.area->adapt_to_solution(o.solution_decades);
            f.area->adapt_to_potential(o.device_dpsi);
        }
    }
    auto F = [&](int region) -> const Fields & {
        auto it = region >= 0 ? fields.find(m.region_material[region]) : fields.end();
        return it != fields.end() ? it->second : fields.at(-1);
    };
    // Thin dielectric barriers (2026-12-12).  grid.oxide is the spacing of GROWN oxide; applied
    // to every oxide region it coarsened the 15 nm Sub-CMOS gate oxide under the n+ poly from
    // 7 node rows to 2-3 at the first dry-O2 step of the S/D anneal, two linear elements could
    // not carry the poly phosphorus profile, and the channel surface turned n-type (VT 0.32 V
    // against 0.75 V measured).  A point of a SiO2 / oxynitride region whose distances to two
    // interfaces with DIFFERENT semiconductor regions sum to at most barrier_thick lies in a
    // barrier film (the film rule of thin_film.c and of the regrid's barrier layering): there the
    // reference's own spacing applies, without the floor.
    struct BarrierSeg { Point a, b; int region, other; };
    std::vector<BarrierSeg> bsegs;
    SegGrid bgrid;
    if (o.barrier_thick > 0) {
        auto semi = [&](int t) {
            const int mat = m.material_of(t);
            return mat == SI || mat == POLY || mat == GAAS;
        };
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            const int mat = m.material_of(t);
            if (mat != SIO2 && mat != OXNI) continue;
            const Triangle &tr = m.triangle[t];
            for (int k = 0; k < 3; ++k) {
                const int nb = tr.nb[k];
                if (nb < 0 || !semi(nb)) continue;
                bsegs.push_back({m.point[tr.v[(k + 1) % 3]], m.point[tr.v[(k + 2) % 3]], tr.region, m.triangle[nb].region});
            }
        }
        std::vector<std::pair<Point, Point>> geom;
        for (const BarrierSeg &s : bsegs) geom.push_back({s.a, s.b});
        bgrid.build(geom);
    }
    auto in_barrier = [&](const Point &x, int region) {
        if (bsegs.empty()) return false;
        const double r = o.barrier_thick;
        int c1 = -1; double d1 = 1e300, d2 = 1e300;   // nearest class and nearest other class
        std::map<int, double> best;
        bgrid.query(x.x - r, x.y - r, x.x + r, x.y + r, [&](int i) {
            const BarrierSeg &s = bsegs[i];
            if (s.region != region) return;
            const double d = seg_dist(x, s.a, s.b);
            auto [it, fresh] = best.emplace(s.other, d);
            if (!fresh && d < it->second) it->second = d;
        });
        for (auto [c, d] : best)
            if (d < d1) { d1 = d; c1 = c; }
        for (auto [c, d] : best)
            if (c != c1) d2 = std::min(d2, d);
        return c1 >= 0 && d1 + d2 <= r;
    };
    auto floor_of = [&](const Point &x, int region) {   // per-material lower bound (growing oxide: SUPREM's grid.oxide)
        if (region < 0 || o.min_size.empty()) return 0.0;
        auto it = o.min_size.find(m.region_material[region]);
        if (it == o.min_size.end()) return 0.0;
        return in_barrier(x, region) ? 0.0 : it->second;
    };
    auto fine = [&](const Point &x, int region) { return std::max((*F(region).fine)(x), floor_of(x, region)); };
    auto area_h = [&](const Point &x, int region) { return std::max((*F(region).area)(x), floor_of(x, region)); };
    // dose-error refinement (current profiles): never below half the reference's finest
    // spacing (the removal rule keeps points down to near x finest: no churn) or 2 x the resolution
    std::unique_ptr<DoseErrorField> dose;
    if (o.dose_error > 0) {
        dose = std::make_unique<DoseErrorField>(m, o.dose_error);
        rep.dose_flagged = dose->flagged;
    }
    auto dose_h = [&](const Point &x, int region) {
        if (!dose) return 1e300;
        const double h = (*dose)(x);
        return h >= 1e300 ? h : std::max({h, 0.5 * fine(x, region), 2 * o.min_split_length});
    };
    auto longest = [&](const Point &x, int region) { return std::max((*F(region).longest)(x), floor_of(x, region)); };
    // on a chain: the finer of its two sides
    auto cfine = [&](const Point &x, const Canon &c) { return std::min(fine(x, c.left), c.right >= 0 ? fine(x, c.right) : 1e300); };
    // ... except that a semiconductor owns its interfaces (2026-12-10): a silicon/poly chain
    // takes the semiconductor side's spacing.  Fresh oxide on bare silicon (an NPN window
    // cleared by a 13 A etch, then oxidized at 1100 C) has 0.2 um cells; the finer-side rule split
    // every 2 um interface edge of the silicon's tensor grid into 0.25 um pieces, each a fan
    // through the silicon columns below.  The film follows the interface instead (align_films).
    auto semi_side = [&](const Canon &c) {
        auto semi = [&](int reg) {
            if (reg < 0 || reg >= (int)m.region_material.size()) return false;
            return m.region_material[reg] == SI || m.region_material[reg] == POLY;
        };
        const bool l = semi(c.left), r = c.right >= 0 && semi(c.right);
        return l == r ? -1 : (l ? c.left : c.right);
    };
    auto clongest = [&](const Point &x, const Canon &c) {
        if (const int s = semi_side(c); s >= 0) return longest(x, s);
        return std::min(longest(x, c.left), c.right >= 0 ? longest(x, c.right) : 1e300);
    };
    auto clock0 = std::chrono::steady_clock::now();
    auto lap = [&](const char *what) {
        if (!o.timing) return;
        auto now = std::chrono::steady_clock::now();
        rep.notes.push_back(std::string("time ") + what + " " + std::to_string(std::chrono::duration<double>(now - clock0).count()) + " s");
        clock0 = now;
    };
    struct Grid {
        bool old;
        explicit Grid(bool f) : old(g_float_cm) { g_float_cm = f; }
        ~Grid() { g_float_cm = old; }
    } grid_guard(o.float_cm_grid);
    std::vector<std::string> problems;
    Brep b = extract_brep(m, problems);
    auto bad = check_brep(m, b);
    bad.insert(bad.begin(), problems.begin(), problems.end());
    if (!bad.empty()) throw std::runtime_error("input B-rep invalid: " + bad.front());
    const int n0 = (int)m.point.size();
    RemeshReport rr;
    Geo g = build_geo(m, b);
    std::vector<char> on_chain(n0, 0);
    for (const Canon &c : g.C)
        for (int p : c.pt) on_chain[p] = 1;

    // M1.2 look-ahead (UpdateOptions::step_dt): node velocities from SUPREM's
    // XVEL/YVEL solutions (cm/s, the last flow solve), per point and material.
    int sx = -1, sy = -1;
    for (size_t k = 0; k < m.species.size(); ++k) {
        if (m.species[k] == 8) sx = (int)k;
        if (m.species[k] == 9) sy = (int)k;
    }
    const bool ahead = o.step_dt > 0 && sx >= 0 && sy >= 0;
    std::unordered_map<uint64_t, Point> node_vel;   // (point, material) -> um/s
    double vmax = 0;
    if (ahead)
        for (const Node &nd : m.node) {
            const Point v{1e4 * nd.value[sx], 1e4 * nd.value[sy]};
            node_vel[(uint64_t)nd.point * 64 + (uint64_t)nd.material] = v;
            vmax = std::max(vmax, std::hypot(v.x, v.y));
        }
    auto vel = [&](int p, int mat) -> Point {
        if (p < 0 || p >= n0) return {0, 0};
        auto it = node_vel.find((uint64_t)p * 64 + (uint64_t)mat);
        return it == node_vel.end() ? Point{0, 0} : it->second;
    };
    // a point's own velocity (SUPREM moves an interface point with the
    // consumed material's node: the interface advances into it)
    auto pvel = [&](int p) -> Point {
        if (!ahead || p < 0 || p >= n0) return {0, 0};
        for (int mat : {SI, POLY, SIO2}) {
            auto it = node_vel.find((uint64_t)p * 64 + (uint64_t)mat);
            if (it != node_vel.end()) return it->second;
        }
        for (int mat = 0; mat < 64; ++mat) {   // (rare: other materials; 2026-12-02, audit C8: was a scan of the whole map)
            auto it = node_vel.find((uint64_t)p * 64 + (uint64_t)mat);
            if (it != node_vel.end()) return it->second;
        }
        return {0, 0};
    };
    // smallest distance of p from the chord (a, b) within the coming window
    // [0, 2 step_dt] under the point velocities (0 if p crosses the chord)
    auto chord_ahead = [&](int p, int a, int b) {
        const Point P = g.P[p], A = g.P[a], B = g.P[b];
        if (!ahead) return seg_dist(P, A, B);
        const Point vp = pvel(p), va = pvel(a), vb = pvel(b);
        double best = 1e300, s0 = 0;
        for (int k = 0; k <= 8; ++k) {
            const double t = 2 * o.step_dt * k / 8;
            const Point p1{P.x + t * vp.x, P.y + t * vp.y}, a1{A.x + t * va.x, A.y + t * va.y}, b1{B.x + t * vb.x, B.y + t * vb.y};
            const double ex = b1.x - a1.x, ey = b1.y - a1.y, l = std::hypot(ex, ey);
            const double h = l > 0 ? ((p1.x - a1.x) * ey - (p1.y - a1.y) * ex) / l : dist(p1, a1);
            if (k > 0 && h * s0 < 0) return 0.0;
            s0 = h;
            best = std::min(best, std::min(std::fabs(h), seg_dist(p1, a1, b1)));
        }
        return best;
    };
    // shortest length of segment (a, b) within the coming window
    auto len_ahead = [&](int a, int b) {
        const Point A = g.P[a], B = g.P[b];
        double best = dist(A, B);
        if (!ahead) return best;
        const Point va = pvel(a), vb = pvel(b);
        for (int k = 1; k <= 8; ++k) {
            const double t = 2 * o.step_dt * k / 8;
            best = std::min(best, dist({A.x + t * va.x, A.y + t * va.y}, {B.x + t * vb.x, B.y + t * vb.y}));
        }
        return best;
    };
    // clearance a column needs below an interface vertex so that SUPREM's
    // step limit (no element loses half its area within the step) does not
    // cut the step: twice the interface's advance into the material
    auto advance = [&](const Interface::Vertex &v) {
        if (!ahead || v.p < 0) return 0.0;
        const Point w = vel(v.p, m.region_material[v.region]);
        return 2 * std::max(0.0, w.x * v.n.x + w.y * v.n.y) * o.step_dt;
    };

    lap("setup");
    // 1. chain vertices on short segments (geometry kept within tol); not
    // on the side chains of the interface boundary layer (3-), whose
    // vertices inside the zone are its lattice levels
    std::unique_ptr<Interface> zone0;
    if (o.interface_h > 0) zone0 = std::make_unique<Interface>(g, m, o, [&](const Point &x, int region) { return fine(x, region); });
    auto in_zone0 = [&](const Point &x, const Canon &c) {
        if (!zone0 || !zone0->active()) return false;
        const int ml = m.region_material[c.left], mr = c.right >= 0 ? m.region_material[c.right] : -1;
        if (((ml == SI || ml == POLY) && mr == SIO2) || ((mr == SI || mr == POLY) && ml == SIO2)) return false;   // the interface itself
        Interface::Near z;
        return zone0->zone(x, c.left, z) || (c.right >= 0 && zone0->zone(x, c.right, z));
    };
    if (o.tol > 0 && o.short_edge > 0) {
        std::unordered_map<int, int> uses;
        for (const Canon &c : g.C)
            for (size_t i = 0; i + 1 < c.pt.size(); ++i) uses[c.pt[i]]++;
        for (const Canon &c : g.C) { uses[c.pt.front()] += 2; uses[c.pt.back()] += 2; }
        std::vector<std::vector<int>> original;
        for (const Canon &c : g.C) original.push_back(c.pt);
        // M1.4: a removal merges (prev, p) and (p, next) into one segment; it
        // is refused when a chain vertex (of the chains as they were) sees the
        // merged segment under more than the encroachment angle.  Across a
        // thin film (native oxide) the vertices of the two sides then stay
        // paired, instead of one side being coarsened to the material's size
        // and every triangle of the film getting an obtuse boundary angle.
        std::vector<int> cv;
        std::vector<std::pair<Point, Point>> cvp;
        {
            std::vector<char> seen(g.P.size(), 0);
            for (const Canon &c : g.C)
                for (int p : c.pt)
                    if (!seen[p]) { seen[p] = 1; cv.push_back(p); cvp.push_back({g.P[p], g.P[p]}); }
        }
        SegGrid cvg;
        cvg.build(cvp);
        const double rm_cos = std::cos(o.encroach_angle * PI / 180);
        auto merged_encroached = [&](int prev, int next, int p, const std::vector<int> &skip) {
            if (!o.reject_encroaching) return false;
            const Point A = g.P[prev], B = g.P[next], C{0.5 * (A.x + B.x), 0.5 * (A.y + B.y)};
            const double r = 0.5 * dist(A, B);
            bool hit = false;
            cvg.query(C.x - r, C.y - r, C.x + r, C.y + r, [&](int k) {
                const int q = cv[k];
                if (hit || q == prev || q == next || q == p || std::find(skip.begin(), skip.end(), q) != skip.end()) return;
                const Point &X = g.P[q];
                const double ax = A.x - X.x, ay = A.y - X.y, bx = B.x - X.x, by = B.y - X.y;
                const double la = std::hypot(ax, ay), lb = std::hypot(bx, by);
                if (la > 0 && lb > 0 && ax * bx + ay * by < rm_cos * la * lb) hit = true;
            });
            return hit;
        };
        int removed = 0;
        for (Canon &c : g.C) {
            const std::vector<int> v = c.pt;
            std::vector<int> out{v[0]}, skipped;
            for (size_t i = 1; i + 1 < v.size(); ++i) {
                const int p = v[i], prev = out.back(), next = v[i + 1];
                bool drop = uses[p] == 1 && !in_zone0(g.P[p], c) && dist(g.P[prev], g.P[next]) < clongest(g.P[p], c);
                // short now, or (look-ahead) within the coming step: a
                // junction sliding along a straight side towards p
                const bool short_seg =
                    std::min(len_ahead(prev, p), len_ahead(p, next)) < o.short_edge * cfine(g.P[p], c);
                // on a short segment (now or within the coming step), and
                // within tol of the chord now or (look-ahead) within the step:
                // a consumed corner flattening, whose cap triangle SUPREM
                // would otherwise halve step after step; the vertex is then
                // not more than a quarter of the size off the chord now.
                // Long segments are never merged by the look-ahead (a flat
                // chain is collinear at every vertex: that is resolution,
                // not redundancy).
                drop = drop && short_seg;
                if (!drop && o.cut_snap > 0 && uses[p] == 1 && !in_zone0(g.P[p], c) && skipped.empty()) {
                    const double s1 = dist(g.P[prev], g.P[p]), s2 = dist(g.P[p], g.P[next]);
                    // a cut point lies on the edge it cut: only a (near-)collinear vertex is
                    // snapped, never a real corner of the geometry
                    if (std::min(s1, s2) < o.cut_snap * std::max(s1, s2) && seg_dist(g.P[p], g.P[prev], g.P[next]) <= o.tol) {   // snap to the cut
                        if (!merged_encroached(prev, next, p, skipped)) { skipped.push_back(p); ++removed; ++rep.cut_snaps; }
                        else ++rep.encroach_rejected;
                        continue;
                    }
                }
                for (size_t k = 0; drop && k <= skipped.size(); ++k) {
                    const int q = k < skipped.size() ? skipped[k] : p;
                    const double now = seg_dist(g.P[q], g.P[prev], g.P[next]);
                    drop = now <= o.tol || (ahead && now <= 0.25 * cfine(g.P[q], c) && chord_ahead(q, prev, next) <= o.tol);
                }
                if (drop && merged_encroached(prev, next, p, skipped)) { drop = false; ++rep.encroach_rejected; }
                if (drop) { skipped.push_back(p); ++removed; }
                else { out.push_back(p); skipped.clear(); }
            }
            out.push_back(v.back());
            c.pt = out;
        }
        removed -= restore_invalid_chains(g, original, rr, "short-edge removal");
        rep.removed_boundary = removed;
    }
    lap("short-edge removal");
    // 2. long chain segments
    for (Canon &c : g.C) {
        std::vector<int> out{c.pt[0]};
        for (size_t i = 0; i + 1 < c.pt.size(); ++i) {
            Point a = g.P[c.pt[i]], bb = g.P[c.pt[i + 1]];
            Point mid{0.5 * (a.x + bb.x), 0.5 * (a.y + bb.y)};
            double L = std::min({clongest(a, c), clongest(mid, c), clongest(bb, c)});
            int n = dist(a, bb) > o.long_edge * L ? (int)std::ceil(dist(a, bb) / L) : 1;
            for (int k = 1; k < n; ++k) {
                double t = (double)k / n;
                g.P.push_back(snap({a.x + t * (bb.x - a.x), a.y + t * (bb.y - a.y)}));
                out.push_back((int)g.P.size() - 1);
                rep.inserted_boundary++;
            }
            out.push_back(c.pt[i + 1]);
        }
        c.pt = out;
    }
    lap("chain refinement");
    // 2b. thin films over a semiconductor interface face it vertex for vertex (align_films)
    if (o.align_films) {
        std::vector<std::vector<int>> original;
        for (const Canon &c : g.C) original.push_back(c.pt);
        const FilmAlign fa = align_films(g, m.region_material, o.tol);
        restore_invalid_chains(g, original, rr, "film alignment");   // notes its own undone chains
        if (fa.moved || fa.inserted || fa.removed)
            rep.notes.push_back("film alignment: moved " + std::to_string(fa.moved) + ", inserted " + std::to_string(fa.inserted) +
                                ", removed " + std::to_string(fa.removed));
        rep.inserted_boundary += fa.inserted + fa.moved;
        rep.removed_boundary += fa.removed + fa.moved;
    }
    // 3. interior points: removed near a chain or near an already kept interior point
    std::vector<int> point_region(n0, -1);
    for (const Triangle &t : m.triangle)
        for (int v : t.v) point_region[v] = t.region;
    // Flow quality on removal (3b): an interior point of a flow material that
    // the proximity rule would remove is kept when the cavity it leaves has
    // no triangulation with all angles >= flow_min_angle and none as good as
    // its star now.  Step 4 inserts by the same angle criterion, so the two
    // cannot undo each other (with the proximity rule alone ~250 points per
    // call were removed and re-inserted at the same place).  A sliver star
    // (point against a boundary) still goes: its cavity is better than it.
    std::vector<std::vector<int>> star_of;
    if (o.flow_min_angle > 0) {
        star_of.resize(n0);
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            const int mt = m.region_material[m.triangle[t].region];
            if (mt == SIO2 || mt == SINI || mt == OXNI)
                for (int v : m.triangle[t].v) star_of[v].push_back(t);
        }
    }
    auto needed_for_flow = [&](int p) {
        if (star_of.empty() || p < 0 || p >= n0 || star_of[p].size() < 3) return false;
        std::unordered_map<int, int> next;
        double star = 1e9;
        const int region = m.triangle[star_of[p][0]].region;
        for (int t : star_of[p]) {
            const Triangle &tr = m.triangle[t];
            if (tr.region != region) return false;
            int j = tr.v[0] == p ? 0 : tr.v[1] == p ? 1 : 2;
            int a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3];
            if (cross(m.point[p], m.point[a], m.point[b]) < 0) std::swap(a, b);
            if (!next.emplace(a, b).second) return false;
            star = std::min(star, min_angle(m.point[p], m.point[a], m.point[b]));
        }
        std::vector<Point> poly;
        int v = next.begin()->first;
        for (size_t k = 0; k < next.size(); ++k) {
            poly.push_back(m.point[v]);
            auto it = next.find(v);
            if (it == next.end()) return false;
            v = it->second;
        }
        if (v != next.begin()->first) return false;   // not a closed link (boundary point)
        const double cav = best_cavity_angle(poly);
        if (cav < 0) return false;
        return cav < o.flow_min_angle * PI / 180 && cav < star;
    };
    std::vector<int> layer;
    std::vector<char> il_flag;   // per g.P index: interface-layer point (kept or inserted)
    Interface iface(g, m, o, [&](const Point &x, int region) { return fine(x, region); });
    std::vector<int> side_points;   // chain vertices on lattice levels (side chains of the layer)
    // 3-. side chains of the boundary layer.  Where an interface ends on
    // another boundary of the consumed region (a reflecting side, a
    // silicon/nitride interface), that chain is the outermost column: within
    // the zone depth its vertices are put on the lattice levels, so the
    // cells next to it are as structured as the rest of the zone (else one
    // coarse boundary vertex fans out to many rows).  Only a straight part
    // (within tol) running along the column direction is changed (exact
    // geometry); vertices already on a level are kept.
    if (iface.active()) {
        std::unordered_map<int, int> uses;
        for (const Canon &c : g.C)
            for (size_t i = 0; i < c.pt.size(); ++i) uses[c.pt[i]] += (i == 0 || i + 1 == c.pt.size()) ? 2 : 1;
        auto is_interface = [&](const Canon &c) {
            const int ml = m.region_material[c.left], mr = c.right >= 0 ? m.region_material[c.right] : -1;
            return ((ml == SI || ml == POLY) && mr == SIO2) || ((mr == SI || mr == POLY) && ml == SIO2);
        };
        for (const Interface::Vertex &e : iface.ends()) {
            for (Canon &c : g.C) {
                if (is_interface(c) || (c.left != e.region && c.right != e.region) || c.pt.size() < 2) continue;
                const bool fwd = c.pt.front() == e.p;
                if (!fwd && c.pt.back() != e.p) continue;
                std::vector<int> v(c.pt);
                if (!fwd) std::reverse(v.begin(), v.end());
                const Point E = g.P[e.p];
                const double L1 = dist(E, g.P[v[1]]);
                if (L1 <= 0) continue;
                const Point u{(g.P[v[1]].x - E.x) / L1, (g.P[v[1]].y - E.y) / L1};
                if (u.x * e.n.x + u.y * e.n.y < std::cos(M_PI / 6)) continue;   // not along the column direction
                Interface::Vertex col{e.p, u, e.region, e.ht};
                col.adv = advance(e);
                const std::vector<double> lv = iface.rows(col, E);
                if (lv.empty()) continue;
                const double reach = lv.back() + 0.5 * iface.hn(lv.back(), fine(E, e.region));
                // straight part within reach: interior vertices on the line, used by this chain only
                size_t k = 1;   // v[1..k-1]: the part to rebuild; v[k]: first vertex kept beyond it
                while (k + 1 < v.size()) {
                    const Point &q = g.P[v[k]];
                    const double along = (q.x - E.x) * u.x + (q.y - E.y) * u.y;
                    const double off = std::fabs((q.x - E.x) * u.y - (q.y - E.y) * u.x);
                    if (along > reach || off > o.tol || uses[v[k]] != 1) break;
                    ++k;
                }
                const Point &Q = g.P[v[k]];
                const double stop = (Q.x - E.x) * u.x + (Q.y - E.y) * u.y;
                if ((Q.x - E.x) * u.y - (Q.y - E.y) * u.x > o.tol || -((Q.x - E.x) * u.y - (Q.y - E.y) * u.x) > o.tol) continue;
                std::vector<int> part{e.p};
                size_t j = 1;
                for (double d : lv) {
                    const double h = iface.hn(d, fine(E, e.region));
                    if (d > stop - o.near * h) break;
                    int id = -1;
                    for (; j < k; ++j) {   // an old vertex on this level stands for it
                        const Point &q = g.P[v[j]];
                        const double along = (q.x - E.x) * u.x + (q.y - E.y) * u.y;
                        if (along < d - 0.25 * h) continue;
                        if (along <= d + 0.25 * h) id = v[j++];
                        break;
                    }
                    if (id < 0) {
                        g.P.push_back(snap({E.x + d * u.x, E.y + d * u.y}));
                        id = (int)g.P.size() - 1;
                        rep.interface_inserted++;
                    }
                    part.push_back(id);
                    side_points.push_back(id);
                }
                part.insert(part.end(), v.begin() + k, v.end());
                if (!fwd) std::reverse(part.begin(), part.end());
                c.pt = part;
            }
        }
    }
    std::vector<std::pair<Point, Point>> seg;
    std::vector<std::pair<int, int>> seg_id;
    for (const Canon &c : g.C)
        for (size_t i = 0; i + 1 < c.pt.size(); ++i) {
            seg.push_back({g.P[c.pt[i]], g.P[c.pt[i + 1]]});
            seg_id.push_back({c.pt[i], c.pt[i + 1]});
        }
    SegGrid sg;
    sg.build(seg);
    auto near_chain = [&](const Point &x, double r) {
        bool hit = false;
        sg.query(x.x - r, x.y - r, x.x + r, x.y + r, [&](int k) {
            if (!hit && seg_dist(x, seg[k].first, seg[k].second) < r) hit = true;
        });
        return hit;
    };
    // M1.4: a point that sees a boundary segment under more than the
    // encroachment angle (inside its diametral circle) would be the obtuse
    // apex of that segment: a negative box coupling on a region boundary,
    // which the box method turns into dose drift.  Ruppert: such a point is
    // not inserted.  The grid holds the bounding box of each diametral circle.
    SegGrid dg;
    {
        std::vector<std::pair<Point, Point>> circ;
        circ.reserve(seg.size());
        for (auto &[a, b] : seg) {
            const Point c{0.5 * (a.x + b.x), 0.5 * (a.y + b.y)};
            const double r = 0.5 * dist(a, b);
            circ.push_back({{c.x - r, c.y - r}, {c.x + r, c.y + r}});
        }
        dg.build(circ);
    }
    const double enc_cos = std::cos(o.encroach_angle * PI / 180);
    auto encroaches = [&](const Point &x) {
        bool hit = false;
        dg.query(x.x, x.y, x.x, x.y, [&](int k) {
            if (hit) return;
            const Point &a = seg[k].first, &b = seg[k].second;
            const double ax = a.x - x.x, ay = a.y - x.y, bx = b.x - x.x, by = b.y - x.y;
            const double la = std::hypot(ax, ay), lb = std::hypot(bx, by);
            if (la > 0 && lb > 0 && ax * bx + ay * by < enc_cos * la * lb) hit = true;
        });
        return hit;
    };
    // An interior point p that a boundary of its material approaches: closer
    // than r plus twice the approach within the step (the same rule as the
    // columns: SUPREM's half-area step limit would otherwise cut the step to
    // a fraction, again at every step while the gap halves, SUPREM's own
    // ChooseKillNodes in the core's terms).
    auto overrun = [&](int p, const Point &x, int region, double r) {
        if (!ahead || vmax <= 0) return false;
        const int mat = m.region_material[region];
        const Point vp = vel(p, mat);
        const double R = r + 2 * (vmax + std::hypot(vp.x, vp.y)) * o.step_dt;
        bool hit = false;
        sg.query(x.x - R, x.y - R, x.x + R, x.y + R, [&](int k) {
            if (hit) return;
            const Point &a = seg[k].first, &b = seg[k].second;
            const double d = seg_dist(x, a, b);
            if (d >= R || d <= 0) return;
            const double ex = b.x - a.x, ey = b.y - a.y, l2 = ex * ex + ey * ey;
            const double u = l2 > 0 ? std::clamp(((x.x - a.x) * ex + (x.y - a.y) * ey) / l2, 0.0, 1.0) : 0;
            const Point c{a.x + u * ex, a.y + u * ey}, nrm{(x.x - c.x) / d, (x.y - c.y) / d};
            const Point va = vel(seg_id[k].first, mat), vb = vel(seg_id[k].second, mat);
            const double wx = (1 - u) * va.x + u * vb.x - vp.x, wy = (1 - u) * va.y + u * vb.y - vp.y;
            const double approach = wx * nrm.x + wy * nrm.y;   // > 0: the boundary closes in on p
            if (d < r + 2 * std::max(0.0, approach) * o.step_dt) hit = true;
        });
        return hit;
    };
    RowHash zh(0.01);   // accepted zone points (g.P ids)
    // The column below interface vertex v (at: its position): lattice levels
    // of rows(), stopping where the column leaves its material or meets
    // another boundary; levels closer than 0.6 spacings to accepted zone
    // points are skipped (columns converging on a concave interface).
    // match: an old point standing for the target (g.P id), or -1.
    auto column = [&](const Interface::Vertex &v, const Point at,   // at by value: g.P grows below
                      const std::function<int(const Point &, const Interface::Near &, int)> &match, double phase) {
        std::vector<int> added;
        for (double d : iface.rows(v, at, phase)) {
            const Point x = snap({at.x + d * v.n.x, at.y + d * v.n.y});
            if (iface.region_at(x) != v.region) break;   // left the material
            Interface::Near z;
            z.d = d;
            z.n = v.n;
            z.t = {-v.n.y, v.n.x};
            z.hn = iface.hn(d, fine(x, v.region));
            z.ht = std::max(v.ht, z.hn);
            if (near_chain(x, o.near * z.hn)) break;   // another boundary
            const double R = std::max(z.ht, z.hn);
            bool clash = false;
            zh.query(x, 0.6 * R, [&](int q) {
                if (!clash && z.metric(x, zh.at[q]) < 0.6) clash = true;
            });
            if (clash) continue;
            int id = match ? match(x, z, v.region) : -1;
            if (id < 0) {
                g.P.push_back(x);
                id = (int)g.P.size() - 1;
                rep.interface_inserted++;
                added.push_back(id);
            }
            il_flag.resize(g.P.size(), 0);
            layer.push_back(id);
            il_flag[id] = 1;
            zh.add(id, g.P[id]);
            rep.interface_points++;
        }
        return added;
    };
    {
        std::vector<int> cand;
        std::vector<std::pair<Point, Point>> dots;
        for (int p = 0; p < n0; ++p)
            if (!on_chain[p]) { cand.push_back(p); dots.push_back({g.P[p], g.P[p]}); }
        SegGrid pg;
        pg.build(dots);
        std::vector<char> kept(cand.size(), 0), in_zone(cand.size(), 0);
        il_flag.assign(g.P.size(), 0);
        for (int p : side_points) { il_flag[p] = 1; zh.add(p, g.P[p]); }
        // 3a. interface boundary layer (structured zone).  Its point set is
        // exactly the columns below the interface vertices, on lattice levels
        // fixed in space (neighbouring columns share them and a level stays
        // where it is while the interface moves).  An old point within a
        // quarter spacing of a target stands for it (its values are kept);
        // other old points in the zone are removed.  So between calls only
        // the rows the interface eats and the rows added at the deep end
        // change.
        if (iface.active()) {
            RowHash oh(0.01);   // old zone points (cand indices)
            for (size_t i = 0; i < cand.size(); ++i) {
                Interface::Near z;
                if (iface.zone(g.P[cand[i]], point_region[cand[i]], z)) { in_zone[i] = 1; oh.add((int)i, g.P[cand[i]]); }
            }
            std::vector<char> matched(cand.size(), 0);
            // A kept old point may sit off its column (the interface moves
            // and turns under it).  Its offset along the interface is capped
            // by its depth, not by the column spacing: a point at depth d
            // leaning t towards a neighbouring interface segment makes the
            // angle opposite that segment 90 deg + atan(t / d), i.e. a
            // coupling of -t / 2d on the interface edge (LOCOS: 3.7 nm lean
            // at 2 nm depth gave -0.79).  t <= 0.1 d keeps it above -0.05.
            auto match = [&](const Point &x, const Interface::Near &z, int region) {
                int best = -1;
                double bm = 0.25;
                const double lean = 0.1 * z.d;
                oh.query(x, 0.25 * std::max(z.ht, z.hn), [&](int i) {
                    if (matched[i] || point_region[cand[i]] != region) return;
                    const Point &q = g.P[cand[i]];
                    if (std::fabs((q.x - x.x) * z.t.x + (q.y - x.y) * z.t.y) > lean) return;
                    const double mm = z.metric(x, q);
                    if (mm < bm) { bm = mm; best = i; }
                });
                if (best < 0) return -1;
                matched[best] = kept[best] = 1;
                return cand[best];
            };
            // The levels of a column stay where its old points are (the
            // absolute lattice x.n moves by |x| dn when the interface
            // rotates, e.g. in a bird's beak): phase from the old zone point
            // under the vertex nearest to the interface.
            auto phase_of = [&](const Interface::Vertex &v, const Point &at) {
                const double h0 = o.interface_h, reach = o.interface_depth;
                const Point t{-v.n.y, v.n.x};
                double best = std::nan(""), bd = 1e300;
                oh.query({at.x + 0.5 * reach * v.n.x, at.y + 0.5 * reach * v.n.y}, 0.5 * reach + 0.25 * v.ht, [&](int i) {
                    if (point_region[cand[i]] != v.region) return;
                    const Point &q = g.P[cand[i]];
                    const double dn = (q.x - at.x) * v.n.x + (q.y - at.y) * v.n.y, dt = (q.x - at.x) * t.x + (q.y - at.y) * t.y;
                    if (std::fabs(dt) > 0.25 * v.ht || dn < 0.5 * o.near * h0 || dn > reach || dn >= bd) return;
                    bd = dn;
                    best = dn - std::floor(dn / h0) * h0;
                });
                return best;
            };
            for (Interface::Vertex v : iface.vertices()) {
                v.adv = advance(v);
                column(v, g.P[v.p], match, phase_of(v, g.P[v.p]));
            }
            for (size_t i = 0; i < cand.size(); ++i)
                if (in_zone[i] && !matched[i]) rep.removed_interior++;
        }
        // 3b. outside the zone: interior points removed near a chain, a zone
        // point or an already kept interior point
        for (size_t i = 0; i < cand.size(); ++i) {
            if (in_zone[i]) continue;
            const Point &x = g.P[cand[i]];
            const int region = point_region[cand[i]];
            if (o.film_region >= 0 && region == o.film_region) { rep.removed_interior++; continue; }   // rebuilt in layers
            const double r = o.near * fine(x, region);
            const bool over = overrun(cand[i], x, region, r);
            bool close = !over && near_chain(x, r);
            if (!over && !close)
                zh.query(x, r, [&](int q) {
                    if (!close && dist(x, zh.at[q]) < r) close = true;
                });
            if (!over && !close)
                pg.query(x.x - r, x.y - r, x.x + r, x.y + r, [&](int k) {
                    if (!close && (size_t)k < i && kept[k] && !in_zone[k] && dist(x, dots[k].first) < r) close = true;
                });
            if (close && needed_for_flow(cand[i])) close = false;
            const bool ok = !over && !close;
            kept[i] = ok;
            if (ok) layer.push_back(cand[i]);
            else rep.removed_interior++;
        }
    }
    // 3c. layered film (after a deposit)
    if (o.film_region >= 0 && o.film_layers >= 2 && o.film_thick > 0 && o.film_region < (int)m.region_material.size()) {
        const double step = o.film_thick / o.film_layers, rf = std::max(0.45 * step, 2 * o.min_split_length);
        // bottom interface: film edges whose other side is a material (not the ambient)
        std::unordered_map<int, Point> nsum;   // vertex -> sum of unit normals into the film
        std::unordered_map<int, double> lat;   // vertex -> its shortest bottom edge (lateral spacing)
        for (const Triangle &t : m.triangle) {
            if (t.region != o.film_region) continue;
            for (int j = 0; j < 3; ++j) {
                if (t.nb[j] < 0 || m.triangle[t.nb[j]].region == o.film_region) continue;
                const int a = t.v[(j + 1) % 3], b = t.v[(j + 2) % 3];
                const Point &A = m.point[a], &B = m.point[b];
                const double L = dist(A, B);
                if (L <= 0) continue;
                Point nrm{-(B.y - A.y) / L, (B.x - A.x) / L};   // left of a->b: into the (counter-clockwise) triangle
                for (int v : {a, b}) {
                    nsum[v].x += nrm.x; nsum[v].y += nrm.y;
                    auto it = lat.find(v);
                    lat[v] = it == lat.end() ? L : std::min(it->second, L);
                }
            }
        }
        TriangleLocator floc(m);
        // anisotropic: from the film's boundaries 0.45 x the layer step, from other layer
        // points 0.45 x the lateral spacing of their base vertices (converging columns
        // at a concave corner come closer than that and drop out)
        std::unordered_map<uint64_t, std::vector<std::pair<Point, double>>> cells;
        double cs = rf;
        for (auto &[v, l] : lat) cs = std::max(cs, 0.45 * l);
        auto ck = [&](long ix, long iy) { return ((uint64_t)(uint32_t)ix << 32) | (uint32_t)iy; };
        auto clear_of_seeds = [&](const Point &x, double r) {
            const long ix = (long)std::floor(x.x / cs), iy = (long)std::floor(x.y / cs);
            for (long dx = -1; dx <= 1; ++dx)
                for (long dy = -1; dy <= 1; ++dy)
                    if (auto it = cells.find(ck(ix + dx, iy + dy)); it != cells.end())
                        for (const auto &[q, rq] : it->second) if (dist(x, q) < std::min(r, rq)) return false;
            return true;
        };
        // per column at most aspect 2: the layer step is at least half the lateral spacing
        // (flat layer cells would be bisected again by the flow-quality rule)
        auto layers_of = [&](int v) {
            return std::max(1, std::min(o.film_layers, (int)std::lround(o.film_thick / (0.5 * lat[v]))));
        };
        for (int k = 1; k < o.film_layers; ++k)   // layer by layer from the bottom
            for (auto &[v, ns] : nsum) {
                const double nl = std::hypot(ns.x, ns.y);
                const int nv = layers_of(v);
                if (nl < 1e-12 || k >= nv) continue;
                const double sv = o.film_thick / nv;
                const Point x = snap({m.point[v].x + ns.x / nl * k * sv, m.point[v].y + ns.y / nl * k * sv});
                double b[3];
                const int t = floc.locate(x, b);
                // the locator clips to the nearest triangle for points outside the mesh: test exactly
                bool inside = t >= 0 && m.triangle[t].region == o.film_region;
                if (inside) {
                    const Triangle &tt = m.triangle[t];
                    for (int e = 0; e < 3 && inside; ++e)
                        inside = cross(m.point[tt.v[e]], m.point[tt.v[(e + 1) % 3]], x) >= 0;
                }
                const double rl = std::max(0.45 * lat[v], 2 * o.min_split_length);
                if (!inside || near_chain(x, std::max(0.45 * sv, 2 * o.min_split_length)) || !clear_of_seeds(x, rl)) { ++rep.film_dropped; continue; }
                cells[ck((long)std::floor(x.x / cs), (long)std::floor(x.y / cs))].push_back({x, rl});
                if (const char *tr = std::getenv("CORE_FILM_TRACE"); tr && std::fabs(x.x - std::atof(tr)) < 0.02)
                    std::fprintf(stderr, "film seed %zu (%.7f, %.7f) from vertex %d (%.7f, %.7f) k %d step %.4g lat %.4g\n", g.P.size(),
                                 x.x, x.y, v, m.point[v].x, m.point[v].y, k, sv, lat[v]);
                g.P.push_back(x);
                layer.push_back((int)g.P.size() - 1);
                ++rep.film_points;
            }
    }
    il_flag.resize(g.P.size(), 0);
    lap("interior removal");
    // 4a. old triangles kept as they are: all three points kept, no boundary
    // edge changed by steps 1-2, and no edge with a coupling below
    // keep_coupling (those are left to the Delaunay triangulation).  Their
    // edges become CDT constraints, so only the rest is re-triangulated.
    std::set<Triple> keep;
    if (o.keep_triangles) {
        std::vector<char> present(g.P.size(), 0);
        std::unordered_set<uint64_t> chain;
        for (const Canon &c : g.C)
            for (size_t i = 0; i < c.pt.size(); ++i) {
                present[c.pt[i]] = 1;
                if (i + 1 < c.pt.size()) chain.insert(ukey(c.pt[i], c.pt[i + 1]));
            }
        for (int p : layer) present[p] = 1;
        std::vector<char> ok(m.triangle.size(), 1);
        auto cot = [&](int c, int a, int b) {   // cotangent of the angle at c in (c, a, b)
            const Point &C = m.point[c], &A = m.point[a], &B = m.point[b];
            double ux = A.x - C.x, uy = A.y - C.y, vx = B.x - C.x, vy = B.y - C.y;
            double cr = std::fabs(ux * vy - uy * vx);
            return cr > 0 ? (ux * vx + uy * vy) / cr : -1e300;
        };
        for (size_t t = 0; t < m.triangle.size(); ++t) {
            const Triangle &tr = m.triangle[t];
            for (int j = 0; j < 3; ++j) {
                if (!present[tr.v[j]]) ok[t] = 0;
                int a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3], nb = tr.nb[j];
                bool boundary = nb < 0 || m.triangle[nb].region != tr.region;
                if (boundary) {
                    if (!chain.count(ukey(a, b))) ok[t] = 0;
                    // (2026-12-02, audit C8) the coupling rule holds for boundary edges too (one
                    // side only): an obtuse triangle on a boundary was kept as it was
                    else if (0.5 * cot(tr.v[j], a, b) < o.keep_coupling) ok[t] = 0;
                } else if ((int)t < nb) {
                    int d = -1;
                    for (int v : m.triangle[nb].v)
                        if (v != a && v != b) d = v;
                    if (d >= 0 && 0.5 * (cot(tr.v[j], a, b) + cot(d, a, b)) < o.keep_coupling) ok[t] = ok[nb] = 0;
                }
            }
        }
        for (size_t t = 0; t < m.triangle.size(); ++t)
            if (ok[t]) {
                Triple k{m.triangle[t].v[0], m.triangle[t].v[1], m.triangle[t].v[2]};
                std::sort(k.begin(), k.end());
                keep.insert(k);
            }
    }
    auto keep_edges = [&]() {
        std::vector<std::array<int, 2>> e;
        for (const Triple &k : keep) {
            e.push_back({k[0], k[1]});
            e.push_back({k[1], k[2]});
            e.push_back({k[0], k[2]});
        }
        return e;
    };
    // 4. triangulation; interior edges longer than long_edge x h get their midpoint
    RemeshOptions ro;
    Work w;
    // Steps 4-5 run again when the encroachment repair split an interface
    // of the boundary layer: the new vertex gets its column in this call
    // (else its triangles would fan out to the deep rows for one SUPREM
    // step, and the next call would interpolate the new column from them).
    const size_t chain_points0 = g.P.size();
    std::set<int> columned;   // chain vertices from encroachment splits that have their column
    for (int zone_round = 0;; ++zone_round) {
        for (int round = 0;; ++round) {
            if (keep.empty()) {
                w = triangulate(g, layer, nullptr, ro, rr);
            } else {
                auto ke = keep_edges();
                try {
                    w = triangulate(g, layer, nullptr, ro, rr, &ke);
                } catch (const std::exception &e) {   // e.g. a new chain chord crosses a kept edge
                    rep.notes.push_back(std::string("kept triangles released (") + e.what() + ")");
                    keep.clear();
                    w = triangulate(g, layer, nullptr, ro, rr);
                }
            }
            if (round >= o.rounds) break;
            std::unordered_set<uint64_t> con;
            for (auto &e : constrained_edges(w)) con.insert(ukey(e[0], e[1]));
            std::unordered_map<uint64_t, int> dirw;   // directed edge -> triangle on its left
            if (!keep.empty())
                for (int t = 0; t < (int)w.T.size(); ++t)
                    for (int k = 0; k < 3; ++k) dirw[dkey(w.T[t][k], w.T[t][(k + 1) % 3])] = t;
            int added = 0;
            std::unordered_set<uint64_t> split_edge;
            // all points, and those inserted in this round, bucketed: a candidate keeps
            // rclear from every point (two thin neighbours must not both insert a point
            // within rclear of each other; M1.5 attribution: 0.3 A pairs)
            std::unordered_map<uint64_t, std::vector<Point>> fresh_cells;
            const double fcell = 1e-3;   // um
            auto fresh_key = [&](long ix, long iy) { return ((uint64_t)(uint32_t)ix << 32) | (uint32_t)iy; };
            // every point of the current triangulation too (earlier rounds, kept points in
            // thin neighbours), not only the candidate's own triangle's vertices
            for (const Point &q : w.P) fresh_cells[fresh_key((long)std::floor(q.x / fcell), (long)std::floor(q.y / fcell))].push_back(q);
            auto fresh_clear = [&](const Point &x, double r) {
                const long x0 = (long)std::floor((x.x - r) / fcell), x1 = (long)std::floor((x.x + r) / fcell);
                const long y0 = (long)std::floor((x.y - r) / fcell), y1 = (long)std::floor((x.y + r) / fcell);
                if ((x1 - x0 + 1) * (y1 - y0 + 1) > 4096) {   // large radius: scan all
                    for (auto &[k, v] : fresh_cells)
                        for (const Point &q : v) if (dist(x, q) < r) return false;
                    return true;
                }
                for (long ix = x0; ix <= x1; ++ix)
                    for (long iy = y0; iy <= y1; ++iy)
                        if (auto it = fresh_cells.find(fresh_key(ix, iy)); it != fresh_cells.end())
                            for (const Point &q : it->second) if (dist(x, q) < r) return false;
                return true;
            };
            for (int t = 0; t < (int)w.T.size(); ++t) {
                const Point &A = w.P[w.T[t][0]], &B = w.P[w.T[t][1]], &C = w.P[w.T[t][2]];
                Point cen{(A.x + B.x + C.x) / 3, (A.y + B.y + C.y) / 3};
                double area = 0.5 * std::fabs(cross(A, B, C)), hc = std::min(area_h(cen, w.R[t]), dose_h(cen, w.R[t]));
                int k = 0;   // longest edge v[k] -> v[k+1]
                for (int j = 1; j < 3; ++j)
                    if (dist(w.P[w.T[t][j]], w.P[w.T[t][(j + 1) % 3]]) > dist(w.P[w.T[t][k]], w.P[w.T[t][(k + 1) % 3]])) k = j;
                int a = w.T[t][k], bb = w.T[t][(k + 1) % 3];
                // Flow quality (M1, LOCOS): the viscous/compress flow is a
                // finite-element problem on the oxide and nitride, and needle
                // elements there stall its Newton solve (stress-dependent
                // viscosity).  A coarse oxide on a finely divided boundary
                // (the silicon side sets the interface spacing) can only
                // connect by fans of needles, so a flow-material triangle
                // below flow_min_angle gets the midpoint of its longest
                // interior edge, with a clearance relative to its own size
                // instead of the material's floor: longest-edge bisection
                // with re-triangulation, i.e. Delaunay refinement graded from
                // the boundary to the material's own size.
                const int mat_t = m.region_material[w.R[t]];
                const bool flow_mat = mat_t == SIO2 || mat_t == SINI || mat_t == OXNI;
                bool quality = false;
                double qclear = 0;
                // Respect the reference mesh's own aspect ratio: on an isotropic reference
                // (fine/longest ~ 0.87), 0.75*atan2 = 31 deg > 15 deg so lim = flow_min_angle;
                // on an anisotropic tensor-grid dielectric (e.g. SiOG glass, AR = 5..400),
                // lim scales down with the reference's own angle so we only bisect genuine
                // needles thinner than the reference, never shredding the tensor grid.
                if (flow_mat && o.flow_min_angle > 0 && !con.count(ukey(a, bb))) {
                    const double ref_ang = std::atan2(fine(cen, w.R[t]), std::max(longest(cen, w.R[t]), 1e-12));
                    const double lim = std::min(o.flow_min_angle * PI / 180, 0.75 * ref_ang);
                    double emin = 1e300;
                    for (int j = 0; j < 3; ++j) {
                        if (angle_at(w.P[w.T[t][j]], w.P[w.T[t][(j + 1) % 3]], w.P[w.T[t][(j + 2) % 3]]) < lim) quality = true;
                        emin = std::min(emin, dist(w.P[w.T[t][(j + 1) % 3]], w.P[w.T[t][(j + 2) % 3]]));
                    }
                    qclear = 0.5 * emin;
                    if (quality && 0.5 * dist(w.P[a], w.P[bb]) < std::max(o.min_split_length, o.hmin)) quality = false;
                }
                if (!quality && area <= o.grow * std::sqrt(3.0) / 4 * hc * hc) continue;
                Point x;
                if (!con.count(ukey(a, bb))) {
                    if (!split_edge.insert(ukey(a, bb)).second) continue;   // neighbour already splits it
                    x = {0.5 * (w.P[a].x + w.P[bb].x), 0.5 * (w.P[a].y + w.P[bb].y)};
                } else {
                    x = cen;
                }
                x = snap(x);
                if (Interface::Near z; iface.active() && iface.zone(x, w.R[t], z)) continue;   // the zone is structured
                // never closer than the resolution (min_split_length, 1 A), whatever the rule
                const double rclear = std::max(o.min_split_length,
                                               quality ? std::min(qclear, o.near * fine(x, w.R[t])) : o.near * fine(x, w.R[t]));
                bool clear = true;
                for (int j = 0; j < 3; ++j) clear = clear && dist(x, w.P[w.T[t][j]]) >= rclear;
                // clear of every boundary (also without the look-ahead: a point inserted
                // on top of a chain makes a sliver the encroachment repair cascades on),
                // and not where a boundary arrives within the step
                clear = clear && !near_chain(x, rclear) && !overrun(-1, x, w.R[t], rclear);
                if (clear && o.reject_encroaching && encroaches(x)) { ++rep.encroach_rejected; clear = false; }
                if (clear && iface.active()) {   // as the removal rule (3b): not closer than near x fine to a zone point
                    const double r = rclear;
                    zh.query(x, r, [&](int q) {
                        if (clear && dist(x, zh.at[q]) < r) clear = false;
                    });
                }
                clear = clear && fresh_clear(x, rclear);
                if (!clear) continue;
                fresh_cells[fresh_key((long)std::floor(x.x / fcell), (long)std::floor(x.y / fcell))].push_back(x);
                if (!keep.empty()) {   // the triangles the point goes into are re-triangulated
                    keep.erase(triple_of(w, t));
                    if (!con.count(ukey(a, bb)))
                        if (auto it = dirw.find(dkey(bb, a)); it != dirw.end()) keep.erase(triple_of(w, it->second));
                }
                g.P.push_back(x);
                layer.push_back((int)g.P.size() - 1);
                ++added;
            }
            rep.inserted_interior += added;
            if (!added) break;
        }
        // The kept edges are CDT constraints, so an edge between a kept and a new
        // triangle can be non-Delaunay: a negative box coupling, which costs SUPREM
        // dose (WP7: flat oxidation lost 5e-4 of its boron with them, 5e-5 without).
        // Flip those edges; the kept triangle on such an edge is re-triangulated.
        // Edges between two kept triangles keep their (>= keep_coupling) quality.
        if (!keep.empty()) rep.flips += delaunay_flips(w, &keep);
        lap("triangulation+insertion");
        // 5. M1.4 conforming pass (no exemptions: whatever made the
        // encroachment, the core, SUPREM's motion or a thin film of the input
        // grid).  The splits are chain vertices, so the next zone round's
        // triangulation keeps them, and step 1 of the next call does not
        // merge them away (the merged segment would be encroached).
        {
            const Conform c = conform(w, g, o.conform_angle, o.min_split_length,
                                      std::max(1000, (int)(o.conform_budget * n0)));
            rep.encroach_splits += c.splits;
            rep.flips += c.flips;
        }
        if (!iface.active() || zone_round >= 3) break;
        std::vector<int> fresh_pts;
        for (const Canon &c : g.C)
            for (int p : c.pt) {
                if ((size_t)p < chain_points0 || (p < (int)il_flag.size() && il_flag[p]) || !columned.insert(p).second) continue;
                Interface::Vertex v;
                if (!iface.vertex_at(g.P[p], v)) continue;
                v.p = p;
                for (int id : column(v, g.P[p], nullptr, std::nan(""))) fresh_pts.push_back(id);
                for (auto it = keep.begin(); it != keep.end();) {   // kept triangles on the split edge
                    const Triple &k = *it;
                    bool on = false;
                    for (int e = 0; e < 3 && !on; ++e) on = seg_dist(g.P[p], m.point[k[e]], m.point[k[(e + 1) % 3]]) < 1e-9;
                    it = on ? keep.erase(it) : std::next(it);
                }
            }
        if (fresh_pts.empty()) break;
        rep.notes.push_back("boundary layer: " + std::to_string(fresh_pts.size()) + " points for interface vertices from encroachment splits");
        for (int id : fresh_pts) {   // old triangles that now hold a point are re-triangulated
            const int t = iface.old_triangle(g.P[id]);
            if (t < 0) continue;
            Triple k{m.triangle[t].v[0], m.triangle[t].v[1], m.triangle[t].v[2]};
            std::sort(k.begin(), k.end());
            keep.erase(k);
        }
    }
    {   // the guarantee: the last zone round may have inserted columns after its pass
        const Conform c = conform(w, g, o.conform_angle, o.min_split_length,
                                  std::max(1000, (int)(o.conform_budget * n0)));
        rep.encroach_splits += c.splits;
        rep.flips += c.flips;
        rep.conform_residual = c.residual;
        if (c.residual) rep.notes.push_back(std::to_string(c.residual) + " boundary edges still above the conforming angle; " + c.detail);
    }
    lap("encroachment");
    Mesh out = assemble(m, g, w, rr);
    rep.notes.insert(rep.notes.end(), rr.notes.begin(), rr.notes.end());

    lap("assemble");
    // A working point the triangulation left unused (a candidate in a part it did not
    // mesh, a coincident duplicate) would reach SUPREM as a point without a node:
    // unreferenced points are dropped, triangles and nodes renumbered.
    std::vector<int> pid = w.pid;
    {
        std::vector<int> renum(out.point.size(), -1);
        for (const Triangle &t : out.triangle)
            for (int v : t.v) renum[v] = 0;
        int n = 0;
        for (int &r : renum) r = r == 0 ? n++ : -1;
        if (n < (int)out.point.size()) {
            rep.notes.push_back(std::to_string(out.point.size() - n) + " unused points dropped");
            std::vector<Point> pts(n);
            std::vector<int> pidn(n);
            for (size_t i = 0; i < out.point.size(); ++i)
                if (renum[i] >= 0) { pts[renum[i]] = out.point[i]; pidn[renum[i]] = pid[i]; }
            for (Triangle &t : out.triangle)
                for (int &v : t.v) v = renum[v];
            std::vector<Node> nodes;
            for (Node nd : out.node)
                if (renum[nd.point] >= 0) { nd.point = renum[nd.point]; nodes.push_back(nd); }
            out.point = std::move(pts);
            out.node = std::move(nodes);
            out.rebuild_index();
            pid = std::move(pidn);
        }
    }
    // 6. bookkeeping: origin of every point, points whose neighbourhood changed
    rep.origin.assign(out.point.size(), -1);
    rep.changed.assign(out.point.size(), 0);
    for (size_t i = 0; i < out.point.size(); ++i) {
        int p = pid[i];
        if (p >= 0 && p < n0) rep.origin[i] = p; else rep.changed[i] = 1;
    }
    std::set<std::array<int, 4>> old_tri;
    for (const Triangle &t : m.triangle) {
        std::array<int, 4> k{t.v[0], t.v[1], t.v[2], 0};
        std::sort(k.begin(), k.begin() + 3);
        k[3] = t.region;
        old_tri.insert(k);
    }
    for (const Triangle &t : out.triangle) {
        std::array<int, 4> k{rep.origin[t.v[0]], rep.origin[t.v[1]], rep.origin[t.v[2]], 0};
        std::sort(k.begin(), k.begin() + 3);
        k[3] = t.region;
        if (k[0] >= 0 && old_tri.count(k)) continue;
        rep.new_triangles++;
        for (int v : t.v) rep.changed[v] = 1;
    }
    for (const Node &n : out.node)   // a kept point that gained a material
        if (rep.origin[n.point] >= 0 && m.node_at(rep.origin[n.point], n.material) < 0) rep.changed[n.point] = 1;
    rep.kept = 0;
    for (int p : rep.origin) rep.kept += p >= 0;
    lap("bookkeeping");
    return out;
}

}  // namespace suprem_core
