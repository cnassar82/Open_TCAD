// core_deposit IN.str MATERIAL THICK_UM SPACE_UM LAYERS [OUT.str]: replay a polygon deposit with the checks of the C API
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include "suprem_core/etch.hpp"
#include "suprem_core/mesh.hpp"
#include "suprem_core/str_file.hpp"
#include "suprem_core/remesh.hpp"
#include "suprem_core/suprem_check.hpp"
using namespace suprem_core;
int main(int argc, char **argv)
{
    if (argc < 6) { std::fprintf(stderr, "usage: core_deposit IN.str MATERIAL THICK_UM SPACE_UM LAYERS [OUT.str]\n"); return 2; }
    Mesh m = from_str(read_str(argv[1]));
    auto t0 = std::chrono::steady_clock::now();
    EtchResult r = polygon_deposit(m, std::atoi(argv[2]), std::atof(argv[3]), std::atof(argv[4]), std::atoi(argv[5]));
    std::printf("ok %d region %d film triangles %d merged %d, %.2f s %s\n", r.ok, r.new_region, r.band_triangles_out, r.merged,
                std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count(), r.message.c_str());
    if (!r.ok) return 1;
    for (auto &b : check_invariants(r.mesh, 5)) std::printf("INVALID %s\n", b.c_str());
    for (auto &b : check_gas_nodes(r.mesh, 5)) std::printf("GAS %s\n", b.c_str());
    SupremCheck sc = check_suprem(r.mesh, 5);
    for (auto &b : sc.messages) std::printf("SUPREM %s\n", b.c_str());
    double a0 = 0, a1 = 0, film = 0;
    for (int t = 0; t < (int)m.triangle.size(); ++t) a0 += 0.5 * std::fabs(orient2(m, t));
    for (int t = 0; t < (int)r.mesh.triangle.size(); ++t) { const double a = 0.5 * std::fabs(orient2(r.mesh, t)); a1 += a; if (r.mesh.triangle[t].region == r.new_region || r.mesh.triangle[t].region >= (int)m.region_material.size()) film += a; }
    std::printf("structure area %.9f -> %.9f (%+.3e), film %.6f\n", a0, a1 - film, a1 - film - a0, film);
    std::printf("quality: %s\n", format_quality(measure_quality(r.mesh)).c_str());
    if (argc > 6) write_str(to_str(r.mesh), argv[6]);
    return 0;
}
