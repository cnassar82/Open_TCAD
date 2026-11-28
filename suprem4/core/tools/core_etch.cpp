// core_etch IN.str CUTTER [OUT.str]: replay a polygon etch (cutter file: material, then x y per line, um)
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include "suprem_core/etch.hpp"
#include "suprem_core/mesh.hpp"
#include "suprem_core/str_file.hpp"
#include "suprem_core/remesh.hpp"
using namespace suprem_core;
int main(int argc, char **argv)
{
    if (argc < 3) { std::fprintf(stderr, "usage: core_etch IN.str CUTTER [OUT.str]\n"); return 2; }
    Mesh m = from_str(read_str(argv[1]));
    std::ifstream f(argv[2]);
    int mat; f >> mat;
    std::vector<Point> c; double x, y;
    while (f >> x >> y) c.push_back({x, y});
    auto t0 = std::chrono::steady_clock::now();
    EtchResult r = polygon_etch(m, c, mat);
    double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("ok %d changed %d removed %d crossing %d crumbs %d band %d -> %d, %.2f s %s\n", r.ok, r.changed, r.removed, r.crossing,
                r.crumbs, r.band_triangles_in, r.band_triangles_out, sec, r.message.c_str());
    if (!r.changed) return 0;
    auto bad = check_invariants(r.mesh, 10);
    for (auto &b : bad) std::printf("INVALID %s\n", b.c_str());
    int nonpos = 0;
    for (int t = 0; t < (int)r.mesh.triangle.size(); ++t)
        if (orient2(r.mesh, t) <= 0) {
            if (nonpos++ < 5) {
                const Triangle &tr = r.mesh.triangle[t];
                std::printf("non-positive t %d (%s) mat %d: (%.7f,%.7f) (%.7f,%.7f) (%.7f,%.7f)\n", t, t < r.triangles_kept ? "kept" : "band",
                            r.mesh.material_of(t), r.mesh.point[tr.v[0]].x, r.mesh.point[tr.v[0]].y, r.mesh.point[tr.v[1]].x,
                            r.mesh.point[tr.v[1]].y, r.mesh.point[tr.v[2]].x, r.mesh.point[tr.v[2]].y);
            }
        }
    std::printf("non-positive triangles: %d (kept triangles %d)\n", nonpos, r.triangles_kept);
    std::printf("quality: %s\n", format_quality(measure_quality(r.mesh)).c_str());
    std::map<int, double> a0, a1;
    for (int t = 0; t < (int)m.triangle.size(); ++t) a0[m.material_of(t)] += 0.5 * std::fabs(orient2(m, t));
    for (int t = 0; t < (int)r.mesh.triangle.size(); ++t) a1[r.mesh.material_of(t)] += 0.5 * std::fabs(orient2(r.mesh, t));
    for (auto &[k, v] : a0) std::printf("material %d area %.9f -> %.9f (%+.3e)\n", k, v, a1[k], a1[k] - v);
    if (argc > 3) write_str(to_str(r.mesh), argv[3]);
    return 0;
}
