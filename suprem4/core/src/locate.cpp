#include "suprem_core/locate.hpp"
#include "suprem_core/transfer.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace suprem_core {

TriangleLocator::TriangleLocator(const Mesh &m, int material) : m_(m)
{
    if (m.triangle.empty()) return;
    double x1 = -1e300, y1 = -1e300;
    x0_ = y0_ = 1e300;
    for (const Point &p : m.point) {
        x0_ = std::min(x0_, p.x); y0_ = std::min(y0_, p.y);
        x1 = std::max(x1, p.x); y1 = std::max(y1, p.y);
    }
    double w = std::max(x1 - x0_, 1e-12), h = std::max(y1 - y0_, 1e-12);
    cell_ = std::sqrt(w * h / (double)m.triangle.size()) * 2;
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

int TriangleLocator::locate(const Point &p, double bary[3]) const
{
    if (m_.triangle.empty()) return -1;
    int ci = std::clamp((int)std::floor((p.x - x0_) / cell_), 0, nx_ - 1);
    int cj = std::clamp((int)std::floor((p.y - y0_) / cell_), 0, ny_ - 1);
    int best = -1; double best_s = -1e300, b[3];
    // ring r = the perimeter of the (2r+1)^2 square around the cell, O(r) per ring (the
    // full square was O(r^2) per ring: queries far from the material's triangles, e.g.
    // a material-specific size field evaluated elsewhere, cost O(R^3) up to R = 4096)
    auto visit = [&](int i, int j) {
        if (i < 0 || j < 0 || i >= nx_ || j >= ny_) return;
        for (int t : bucket_[(size_t)j * nx_ + i]) {
            double s = score(t, p, b);
            if (s > best_s) { best_s = s; best = t; std::copy(b, b + 3, bary); }
        }
    };
    for (int ring = 0; ring <= std::max(nx_, ny_); ++ring) {
        if (ring == 0) visit(ci, cj);
        else {
            for (int i = ci - ring; i <= ci + ring; ++i) { visit(i, cj - ring); visit(i, cj + ring); }
            for (int j = cj - ring + 1; j <= cj + ring - 1; ++j) { visit(ci - ring, j); visit(ci + ring, j); }
        }
        if (best >= 0 && (best_s >= -1e-12 || ring >= 1)) break;
    }
    if (best < 0) return -1;
    if (best_s < 0) {   // outside: clip to the nearest triangle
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

void SizeField::adapt_to_solution(double decades, double floor_um)
{
    if (decades <= 0) return;
    const Mesh &m = m_;
    std::vector<double> peak(m.species.size(), 0);
    for (const Node &n : m.node)
        for (size_t s = 0; s < m.species.size(); ++s) peak[s] = std::max(peak[s], n.value[s]);
    std::vector<double> sol(m.point.size(), 1e300);
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        const Triangle &tr = m.triangle[t];
        int mat = m.material_of(t);
        if (material_ >= 0 && mat != material_) continue;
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
    std::vector<double> peak(m.species.size(), 0);
    for (const Node &n : m.node)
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

double SizeField::operator()(const Point &p) const
{
    double b[3];
    int t = loc_.locate(p, b);
    if (t < 0) return hmax_;
    double h = 0;
    for (int k = 0; k < 3; ++k) h += b[k] * size_[m_.triangle[t].v[k]];
    return std::clamp(scale_ * h, hmin_, hmax_);
}

}  // namespace suprem_core
