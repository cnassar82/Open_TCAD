// merge_rounded_points(): meshes whose added points collapse on SUPREM's float cm grid are repaired
// and still cover the same area; points of the boundary stay.
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <random>
#include <vector>

#include "../src/round_merge.hpp"

struct Pt { double x, y; };
using Tri = std::array<int, 3>;
static double snap(double um) { return (double)(float)(1e-4 * um) * 1e4; }
static double cross(const Pt &a, const Pt &b, const Pt &c) { return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x); }
static bool positive(const Pt &a, const Pt &b, const Pt &c) { return cross(a, b, c) > 0; }
#define CHECK(c) do { if (!(c)) { std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); std::exit(1); } } while (0)

struct Mesh {
    std::vector<Pt> P;
    std::vector<int> pid, R;
    std::vector<Tri> T;
    std::vector<char> req;
    double area() const { double a = 0; for (auto &t : T) a += 0.5 * cross(P[t[0]], P[t[1]], P[t[2]]); return a; }
    int bad() const { int n = 0; for (auto &t : T) n += !positive(P[t[0]], P[t[1]], P[t[2]]); return n; }
    // every edge inside is shared by two triangles in opposite directions; returns the boundary edges
    int boundary() const
    {
        std::map<std::pair<int, int>, int> e;
        for (auto &t : T)
            for (int k = 0; k < 3; ++k) CHECK((++e[{t[k], t[(k + 1) % 3]}] == 1));
        int n = 0;
        for (auto &q : e) n += !e.count({q.first.second, q.first.first});
        return n;
    }
};

// n x n squares of 0.1 um at x = 6.5 um; region 1 on the left half, 2 on the right
static Mesh grid(int n)
{
    Mesh m;
    for (int j = 0; j <= n; ++j)
        for (int i = 0; i <= n; ++i) { m.pid.push_back((int)m.P.size()); m.P.push_back({snap(6.5 + 0.1 * i), snap(0.1 * j)}); }
    for (int j = 0; j < n; ++j)
        for (int i = 0; i < n; ++i) {
            const int a = j * (n + 1) + i;
            for (Tri t : {Tri{a, a + 1, a + n + 2}, Tri{a, a + n + 2, a + n + 1}}) {
                m.T.push_back(t); m.R.push_back(i < n / 2 ? 1 : 2); m.req.push_back(0);
            }
        }
    return m;
}

int main()
{
    const double step = std::ldexp(1.0, -34) * 1e4;   // um: one float step at x = 6.5 um (0.006 A)
    std::mt19937 rng(7);
    std::uniform_real_distribution<double> u(0, 1);
    int broken = 0, merges = 0;
    for (int trial = 0; trial < 400; ++trial) {
        Mesh m = grid(4);
        const size_t np0 = m.P.size();
        const int nb = m.boundary();
        const double a0 = m.area();
        // points added next to a corner of a triangle, as Mmg does beside a very short locked edge:
        // positive before the rounding, about one float step apart
        for (int k = 0; k < 12; ++k) {
            const size_t t = rng() % (k ? std::min<size_t>(m.T.size(), 6) : 1);
            const Tri v = m.T[t];
            const int c = rng() % 3;
            const Pt &A = m.P[v[c]], &B = m.P[v[(c + 1) % 3]], &C = m.P[v[(c + 2) % 3]];
            const double r = 4 * step * u(rng) / std::max(step, std::hypot(B.x - A.x, B.y - A.y)), s = u(rng);
            Pt q{A.x + std::min(r, .4) * (s * (B.x - A.x) + (1 - s) * (C.x - A.x)),
                 A.y + std::min(r, .4) * (s * (B.y - A.y) + (1 - s) * (C.y - A.y))};
            const int p = (int)m.P.size();
            m.P.push_back(q); m.pid.push_back(-1);
            m.T[t] = {v[0], v[1], p};
            m.T.push_back({v[1], v[2], p}); m.T.push_back({v[2], v[0], p});
            for (int i = 0; i < 2; ++i) { m.R.push_back(m.R[t]); m.req.push_back(0); }
        }
        const size_t np1 = m.P.size(), nt1 = m.T.size();
        for (Pt &p : m.P) p = {snap(p.x), snap(p.y)};
        const int bad0 = m.bad();
        broken += bad0 > 0;
        int merged = -1;
        const int left = suprem_core::merge_rounded_points(m.P, m.pid, m.T, m.R, m.req, positive, merged);
        CHECK(left == 0 && m.bad() == 0);
        CHECK((merged > 0) == (bad0 > 0));
        CHECK(m.P.size() == np1 - merged && m.T.size() == nt1 - 2 * merged);   // no hole, no fold
        CHECK(m.R.size() == m.T.size() && m.req.size() == m.T.size() && m.pid.size() == m.P.size());
        CHECK(m.boundary() == nb && std::fabs(m.area() - a0) < 1e-12);
        size_t kept = 0;
        for (int id : m.pid) kept += id >= 0;
        CHECK(kept == np0);
        double left_area = 0;
        for (size_t t = 0; t < m.T.size(); ++t) left_area += m.R[t] == 1 ? 0.5 * cross(m.P[m.T[t][0]], m.P[m.T[t][1]], m.P[m.T[t][2]]) : 0;
        CHECK(std::fabs(left_area - a0 / 2) < 1e-6);
        merges += merged;
    }
    CHECK(broken > 200);
    // a healthy mesh is not touched; a collapsed triangle of boundary points is reported, not hidden
    Mesh m = grid(2);
    int merged = -1;
    CHECK(suprem_core::merge_rounded_points(m.P, m.pid, m.T, m.R, m.req, positive, merged) == 0 && merged == 0 && m.P.size() == 9);
    m.P[4] = m.P[1];
    CHECK(suprem_core::merge_rounded_points(m.P, m.pid, m.T, m.R, m.req, positive, merged) > 0 && merged == 0 && m.P.size() == 9);
    std::printf("PASS rounded mesh points: all %d collapsed meshes repaired, %d points merged\n", broken, merges);
}
