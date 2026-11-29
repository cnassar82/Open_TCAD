// core_isoetch IN.str MATERIAL THICK_UM [OUT.str]: isotropic etch replay with per-material
// areas before and after (tests of the wet etch).
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <string>
#include "suprem_core/etch.hpp"
#include "suprem_core/str_file.hpp"
#include "suprem_core/mesh.hpp"
#include "suprem_core/remesh.hpp"

using namespace suprem_core;

int main(int argc, char **argv)
{
    if (argc < 4) { std::fprintf(stderr, "usage: core_isoetch IN.str MATERIAL THICK_UM [OUT.str]\n"); return 2; }
    Mesh m = from_str(read_str(argv[1]));
    const int mat = std::atoi(argv[2]);
    const double thick = std::atof(argv[3]);
    EtchResult r = isotropic_etch(m, mat, thick);
    std::printf("ok %d changed %d removed %d crossing %d crumbs %d band %d -> %d: %s\n", r.ok, r.changed, r.removed, r.crossing, r.crumbs,
                r.band_triangles_in, r.band_triangles_out, r.message.c_str());
    if (!r.ok || !r.changed) return r.ok ? 0 : 1;
    auto areas = [](const Mesh &mm) {
        std::map<int, double> a;
        for (int t = 0; t < (int)mm.triangle.size(); ++t) {
            const Triangle &tr = mm.triangle[t];
            const Point &p = mm.point[tr.v[0]], &q = mm.point[tr.v[1]], &s = mm.point[tr.v[2]];
            a[mm.material_of(t)] += 0.5 * std::fabs((q.x - p.x) * (s.y - p.y) - (q.y - p.y) * (s.x - p.x));
        }
        return a;
    };
    auto a0 = areas(m), a1 = areas(r.mesh);
    for (auto &[k, v] : a0) std::printf("material %d area %.9f -> %.9f (%+.3e)\n", k, v, a1[k], a1[k] - v);
    const Quality q = measure_quality(r.mesh);
    std::printf("points %zu -> %zu, worst coupling %.3g\n", m.point.size(), r.mesh.point.size(), q.worst_coupling);
    if (argc > 4) write_str(to_str(r.mesh), argv[4]);
    return 0;
}
