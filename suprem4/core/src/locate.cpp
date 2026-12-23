#include "suprem_core/locate.hpp"
#include "suprem_core/transfer.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>

namespace suprem_core {

TriangleLocator::TriangleLocator(const Mesh &m, int material) : m_(m)
{
    if (m.triangle.empty()) return;
    // (2026-12-02, audit C6) the grid spans the searched triangles only (a material's own
    // bounding box), with cells sized by their number
    double x1 = -1e300, y1 = -1e300;
    x0_ = y0_ = 1e300;
    size_t nsel = 0;
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        if (material >= 0 && m.material_of(t) != material) continue;
        ++nsel;
        for (int v : m.triangle[t].v) {
            const Point &p = m.point[v];
            x0_ = std::min(x0_, p.x); y0_ = std::min(y0_, p.y);
            x1 = std::max(x1, p.x); y1 = std::max(y1, p.y);
        }
    }
    if (!nsel) { x0_ = y0_ = 0; x1 = y1 = 1; nsel = 1; }
    double w = std::max(x1 - x0_, 1e-12), h = std::max(y1 - y0_, 1e-12);
    cell_ = std::sqrt(w * h / (double)nsel) * 2;
    nx_ = std::max(1, std::min(4096, (int)std::ceil(w / cell_)));
    ny_ = std::max(1, std::min(4096, (int)std::ceil(h / cell_)));
    cell_ = std::max(w / nx_, h / ny_) * (1 + 1e-12);
    bucket_.assign((size_t)nx_ * ny_, {});
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        if (material >= 0 && m.material_of(t) != material) continue;
        double a = 1e300, b = 1e300, c = -1e300, d = -1e300;
        for (int v : m.triangle[t].v) {
            a = std::min(a, m.point[v].x); b = std::min(b, m.point[v].y);
            c = std::max(c, m.point[v].x); d = std::max(d, m.point[v].y);
        }
        int i0 = std::clamp((int)((a - x0_) / cell_), 0, nx_ - 1), i1 = std::clamp((int)((c - x0_) / cell_), 0, nx_ - 1);
        int j0 = std::clamp((int)((b - y0_) / cell_), 0, ny_ - 1), j1 = std::clamp((int)((d - y0_) / cell_), 0, ny_ - 1);
        for (int i = i0; i <= i1; ++i)
            for (int j = j0; j <= j1; ++j) bucket_[(size_t)j * nx_ + i].push_back(t);
    }
}

// Minimum barycentric coordinate (>= 0 inside); fills bary.
double TriangleLocator::score(int t, const Point &p, double bary[3]) const
{
    const Point &a = m_.point[m_.triangle[t].v[0]], &b = m_.point[m_.triangle[t].v[1]], &c = m_.point[m_.triangle[t].v[2]];
    double d = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
    if (d == 0) return -1e300;
    bary[1] = ((p.x - a.x) * (c.y - a.y) - (p.y - a.y) * (c.x - a.x)) / d;
    bary[2] = ((b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)) / d;
    bary[0] = 1 - bary[1] - bary[2];
    return std::min({bary[0], bary[1], bary[2]});
}

// Euclidean distance from p to triangle t (p outside it); bary: the closest point, which lies
// on the nearest edge or vertex (2026-12-02, audit C6).
double TriangleLocator::distance(int t, const Point &p, double bary[3]) const
{
    const Triangle &tr = m_.triangle[t];
    double best = 1e300;
    for (int k = 0; k < 3; ++k) {
        const Point &a = m_.point[tr.v[k]], &b = m_.point[tr.v[(k + 1) % 3]];
        const double ex = b.x - a.x, ey = b.y - a.y, l2 = ex * ex + ey * ey;
        const double u = l2 > 0 ? std::clamp(((p.x - a.x) * ex + (p.y - a.y) * ey) / l2, 0.0, 1.0) : 0.0;
        const double d = std::hypot(a.x + u * ex - p.x, a.y + u * ey - p.y);
        if (d < best) {
            best = d;
            bary[k] = 1 - u; bary[(k + 1) % 3] = u; bary[(k + 2) % 3] = 0;
        }
    }
    return best;
}

int TriangleLocator::locate(const Point &p, double bary[3]) const
{
    if (m_.triangle.empty()) return -1;
    int ci = std::clamp((int)std::floor((p.x - x0_) / cell_), 0, nx_ - 1);
    int cj = std::clamp((int)std::floor((p.y - y0_) / cell_), 0, ny_ - 1);
    // (2026-12-02, audit C6) a containing triangle (largest smallest barycentric coordinate
    // among them, as before) else the triangle at the smallest Euclidean distance.  Outside
    // points were scored by the smallest barycentric coordinate, which scales with 1 / size: a
    // coarse bulk triangle further away beat the adjacent fine surface triangle, and the
    // clipped coordinates were not the closest point.
    int best = -1; double best_d = 1e300, best_s = -1e300, b[3];
    // distance from p to the grid's box: for a point outside it (another material's point, a
    // removed point) every cell is at least this far, so the ring bound below includes it; without
    // it the search walked the whole grid for every outside point (O(N) per query, 115 s core calls)
    const double gx = std::max({x0_ - p.x, 0.0, p.x - (x0_ + nx_ * cell_)});
    const double gy = std::max({y0_ - p.y, 0.0, p.y - (y0_ + ny_ * cell_)});
    const double offset = std::hypot(gx, gy);
    auto visit = [&](int i, int j) {
        if (i < 0 || j < 0 || i >= nx_ || j >= ny_) return;
        for (int t : bucket_[(size_t)j * nx_ + i]) {
            double s = score(t, p, b);
            if (s == -1e300) continue;   // degenerate: never chosen (as before)
            double d = 0;
            if (s < -1e-12) d = distance(t, p, b);
            if (d < best_d || (d == 0 && best_d == 0 && s > best_s)) { best_d = d; best_s = s; best = t; std::copy(b, b + 3, bary); }
        }
    };
    // ring r = the perimeter of the (2r+1)^2 square around the cell, O(r) per ring.  Every
    // triangle not yet visited after ring r lies at least r cells away: the search stops when
    // the best distance is within that.
    for (int ring = 0; ring <= std::max(nx_, ny_); ++ring) {
        if (ring == 0) visit(ci, cj);
        else {
            for (int i = ci - ring; i <= ci + ring; ++i) { visit(i, cj - ring); visit(i, cj + ring); }
            for (int j = cj - ring + 1; j <= cj + ring - 1; ++j) { visit(ci - ring, j); visit(ci + ring, j); }
        }
        if (best >= 0) {
            const double lb = std::min(std::hypot(gx + ring * cell_, gy), std::hypot(gx, gy + ring * cell_));
            if (best_d <= lb) break;
        }
    }
    if (best < 0) return -1;
    if (best_d == 0 && best_s < 0) {   // inside to rounding: clip the tiny negative coordinate
        double s = 0;
        for (int k = 0; k < 3; ++k) { bary[k] = std::max(0.0, bary[k]); s += bary[k]; }
        for (int k = 0; k < 3; ++k) bary[k] = s > 0 ? bary[k] / s : 1.0 / 3;
    }
    return best;
}

SizeField::SizeField(const Mesh &m, Mode mode, double scale, double hmin, double hmax, int material)
    : m_(m), loc_(m, material), size_(m.point.size(), 0), finest_(m.point.size(), 0), mode_(mode), scale_(scale),
      hmin_(hmin), hmax_(hmax), material_(material)
{
    // Per triangle: area-equivalent size (side of the equilateral triangle of
    // equal area) and smallest altitude; per vertex: area-weighted means, so
    // degenerate (near-zero-area) triangles have no influence.
    std::vector<double> w(m.point.size(), 0);
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        if (material >= 0 && m.material_of(t) != material) continue;
        const Triangle &tr = m.triangle[t];
        double area = 0.5 * std::fabs(orient2(m, t)), lmax = 0;
        for (int k = 0; k < 3; ++k) {
            const Point &p = m.point[tr.v[k]], &q = m.point[tr.v[(k + 1) % 3]];
            lmax = std::max(lmax, std::hypot(q.x - p.x, q.y - p.y));
        }
        double h_area = std::sqrt(4 * area / std::sqrt(3.0)), h_alt = lmax > 0 ? 2 * area / lmax : 0;
        for (int v : tr.v) {
            const bool longest = mode == LONGEST || (mode == AREA_SI && m.material_of(t) != 3);
            size_[v] += area * (mode == FINEST ? h_alt : longest ? lmax : h_area);
            finest_[v] += area * h_alt;
            w[v] += area;
        }
    }
    for (size_t p = 0; p < size_.size(); ++p) {
        size_[p] = w[p] > 0 ? size_[p] / w[p] : hmax_;
        finest_[p] = w[p] > 0 ? finest_[p] / w[p] : hmax_;
    }
}

namespace {
// (2026-12-02, audit C8) peak of every species per material: the 1e-5 x peak floor of the log
// variation was taken over all materials, so a 1e21 poly gate floored a 1e15 silicon well
// profile at 1e16 and hid its gradient from the refinement.
std::map<int, std::vector<double>> peaks_by_material(const Mesh &m)
{
    std::map<int, std::vector<double>> peak;
    for (const Node &n : m.node) {
        auto &pk = peak[n.material];
        pk.resize(m.species.size(), 0.0);
        for (size_t s = 0; s < m.species.size(); ++s) pk[s] = std::max(pk[s], n.value[s]);
    }
    return peak;
}

// Per point of m: the size at which the conserved dopants vary by `decades` per element
// (1e300 where they do not vary by more than that).
std::vector<double> solution_targets(const Mesh &m, int material, double decades)
{
    const auto peaks = peaks_by_material(m);
    std::vector<double> sol(m.point.size(), 1e300);
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        const Triangle &tr = m.triangle[t];
        int mat = m.material_of(t);
        if (material >= 0 && mat != material) continue;
        auto pit = peaks.find(mat);
        if (pit == peaks.end()) continue;
        const std::vector<double> &peak = pit->second;
        double var = 0;
        for (size_t s = 0; s < m.species.size(); ++s) {
            if (!conserved_species(m.species[s]) || peak[s] <= 0) continue;
            double floor = 1e-5 * peak[s], lo = 1e300, hi = -1e300;
            for (int v : tr.v) {
                int n = m.node_at(v, mat);
                if (n < 0) continue;
                double l = std::log10(std::max(m.node[n].value[s], floor));
                lo = std::min(lo, l); hi = std::max(hi, l);
            }
            var = std::max(var, hi - lo);
        }
        if (var <= decades) continue;
        double area = 0.5 * std::fabs(orient2(m, t));
        double h = std::sqrt(4 * area / std::sqrt(3.0)) * decades / var;
        for (int v : tr.v) sol[v] = std::min(sol[v], h);
    }
    return sol;
}
}  // namespace

void SizeField::adapt_to_solution_of(const Mesh &cur, double decades, double floor_um)
{
    if (decades <= 0) return;
    if (&cur == &m_) { adapt_to_solution(decades, floor_um); return; }
    const std::vector<double> sol = solution_targets(cur, material_, decades);
    TriangleLocator lc(cur, material_);
    std::vector<char> used(m_.point.size(), 0);
    for (int t = 0; t < (int)m_.triangle.size(); ++t)
        if (material_ < 0 || m_.material_of(t) == material_)
            for (int v : m_.triangle[t].v) used[v] = 1;
    for (size_t p = 0; p < size_.size(); ++p) {
        if (!used[p]) continue;
        double b[3];
        const int t = lc.locate(m_.point[p], b);
        if (t < 0) continue;
        double h = 1e300;
        for (int v : cur.triangle[t].v) h = std::min(h, sol[v]);
        if (h < size_[p]) size_[p] = std::max(floor_um > 0 ? floor_um : finest_[p], h);
    }
}

void SizeField::adapt_to_solution(double decades, double floor_um)
{
    if (decades <= 0) return;
    const std::vector<double> sol = solution_targets(m_, material_, decades);
    // the refinement stops at the local finest size unless a floor is given (regrid hmin)
    for (size_t p = 0; p < size_.size(); ++p)
        if (sol[p] < size_[p]) size_[p] = std::max(floor_um > 0 ? floor_um : finest_[p], sol[p]);
}

void SizeField::adapt_to_potential(double dpsi_v)
{
    if (dpsi_v <= 0) return;
    const Mesh &m = m_;
    const int Si = 3;
    const double kT = 0.025852, ni = 1.0e10;
    int sAs = -1, sP = -1, sSb = -1, sB = -1;
    for (size_t s = 0; s < m.species.size(); ++s) {
        if (m.species[s] == 2) sAs = (int)s;
        if (m.species[s] == 3) sP = (int)s;
        if (m.species[s] == 4) sSb = (int)s;
        if (m.species[s] == 5) sB = (int)s;
    }
    auto psi = [&](int n) {
        const auto &v = m.node[n].value;
        double net = 0;
        if (sAs >= 0) net += v[sAs];
        if (sP >= 0) net += v[sP];
        if (sSb >= 0) net += v[sSb];
        if (sB >= 0) net -= v[sB];
        return kT * std::asinh(net / (2 * ni));
    };
    std::vector<double> sol(m.point.size(), 1e300);
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        if (m.material_of(t) != Si) continue;
        const Triangle &tr = m.triangle[t];
        double lo = 1e300, hi = -1e300;
        bool ok = true;
        for (int v : tr.v) {
            const int n = m.node_at(v, Si);
            if (n < 0) { ok = false; break; }
            const double p = psi(n);
            lo = std::min(lo, p); hi = std::max(hi, p);
        }
        if (!ok || hi - lo <= dpsi_v) continue;
        const double area = 0.5 * std::fabs(orient2(m, t));
        const double h = std::sqrt(4 * area / std::sqrt(3.0)) * dpsi_v / (hi - lo);
        for (int v : tr.v) sol[v] = std::min(sol[v], h);
    }
    // a floor of 5 A: below that the size field asks for more than a device mesh needs
    for (size_t p = 0; p < size_.size(); ++p)
        if (sol[p] < size_[p]) size_[p] = std::max(5e-4, sol[p]);
}

void SizeField::coarsen_to_solution(double decades, double factor)
{
    if (decades <= 0 || factor <= 1) return;
    const Mesh &m = m_;
    const int Si = 3;                                   // SUPREM material code of silicon
    // (2026-12-02, audit C8) silicon's own peaks (a heavily doped poly gate floored the
    // silicon profiles and let flat-looking wells coarsen)
    std::vector<double> peak(m.species.size(), 0);
    for (const Node &n : m.node)
        if (n.material == Si)
            for (size_t s = 0; s < m.species.size(); ++s) peak[s] = std::max(peak[s], n.value[s]);
    // points that may coarsen: every incident triangle is silicon and no incident
    // edge is on a boundary or interface
    std::vector<char> ok(m.point.size(), 1), seen(m.point.size(), 0);
    std::vector<double> want(m.point.size(), 1e300);
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        const Triangle &tr = m.triangle[t];
        const int mat = m.material_of(t);
        for (int k = 0; k < 3; ++k) {
            seen[tr.v[k]] = 1;
            if (mat != Si) ok[tr.v[k]] = 0;
            const int nb = tr.nb[k];
            if (nb < 0 || m.triangle[nb].region != tr.region) ok[tr.v[(k + 1) % 3]] = ok[tr.v[(k + 2) % 3]] = 0;
        }
        if (mat != Si) continue;
        double var = 0;
        for (size_t s = 0; s < m.species.size(); ++s) {
            if (!conserved_species(m.species[s]) || peak[s] <= 0) continue;
            double floor = 1e-5 * peak[s], lo = 1e300, hi = -1e300;
            for (int v : tr.v) {
                int n = m.node_at(v, mat);
                if (n < 0) continue;
                double l = std::log10(std::max(m.node[n].value[s], floor));
                lo = std::min(lo, l); hi = std::max(hi, l);
            }
            var = std::max(var, hi - lo);
        }
        const double area = 0.5 * std::fabs(orient2(m, t));
        const double h = std::sqrt(4 * area / std::sqrt(3.0));
        const double target = var > 0 ? h * decades / var : 1e300;   // size at which this element varies by `decades`
        for (int v : tr.v) want[v] = std::min(want[v], target);
    }
    for (size_t p = 0; p < size_.size(); ++p)
        if (seen[p] && ok[p] && want[p] > size_[p]) size_[p] = std::min({want[p], factor * size_[p], hmax_});
}

int SizeField::rebuild_material_aware(double decades, double si_floor, double across, double film_floor, double film_thin,
                                      double si_surface)
{
    const Mesh &m = m_;
    const int Si = 3;                                   // SUPREM material code of silicon
    const size_t np = m.point.size();
    std::vector<double> sz(np, hmax_);

    // silicon: dopant gradients (peaks taken over silicon only)
    std::vector<double> peak(m.species.size(), 0);
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        if (m.material_of(t) != Si) continue;
        for (int v : m.triangle[t].v) {
            const int n = m.node_at(v, Si);
            if (n < 0) continue;
            for (size_t s = 0; s < m.species.size(); ++s) peak[s] = std::max(peak[s], m.node[n].value[s]);
        }
    }
    if (decades > 0)
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            if (m.material_of(t) != Si) continue;
            const Triangle &tr = m.triangle[t];
            double var = 0;
            for (size_t s = 0; s < m.species.size(); ++s) {
                if (!conserved_species(m.species[s]) || peak[s] <= 0) continue;
                double floor = 1e-5 * peak[s], lo = 1e300, hi = -1e300;
                for (int v : tr.v) {
                    const int n = m.node_at(v, Si);
                    if (n < 0) continue;
                    const double l = std::log10(std::max(m.node[n].value[s], floor));
                    lo = std::min(lo, l); hi = std::max(hi, l);
                }
                var = std::max(var, hi - lo);
            }
            if (var <= 0) continue;
            const double area = 0.5 * std::fabs(orient2(m, t));
            const double h = std::sqrt(4 * area / std::sqrt(3.0)) * decades / var;   // gradient-based target
            for (int v : tr.v) sz[v] = std::min(sz[v], std::max(si_floor, h));
        }

    // other materials: local thickness.  Collect true material-boundary edges (skipping
    // internal same-material region seams, such as LOCOS SiO2 touching TEOS SiO2).
    struct Edge { int a, b; double nx, ny; };
    std::map<int, std::vector<Edge>> edges;             // material -> boundary edges
    std::vector<char> nonsi(np, 0);
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        const int mat = m.material_of(t);
        if (mat == Si) continue;
        const Triangle &tr = m.triangle[t];
        for (int v : tr.v) nonsi[v] = 1;
        for (int k = 0; k < 3; ++k) {
            const int nb = tr.nb[k];
            if (nb >= 0 && m.material_of(nb) == mat) continue;
            const int a = tr.v[(k + 1) % 3], b = tr.v[(k + 2) % 3], c = tr.v[k];
            const Point &A = m.point[a], &B = m.point[b], &C = m.point[c];
            double nx = -(B.y - A.y), ny = B.x - A.x, l = std::hypot(nx, ny);
            if (l <= 0) continue;
            nx /= l; ny /= l;
            if (nx * (C.x - A.x) + ny * (C.y - A.y) < 0) { nx = -nx; ny = -ny; }
            edges[mat].push_back({a, b, nx, ny});
        }
    }
    std::vector<double> thick(np, 1e300);
    int sized = 0;
    for (auto &kv : edges) {
        const int mat = kv.first;
        const std::vector<Edge> &E = kv.second;
        // vertex normals (sum of the incident edges' inward normals) and boundary adjacency
        std::map<int, std::pair<double, double>> vn;
        std::map<int, std::vector<int>> adj;
        for (const Edge &e : E) {
            adj[e.a].push_back(e.b);
            adj[e.b].push_back(e.a);
            for (int v : {e.a, e.b}) { auto &q = vn[v]; q.first += e.nx; q.second += e.ny; }
        }
        double x0 = 1e300, y0 = 1e300, x1 = -1e300, y1 = -1e300;
        for (const Edge &e : E)
            for (int v : {e.a, e.b}) {
                x0 = std::min(x0, m.point[v].x); y0 = std::min(y0, m.point[v].y);
                x1 = std::max(x1, m.point[v].x); y1 = std::max(y1, m.point[v].y);
            }
        const double span = std::max(x1 - x0, y1 - y0) + 1e-12;
        std::map<int, double> tv;                       // boundary vertex -> thickness
        for (auto &q : vn) {
            const int v = q.first;
            double nx = q.second.first, ny = q.second.second, l = std::hypot(nx, ny);
            if (l <= 1e-12) continue;
            nx /= l; ny /= l;
            const Point &P = m.point[v];
            double best = 1e300;
            for (const Edge &e : E) {
                if (e.a == v || e.b == v) continue;
                // Require genuinely opposite-facing boundary (within 60 deg of antiparallel):
                // dot <= 0 admitted 90.1 deg glancing hits on curved LOCOS shoulders, reporting
                // 2-5 nm thickness inside a 500 nm field oxide.
                if (e.nx * nx + e.ny * ny > -0.5) continue;
                const Point &A = m.point[e.a], &B = m.point[e.b];
                const double dx = B.x - A.x, dy = B.y - A.y;
                const double den = nx * dy - ny * dx;
                if (std::fabs(den) < 1e-300) continue;
                const double s = ((A.x - P.x) * dy - (A.y - P.y) * dx) / den;   // along the ray
                const double u = ((A.x - P.x) * ny - (A.y - P.y) * nx) / den;   // along the edge
                if (s > 1e-9 * span && u >= -1e-9 && u <= 1 + 1e-9) best = std::min(best, s);
            }
            if (best < 1e300) tv[v] = best;
        }
        // Median-filter isolated single-vertex ray glitches along boundary loops without
        // blurring genuine thin films (consecutive thin-film vertices share the same thickness).
        if (tv.size() >= 3) {
            std::map<int, double> smooth = tv;
            for (auto &q : tv) {
                auto ait = adj.find(q.first);
                if (ait == adj.end() || ait->second.size() != 2) continue;
                auto i0 = tv.find(ait->second[0]), i1 = tv.find(ait->second[1]);
                if (i0 == tv.end() || i1 == tv.end()) continue;
                double vals[3] = {i0->second, q.second, i1->second};
                std::sort(vals, vals + 3);
                smooth[q.first] = vals[1];
            }
            tv.swap(smooth);
        }
        // every point of the material: the thickness of its nearest boundary vertex
        std::vector<int> pts;
        for (int t = 0; t < (int)m.triangle.size(); ++t)
            if (m.material_of(t) == mat) for (int v : m.triangle[t].v) pts.push_back(v);
        std::sort(pts.begin(), pts.end()); pts.erase(std::unique(pts.begin(), pts.end()), pts.end());
        std::vector<std::pair<Point, double>> bv;
        for (auto &q : tv) bv.push_back({m.point[q.first], q.second});
        if (bv.empty()) continue;
        const double cell = std::max(span / 256, 1e-6);
        std::map<std::pair<int, int>, std::vector<int>> grid;
        for (int i = 0; i < (int)bv.size(); ++i)
            grid[{(int)std::floor((bv[i].first.x - x0) / cell), (int)std::floor((bv[i].first.y - y0) / cell)}].push_back(i);
        for (int p : pts) {
            const Point &P = m.point[p];
            const int ci = (int)std::floor((P.x - x0) / cell), cj = (int)std::floor((P.y - y0) / cell);
            double bd = 1e300, bt = 1e300;
            for (int r = 0; r <= 300; ++r) {
                auto check_cell = [&](int i, int j) {
                    auto it = grid.find({i, j});
                    if (it == grid.end()) return;
                    for (int k : it->second) {
                        const double d = std::hypot(bv[k].first.x - P.x, bv[k].first.y - P.y);
                        if (d < bd) { bd = d; bt = bv[k].second; }
                    }
                };
                if (r == 0) check_cell(ci, cj);
                else {
                    for (int i = ci - r; i <= ci + r; ++i) { check_cell(i, cj - r); check_cell(i, cj + r); }
                    for (int j = cj - r + 1; j <= cj + r - 1; ++j) { check_cell(ci - r, j); check_cell(ci + r, j); }
                }
                if (bd < 1e300 && bd <= r * cell) break;
            }
            if (bt < 1e300) thick[p] = std::min(thick[p], bt);
        }
    }
    // Silicon surface: exposed silicon and thin-dielectric interfaces (<= 100 nm, where shallow
    // implants and MOSFET channels live) keep at most eff_si_surface; deep interfaces under thick
    // LOCOS field oxides (> 100 nm) grade cleanly (~thick/10, capped at 40 nm) instead of packing
    // thousands of 5 nm triangles along the field-oxide bottom.  On large devices (70-150 um wide),
    // scale eff_si_surface gently with total silicon interface length so an isotropic regrid does
    // not demand 15k-30k 5 nm surface vertices before dopant gradients are even considered.
    if (si_surface > 0) {
        double si_iface_len = 0.0;
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            if (m.material_of(t) != Si) continue;
            const Triangle &tr = m.triangle[t];
            for (int k = 0; k < 3; ++k) {
                const int nb = tr.nb[k];
                const bool exposed = nb == EXPOSED;
                const bool iface = nb >= 0 && m.material_of(nb) != Si;
                if (!exposed && !iface) continue;
                const int va = tr.v[(k + 1) % 3], vb = tr.v[(k + 2) % 3];
                if (!exposed && thick[va] < 1e300 && thick[va] > 0.10 && thick[vb] < 1e300 && thick[vb] > 0.10)
                    continue;
                si_iface_len += std::hypot(m.point[vb].x - m.point[va].x, m.point[vb].y - m.point[va].y);
            }
        }
        const double eff_si_surface = std::min(0.15, std::max(si_surface, si_iface_len / 1500.0));
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            if (m.material_of(t) != Si) continue;
            const Triangle &tr = m.triangle[t];
            for (int k = 0; k < 3; ++k) {
                const int nb = tr.nb[k];
                const bool exposed = nb == EXPOSED;
                const bool iface = nb >= 0 && m.material_of(nb) != Si;
                if (!exposed && !iface) continue;
                for (int v : {tr.v[(k + 1) % 3], tr.v[(k + 2) % 3]}) {
                    double cap = eff_si_surface;
                    if (!exposed && thick[v] < 1e300 && thick[v] > 0.10)
                        cap = std::max(eff_si_surface, std::min(0.04, thick[v] / 10.0));
                    sz[v] = std::min(sz[v], cap);
                }
            }
        }
    }
    for (size_t p = 0; p < np; ++p) {
        if (!nonsi[p] || thick[p] >= 1e300) continue;
        // thick layers: `across` elements; thin films (below film_thin) one element across, which still
        // keeps the angle opposite an interface edge below 90 deg (spacing <= 2 x thickness)
        const double want = std::max(thick[p] / across, std::min(thick[p], film_thin));
        sz[p] = std::min(sz[p], std::clamp(want, film_floor, hmax_));
        ++sized;
    }
    size_ = sz;
    finest_ = sz;
    return sized;
}

double SizeField::estimate_points_for(const std::vector<double> &sz) const
{
    constexpr double kTriAreaUnit = 0.43301270189221932;   // sqrt(3) / 4
    double ntri = 0.0, nbnd = 0.0;
    for (int t = 0; t < (int)m_.triangle.size(); ++t) {
        if (material_ >= 0 && m_.material_of(t) != material_) continue;
        const Triangle &tr = m_.triangle[t];
        const double area = 0.5 * std::fabs(orient2(m_, t));
        if (area <= 0) continue;
        const double h = std::clamp(scale_ * (sz[tr.v[0]] + sz[tr.v[1]] + sz[tr.v[2]]) / 3.0, hmin_, hmax_);
        ntri += area / (kTriAreaUnit * h * h);
        for (int k = 0; k < 3; ++k) {
            const int nb = tr.nb[k];
            if (nb >= 0 && m_.triangle[nb].region == tr.region) continue;
            const int a = tr.v[(k + 1) % 3], b = tr.v[(k + 2) % 3];
            const double w = nb < 0 ? 1.0 : 0.5;
            const double le = std::hypot(m_.point[b].x - m_.point[a].x, m_.point[b].y - m_.point[a].y);
            const double he = std::clamp(scale_ * 0.5 * (sz[a] + sz[b]), hmin_, hmax_);
            nbnd += w * (le / he);
        }
    }
    return 0.5 * ntri + 0.5 * nbnd;
}

double SizeField::estimate_points() const
{
    return estimate_points_for(size_);
}

double SizeField::enforce_point_budget(double max_points)
{
    if (max_points <= 0 || size_.empty()) return 1.0;
    if (estimate_points_for(size_) <= max_points) return 1.0;
    const size_t np = m_.point.size();
    // Classify vertices so thick dielectrics and deep bulk silicon absorb coarsening before
    // silicon interfaces, poly, or thin dielectric barriers are touched.
    std::vector<char> is_si(np, 0), is_si_iface(np, 0), is_thin_diel(np, 0), is_poly(np, 0);
    for (int t = 0; t < (int)m_.triangle.size(); ++t) {
        const Triangle &tr = m_.triangle[t];
        const int mat = m_.material_of(t);
        if (mat == SI) {
            for (int v : tr.v) is_si[v] = 1;
            for (int k = 0; k < 3; ++k) {
                const int nb = tr.nb[k];
                if (nb == EXPOSED || (nb >= 0 && m_.material_of(nb) != SI)) {
                    is_si_iface[tr.v[(k + 1) % 3]] = 1;
                    is_si_iface[tr.v[(k + 2) % 3]] = 1;
                }
            }
        } else if (mat == POLY) {
            for (int v : tr.v) is_poly[v] = 1;
        } else if (mat == SIO2 || mat == OXNI) {
            for (int v : tr.v)
                if (size_[v] <= 0.015) is_thin_diel[v] = 1;
        }
    }
    // Cap per-vertex coarsening so thin/medium layers (like a 200 nm poly gate bounded by
    // fine top/bottom interfaces) never have their interior target size pushed above their
    // own thickness—which causes Mmg2d to span top-to-bottom with vertical needle triangles.
    std::vector<double> w(np, 0.0), cap(np, hmax_);
    for (size_t p = 0; p < np; ++p) {
        if (is_si_iface[p] || is_thin_diel[p]) {
            w[p] = 0.0;
        } else if (is_poly[p]) {
            w[p] = 0.25;
            cap[p] = std::min(hmax_, 0.05);      // keep >= 4 well-shaped rows across a 200 nm poly gate
        } else if (!is_si[p]) {
            w[p] = 1.0;                          // thick TEOS / LOCOS / metal bulk
        } else {
            w[p] = 0.7;                          // interior silicon bulk
        }
    }
    std::vector<double> trial(np);
    auto eval_stage1 = [&](double alpha) {
        for (size_t p = 0; p < np; ++p) trial[p] = std::min(cap[p], size_[p] * (1.0 + alpha * w[p]));
        return estimate_points_for(trial);
    };
    // Stage 1: coarsen non-critical regions only (keeping interfaces & thin barriers untouched).
    if (eval_stage1(6.0) <= max_points) {
        double lo = 0.0, hi = 6.0;
        for (int it = 0; it < 14; ++it) {
            double mid = 0.5 * (lo + hi);
            if (eval_stage1(mid) <= max_points) hi = mid;
            else lo = mid;
        }
        eval_stage1(hi);
        size_ = trial;
        return 1.0 + hi;
    }
    // Stage 2: apply moderate priority coarsening first, then bisect a uniform scale over all points.
    eval_stage1(3.0);
    std::vector<double> base = trial;
    auto eval_stage2 = [&](double u) {
        for (size_t p = 0; p < np; ++p) trial[p] = std::min(cap[p], base[p] * u);
        return estimate_points_for(trial);
    };
    double lo = 1.0, hi = 2.0;
    while (hi < 32.0 && eval_stage2(hi) > max_points) hi *= 2.0;
    for (int it = 0; it < 16; ++it) {
        double mid = 0.5 * (lo + hi);
        if (eval_stage2(mid) <= max_points) hi = mid;
        else lo = mid;
    }
    eval_stage2(hi);
    size_ = trial;
    return hi;
}

void SizeField::coarsen_boundaries(double size)
{
    auto raise = [&](int v) { size_[v] = std::max(size_[v], size / scale_); };
    for (int t = 0; t < (int)m_.triangle.size(); ++t) {
        const Triangle &tr = m_.triangle[t];
        const int mat = m_.material_of(t);
        const bool all = mat == SIO2 || mat == SINI || mat == OXNI || mat == TISI2;
        for (int k = 0; k < 3; ++k) {
            const int n = tr.nb[k];
            if (all || n < 0 || m_.triangle[n].region != tr.region) { raise(tr.v[(k + 1) % 3]); raise(tr.v[(k + 2) % 3]); }
        }
    }
}

double SizeField::operator()(const Point &p) const
{
    double b[3];
    int t = loc_.locate(p, b);
    if (t < 0) return hmax_;
    double h = 0;
    for (int k = 0; k < 3; ++k) h += b[k] * size_[m_.triangle[t].v[k]];
    return capped_ ? std::clamp(scale_ * h, hmin_, hmax_) : std::max(scale_ * h, hmin_);
}

}  // namespace suprem_core
