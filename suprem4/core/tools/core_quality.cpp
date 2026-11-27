// core_quality: list the negative box couplings of a SUPREM .str mesh.
//   core_quality IN.str [--min C] [--max N]
// One line per (edge, region) with coupling < C (default -1e-9): class
// (interior = non-Delaunay inside a region, iface = region interface,
// exposed / backside / reflect = outer boundary), the coupling, the opposite
// angle(s), the edge length and the materials on either side.  Summary per
// class at the end.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "suprem_core/mesh.hpp"
#include "suprem_core/str_file.hpp"

using namespace suprem_core;

namespace {
const char *mat_name(int m)
{
    static const char *n[] = {"gas", "SiO2", "SiNi", "Si", "poly", "OxNi", "Al", "PhRs", "GaAs"};
    return m >= 0 && m < 9 ? n[m] : "?";
}
double angle_at(const Point &a, const Point &b, const Point &c)   // angle at a
{
    double ux = b.x - a.x, uy = b.y - a.y, vx = c.x - a.x, vy = c.y - a.y;
    return std::atan2(std::fabs(ux * vy - uy * vx), ux * vx + uy * vy);
}
}  // namespace

int main(int argc, char **argv)
{
    if (argc < 2) { std::fprintf(stderr, "usage: core_quality IN.str [--min C] [--max N]\n"); return 2; }
    double cmin = -1e-9;
    int maxn = 50;
    for (int i = 2; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--min") && i + 1 < argc) cmin = std::atof(argv[++i]);
        else if (!std::strcmp(argv[i], "--max") && i + 1 < argc) maxn = std::atoi(argv[++i]);
    }
    Mesh m = from_str(read_str(argv[1]));
    struct E { double c = 0; int a, b, t1 = -1, t2 = -1, k1 = -1, k2 = -1, nb = BC_OFFSET; };
    std::map<std::pair<uint64_t, int>, E> edges;
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        const Triangle &tr = m.triangle[t];
        for (int k = 0; k < 3; ++k) {
            int a = tr.v[(k + 1) % 3], b = tr.v[(k + 2) % 3];
            uint64_t key = ((uint64_t)std::min(a, b) << 32) | (uint32_t)std::max(a, b);
            double ang = angle_at(m.point[tr.v[k]], m.point[a], m.point[b]);
            E &e = edges[{key, tr.region}];
            e.a = a; e.b = b;
            e.c += 0.5 / std::tan(ang);
            if (e.t1 < 0) { e.t1 = t; e.k1 = k; e.nb = tr.nb[k]; } else { e.t2 = t; e.k2 = k; }
        }
    }
    std::map<std::string, std::pair<int, double>> summary;
    int shown = 0;
    for (auto &[key, e] : edges) {
        if (e.c >= cmin) continue;
        std::string cls;
        int other = -1;
        if (e.t2 >= 0) cls = "interior";
        else if (e.nb >= 0) { cls = "iface"; other = m.material_of(e.nb); }
        else if (e.nb == EXPOSED) cls = "exposed";
        else if (e.nb == BACKSIDE) cls = "backside";
        else cls = "reflect";
        const int mat = m.region_material[key.second];
        std::string label = cls + " " + mat_name(mat) + (other >= 0 ? std::string("/") + mat_name(other) : "");
        auto &s = summary[label];
        s.first++; s.second = std::min(s.second, e.c);
        if (shown++ < maxn) {
            const Point &pa = m.point[e.a], &pb = m.point[e.b];
            const Triangle &t1 = m.triangle[e.t1];
            double ang1 = angle_at(m.point[t1.v[e.k1]], pa, pb) * 180 / M_PI, ang2 = 0;
            if (e.t2 >= 0) ang2 = angle_at(m.point[m.triangle[e.t2].v[e.k2]], pa, pb) * 180 / M_PI;
            const Point &pc = m.point[t1.v[e.k1]];
            std::printf("%-22s c %9.4f opp %6.2f %6.2f len %8.3f A  (%.5f,%.5f)-(%.5f,%.5f) apex %d (%.5f,%.5f) um pts %d %d\n",
                        label.c_str(), e.c, ang1, ang2, 1e4 * std::hypot(pa.x - pb.x, pa.y - pb.y), pa.x, pa.y, pb.x, pb.y,
                        t1.v[e.k1], pc.x, pc.y, e.a, e.b);
        }
    }
    std::printf("summary:");
    for (auto &[k, v] : summary) std::printf("  [%s] %d worst %.3g", k.c_str(), v.first, v.second);
    std::printf("\n");
    return 0;
}
