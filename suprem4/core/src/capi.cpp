#include <functional>
// C entry point for SUPREM (WP6).  SUPREM writes its current structure at the
// start of every oxidation step, calls this, and reloads the result when a
// new mesh was written.
//
// Division of work: SUPREM computes velocities and moves points inside its
// time step (the motion is part of its moving-mesh diffusion solve); the core
// owns the topology.  SUPREM's own node insertion / removal / loop removal is
// switched off while the core is active.  Policy (WP6d):
//   - every call: the Lagrangian update (update_mesh / update_fields, 6b):
//     points and their values are kept, points are removed / inserted only
//     where the mesh is too fine / too coarse for the size of the grid at the
//     start of the oxidation, and the inventories are restored on the changed
//     points only; nothing is written when nothing changed;
//   - full regeneration (WP3) from the repaired shapes when the geometry has
//     an event (thin / crumb / gap / cavity of size delta; 6c will make this
//     local), SUPREM's motion left crossing boundaries, SUPREM asked for it
//     (force: collision prediction), or the update fails;
//   - SUPREM4_CORE_REGENERATE=1: the old policy (regeneration on the first
//     call and when triangles were compressed below 30 %), for comparison.
// The output is made valid in SUPREM's own representation: coordinates are
// rounded to the float cm values SUPREM will hold and any triangle that is
// flat or inverted there is repaired by edge flips evaluated on those floats,
// and the result must pass check_suprem (suprem_check.hpp) before it is written.
#include <stdexcept>
#include <set>
#include "suprem_core/etch.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>
#include <unordered_set>

#include "suprem_core/brep.hpp"
#include "suprem_core/evolve.hpp"
#include "suprem_core/locate.hpp"
#include "suprem_core/mesh.hpp"
#include "suprem_core/remesh.hpp"
#include "suprem_core/str_file.hpp"
#include "suprem_core/suprem_check.hpp"
#include "suprem_core/transfer.hpp"

extern char **environ;

using namespace suprem_core;

namespace {

double env(const char *name, double dflt)
{
    const char *v = std::getenv(name);
    return v && *v ? std::atof(v) : dflt;
}

using Key = std::array<int, 3>;
Key key_of(const Triangle &t)
{
    Key k{t.v[0], t.v[1], t.v[2]};
    std::sort(k.begin(), k.end());
    return k;
}

// exact orientation sign in SUPREM's float cm coordinates (its own predicate)
int orient_float(const Mesh &m, int a, int b, int c)
{
    float fa[2] = {suprem_float(m.point[a].x), suprem_float(m.point[a].y)};
    float fb[2] = {suprem_float(m.point[b].x), suprem_float(m.point[b].y)};
    float fc[2] = {suprem_float(m.point[c].x), suprem_float(m.point[c].y)};
    return orient2d_float_sign(fa, fb, fc);
}

uint64_t dkey(int a, int b) { return ((uint64_t)(uint32_t)a << 32) | (uint32_t)b; }

void rebuild_neighbours(Mesh &m, const std::map<std::pair<int, int>, int> &code)
{
    std::unordered_map<uint64_t, int> dir;
    for (int t = 0; t < (int)m.triangle.size(); ++t)
        for (int k = 0; k < 3; ++k) dir[dkey(m.triangle[t].v[k], m.triangle[t].v[(k + 1) % 3])] = t;
    for (Triangle &t : m.triangle)
        for (int j = 0; j < 3; ++j) {
            int a = t.v[(j + 1) % 3], b = t.v[(j + 2) % 3];
            auto it = dir.find(dkey(b, a));
            if (it != dir.end()) { t.nb[j] = it->second; continue; }
            auto c = code.find({std::min(a, b), std::max(a, b)});
            t.nb[j] = c == code.end() ? BC_OFFSET : c->second;
        }
}

// Regions left without triangles (a film of about twice the resolution welded away by the
// update, or emptied by a merge) are dropped and the rest renumbered (audit R5).  Before,
// the SUPREM contract rejected the update ("region N has no triangles") and the core fell
// back to a full regeneration that doubled the points (SubCmos native oxide).
int drop_empty_regions(Mesh &m)
{
    std::vector<int> used(m.region_material.size(), 0);
    for (const Triangle &t : m.triangle) used[t.region] = 1;
    std::vector<int> map(m.region_material.size(), -1);
    std::vector<int> mats;
    for (size_t r = 0; r < used.size(); ++r)
        if (used[r]) { map[r] = (int)mats.size(); mats.push_back(m.region_material[r]); }
    const int dropped = (int)(m.region_material.size() - mats.size());
    if (!dropped) return 0;
    for (Triangle &t : m.triangle) t.region = map[t.region];
    m.region_material = mats;
    return dropped;
}

// Outer boundary by geometry (audit, 2026-11-28): a face without a neighbouring triangle is
// a reflecting side on x = xmin / xmax (a face closer to vertical than horizontal), the
// backside on y = ymax (closer to horizontal), and the ambient surface otherwise.  A face's
// default code is BC_OFFSET, so a meshing path that forgot to set a code silently made a
// reflecting wall: a regenerated poly film's top surface was BC_OFFSET and a
// 2e16 phosphorus implant vanished (no surface to enter).  Gas nodes then sit exactly on the
// exposed and backside points (added with zero values, stale ones removed).  Returns the
// faces recoded.
int outer_boundary_by_geometry(Mesh &m)
{
    if (m.point.empty()) return 0;
    double xmin = 1e300, xmax = -1e300, ymax = -1e300;
    for (const Point &p : m.point) { xmin = std::min(xmin, p.x); xmax = std::max(xmax, p.x); ymax = std::max(ymax, p.y); }
    // the domain sides drift by up to ~1 A (moving interfaces next to them): side faces are
    // those within the core's resolution of xmin / xmax (a 0.1 A tolerance called a ragged side
    // face exposed, gave it gas nodes, and SUPREM's implant then found no surface at all)
    const double tol = kResolutionUm;
    int recoded = 0;
    for (Triangle &t : m.triangle)
        for (int j = 0; j < 3; ++j) {
            if (t.nb[j] >= 0) continue;
            const Point &a = m.point[t.v[(j + 1) % 3]], &b = m.point[t.v[(j + 2) % 3]];
            int code = EXPOSED;
            // a side face also runs along the side: a short top-surface face that ends at the side
            // has both ends within tol of it too (2026-12-12: a 4.6 A piece of an etch front at the
            // UCB CMOS161 PMOS pad-oxide strip was recoded reflecting, its inner end snapped onto
            // the side flattened its triangle, and the repair moved silicon: "polygon etch changed
            // the area of an unetched material")
            const bool along = std::fabs(a.x - b.x) <= std::fabs(a.y - b.y);
            const bool left = along && std::fabs(a.x - xmin) < tol && std::fabs(b.x - xmin) < tol;
            const bool right = along && std::fabs(a.x - xmax) < tol && std::fabs(b.x - xmax) < tol;
            if (left || right) {
                code = BC_OFFSET;
                // a reflecting face must lie on the side exactly: SUPREM's oxide mesh patch
                // panicked ("Invalid mesh patch input", neumann face not parallel to an axis)
                // on side faces whose ends had drifted up to 4.5 A off x = xmax
                const double xs = left ? xmin : xmax;
                m.point[t.v[(j + 1) % 3]].x = xs;
                m.point[t.v[(j + 2) % 3]].x = xs;
            }
            else if (!along && std::fabs(a.y - ymax) < tol && std::fabs(b.y - ymax) < tol)
                code = BACKSIDE;   // likewise the backside runs along y = ymax
            if (t.nb[j] != code) { t.nb[j] = code; ++recoded; }
        }
    std::set<int> need;
    for (const Triangle &t : m.triangle)
        for (int j = 0; j < 3; ++j)
            if (t.nb[j] == EXPOSED || t.nb[j] == BACKSIDE) { need.insert(t.v[(j + 1) % 3]); need.insert(t.v[(j + 2) % 3]); }
    bool changed = false;
    {   // gas nodes exactly on the exposed and backside points
        std::vector<Node> kept;
        kept.reserve(m.node.size());
        for (const Node &n : m.node) {
            if (n.material == GAS && !need.count(n.point)) { changed = true; continue; }
            kept.push_back(n);
        }
        if (changed) { m.node = kept; m.rebuild_index(); }
    }
    for (int p : need)
        if (m.node_at(p, GAS) < 0) {
            Node n; n.point = p; n.material = GAS; n.value.assign(m.species.size(), 0.0);
            m.node.push_back(n); changed = true;
        }
    if (changed) m.rebuild_index();
    return recoded;
}

// Round to SUPREM's floats, then flip interior edges of triangles that are
// not positive there.  Returns the number of triangles still not positive.
int float_repair(Mesh &m, int &flips)
{
    for (Point &p : m.point) {
        p.x = (double)(float)(1e-4 * p.x) * 1e4;
        p.y = (double)(float)(1e-4 * p.y) * 1e4;
    }
    std::map<std::pair<int, int>, int> code;
    for (const Triangle &t : m.triangle)
        for (int j = 0; j < 3; ++j)
            if (t.nb[j] < 0) {
                int a = t.v[(j + 1) % 3], b = t.v[(j + 2) % 3];
                code[{std::min(a, b), std::max(a, b)}] = t.nb[j];
            }
    auto bad_count = [&]() {
        int n = 0;
        for (const Triangle &t : m.triangle) n += orient_float(m, t.v[0], t.v[1], t.v[2]) <= 0;
        return n;
    };
    // (2026-12-02, audit C4) every independent flip of a pass is applied (one flip per pass and
    // an O(N) neighbour rebuild after each capped the repair at 200 flips); triangles flipped in
    // a pass are not used again until the neighbours are rebuilt at the end of the pass.  A flip
    // whose new diagonal (c, d) already exists elsewhere is refused: it would make that edge
    // shared by three or four triangles.  Both new triangles must be positive in SUPREM's
    // floats, which also excludes folded (non-convex) quads.
    auto ukey_of = [](int a, int b) { return a < b ? dkey(a, b) : dkey(b, a); };
    std::unordered_set<uint64_t> edges;
    for (const Triangle &t : m.triangle)
        for (int k = 0; k < 3; ++k) edges.insert(ukey_of(t.v[k], t.v[(k + 1) % 3]));
    for (int pass = 0; pass < 200; ++pass) {
        int done = 0;
        std::vector<char> touched(m.triangle.size(), 0);
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            if (touched[t]) continue;
            const Triangle tr = m.triangle[t];
            if (orient_float(m, tr.v[0], tr.v[1], tr.v[2]) > 0) continue;
            for (int j = 0; j < 3; ++j) {
                int u = tr.nb[j];
                if (u < 0 || touched[u] || m.triangle[u].region != tr.region) continue;
                int c = tr.v[j], a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3];
                const Triangle tu = m.triangle[u];
                int d = -1;
                for (int k = 0; k < 3; ++k)
                    if (tu.v[k] != a && tu.v[k] != b) d = tu.v[k];
                if (d < 0 || d == c || edges.count(ukey_of(c, d))) continue;
                if (orient_float(m, c, a, d) <= 0 || orient_float(m, c, d, b) <= 0) continue;
                Triangle n1 = tr, n2 = tu;
                n1.v[0] = c; n1.v[1] = a; n1.v[2] = d;
                n2.v[0] = c; n2.v[1] = d; n2.v[2] = b;
                m.triangle[t] = n1;
                m.triangle[u] = n2;
                edges.erase(ukey_of(a, b));
                edges.insert(ukey_of(c, d));
                touched[t] = touched[u] = 1;
                ++flips;
                ++done;
                break;
            }
        }
        if (!done) break;
        rebuild_neighbours(m, code);
    }
    return bad_count();
}

// state kept between calls (the core runs inside SUPREM's process)
struct State {
    bool have_reference = false;
    Mesh reference;                    // grid at the start of oxidation: target sizes
    int calls = 0;
    std::map<std::string, double> param;   // from SUPREM (suprem_core_set_param)
    std::map<Key, double> built_area;  // triangles of the last mesh the core wrote
    bool have_written = false;         // lazy update: quality of the last mesh written
    Quality written;
    int lazy_skips = 0;
    size_t budget_regen_failed_pts = 0; // avoid repeating failed budget regens every step
};
State &state()
{
    static State s;
    return s;
}

double max_points_limit(const State &st)
{
    auto it = st.param.find("max_points");
    if (it != st.param.end() && it->second >= 0.0) return it->second;
    return env("SUPREM4_MAX_POINTS", 25000.0);
}

double material_area(const Mesh &m, int mat)
{
    double a = 0.0;
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        int r = m.triangle[t].region;
        if (r >= 0 && r < (int)m.region_material.size() && m.region_material[r] == mat)
            a += std::fabs(orient2(m, t)) * 0.5;
    }
    return a;
}

double default_hmax(const Mesh &m)
{
    if (m.point.empty()) return 0.5;
    double x0 = 1e300, y0 = 1e300, x1 = -1e300, y1 = -1e300;
    for (const Point &p : m.point) {
        x0 = std::min(x0, p.x); y0 = std::min(y0, p.y);
        x1 = std::max(x1, p.x); y1 = std::max(y1, p.y);
    }
    const double w = x1 - x0, h = y1 - y0;
    const double span = std::max(w, h), mindim = std::min(w, h);
    // 0.5 um for small devices (span <= 10 um); scales up to 5% of span
    // (bounded by half the thinner dimension) for large devices (70-150 um).
    return std::max(0.5, std::min(0.05 * span, 0.5 * mindim));
}

// 90th-percentile aspect ratio (longest edge / smallest altitude) of silicon triangles.
// When surface_depth_um > 0, restricts to silicon triangles within that depth of the
// topmost silicon vertex so deep coarse bulk rows do not dilute the active/implant layer.
double silicon_p90_aspect_ratio(const Mesh &m, double surface_depth_um = 0.0)
{
    double y_top = 1e300;
    if (surface_depth_um > 0.0) {
        for (int t = 0; t < (int)m.triangle.size(); ++t) {
            if (m.material_of(t) != SI) continue;
            for (int v : m.triangle[t].v) y_top = std::min(y_top, m.point[v].y);
        }
    }
    std::vector<double> ars;
    ars.reserve(m.triangle.size());
    for (int t = 0; t < (int)m.triangle.size(); ++t) {
        if (m.material_of(t) != SI) continue;
        const Triangle &tr = m.triangle[t];
        const Point &a = m.point[tr.v[0]], &b = m.point[tr.v[1]], &c = m.point[tr.v[2]];
        if (surface_depth_um > 0.0) {
            const double cy = (a.y + b.y + c.y) / 3.0;
            if (cy > y_top + surface_depth_um) continue;
        }
        const double lmax = std::max({std::hypot(b.x - a.x, b.y - a.y),
                                      std::hypot(c.x - b.x, c.y - b.y),
                                      std::hypot(a.x - c.x, a.y - c.y)});
        const double area2 = std::fabs((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x));
        if (area2 <= 0 || lmax <= 0) continue;
        const double alt = area2 / lmax;
        ars.push_back(lmax / alt);
    }
    if (ars.empty()) return 1.0;
    const size_t idx = (size_t)(0.90 * (double)(ars.size() - 1));
    std::nth_element(ars.begin(), ars.begin() + idx, ars.end());
    return ars[idx];
}

// Safe material-aware Mmg2d coarsening to enforce a point budget while preserving exact
// material boundaries and dopant inventory (avoids destructive Clipper polygon merges).
// Thin dielectric barriers (a gate oxide between silicon and poly, <= SUPREM4_THIN_FILM_MAX_THICK_UM)
// keep structured layers through every material-aware regeneration: the budget regrid, the
// `regrid` command, the geometry fallback and the device mesh all take their layering here.
// (2026-12-12: the etch fallback regeneration used the RemeshOptions defaults, 2 layers, and a
// spacer etch whose local repair failed left the Sub-CMOS 15 nm gate oxide 3 node rows thick;
// source/drain phosphorus then reached the channel in the anneal.)  Returns false when layering
// is switched off (SUPREM4_THIN_FILM_LAYERS < 2).
bool thin_barrier_layers(RemeshOptions &o)
{
    const int tf_layers = (int)env("SUPREM4_THIN_FILM_LAYERS", 4.0);
    if (tf_layers < 2) { o.film_threshold = 0; return false; }
    o.film_threshold = env("SUPREM4_THIN_FILM_MAX_THICK_UM", 0.03);
    o.film_barriers_only = true;
    o.film_layers = (3 * tf_layers + 1) / 2;
    o.film_min_layer = kResolutionUm;
    return true;
}

// why a rebuilt mesh whose interior refinement failed (RemeshReport::refined) is refused
constexpr const char *kUnrefined = "the mesher could not refine the interior";

bool try_budget_remesh(const Mesh &src, double budget, Mesh &out, TransferReport &tr, std::string &why)
{
    const char *ma = std::getenv("SUPREM4_REGRID_MATERIAL_AWARE");
    if (ma && std::string(ma) == "0") { why = "material-aware regrid disabled"; return false; }
    const double si_area_in = material_area(src, SI);
    RemeshOptions o;
    o.hmax = default_hmax(src);
    o.scale = 1.0;
    o.solution_decades = env("SUPREM4_CORE_SOLUTION_DECADES", 0.25);
    o.coarsen_factor = 2.0;
    o.material_aware = true;
    o.size_mode = "area_si";
    o.keep_chains = false;
    o.coarsen_rel = env("SUPREM4_REGRID_CHAIN_REL", 0.01);
    o.film_across = env("SUPREM4_REGRID_FILM_ACROSS", o.film_across);
    o.film_floor = env("SUPREM4_REGRID_FILM_FLOOR", o.film_floor);
    o.film_thin = env("SUPREM4_REGRID_FILM_THIN", o.film_thin);
    o.si_surface = env("SUPREM4_REGRID_SI_SURFACE", o.si_surface);
    o.si_floor = env("SUPREM4_REGRID_SI_FLOOR", o.si_floor);
    thin_barrier_layers(o);
    o.max_points = 0.90 * budget;
    o.float_cm_grid = true;
    RemeshReport rep;
    for (int attempt = 0; attempt < 3; ++attempt) {
        rep = RemeshReport();
        out = remesh(src, o, rep);
        if ((double)out.point.size() <= 1.02 * budget || attempt == 2) break;
        const double ratio = (double)out.point.size() / budget;
        o.scale *= std::sqrt(ratio) * 1.08;
        o.max_points = std::max(0.25 * budget, o.max_points / (ratio * 1.08));
    }
    if (!rep.refined) { why = kUnrefined; return false; }
    if (out.point.size() >= src.point.size()) { why = "remesh not smaller"; return false; }
    outer_boundary_by_geometry(out);
    int flips = 0;
    if (int still = float_repair(out, flips)) {
        why = "remesh float_repair failed (" + std::to_string(still) + ")";
        return false;
    }
    tr = TransferReport();
    transfer_fields(src, out, tr);
    if (tr.max_rel_final > 1e-3) {
        why = "remesh inventory error " + std::to_string(tr.max_rel_final);
        return false;
    }
    const double si_area_out = material_area(out, SI);
    if (si_area_in > 0.0 && std::fabs(si_area_out - si_area_in) > 1e-3 * si_area_in) {
        why = "remesh changed Si area";
        return false;
    }
    SupremCheck sc = check_suprem(out, 5);
    if (!sc.ok()) { why = "remesh check_suprem failed"; return false; }
    auto bad = check_invariants(out);
    if (!bad.empty()) { why = "remesh invariant: " + bad.front(); return false; }
    return true;
}

}  // namespace

// Parameters from SUPREM, set before a call: "oxide_grid_um" (method
// grid.oxide: lower bound of the oxide target size, the spacing SUPREM's own
// grid_add would use for grown oxide).
extern "C" void suprem_core_set_param(const char *name, double value)
{
    if (name) state().param[name] = value;
}

// Forget the reference mesh, parameters and call count (a new process flow;
// core_replay between sequences).
extern "C" void suprem_core_reset(void)
{
    state() = State{};
}

namespace {
// One core call.  geometry: after an etch / deposit (M1.5) instead of an
// oxidation step: the structure SUPREM's etch / deposit code produced is its
// own size reference (nothing is coarsened or refined towards an older grid),
// there is no motion (no look-ahead), and it becomes the reference of the
// oxidations that follow.  Either way the mesh goes through the same local
// event repair, the M1.4 conforming pass and the SUPREM contract.
int core_call(const char *in_path, const char *out_path, double delta_um, double min_coupling, int force, bool geometry,
              char *msg, int msglen)
{
    auto say = [&](const std::string &s) {
        if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str());
    };
    // M1.5 resolution re-run (below): depth of the current call
    static int depth = 0;
    std::string budget_backup;   // an over-budget update set aside (point budget)
    size_t budget_points = 0;
    Quality budget_quality;      // its quality (the lazy-update reference if it is kept)
    auto keep_update = [&](const std::string &why_regen) {
        std::rename(budget_backup.c_str(), out_path);
        // (2026-12-02, audit C2) the kept update is the mesh SUPREM reloads: it becomes the
        // lazy-update reference (st.written stayed at the previous call's mesh)
        state().budget_regen_failed_pts = budget_points;

        std::fprintf(stderr, "[point-budget] %s; the update (%zu points) is kept\n", why_regen.c_str(), budget_points);
        say("update over the point budget kept (" + why_regen + "), " + std::to_string(budget_points) + " points");
        return 1;
    };
    try {
        State &st = state();
        // test data: every input.  A dump that cannot be written is reported and skipped: it never
        // changes the result (before 2026-12-10 its exception skipped the whole call, so a missing
        // dump directory quietly ran SUPREM's own mesh update instead of the core's)
        if (const char *dump = std::getenv("SUPREM4_CORE_DUMP"); dump && *dump && depth == 0) try {
            static int n = 0;
            char name[1024];
            std::error_code ec;
            std::filesystem::create_directories(dump, ec);
            std::snprintf(name, sizeof name, "%s/core_in_%04d.str", dump, n);
            write_str(read_str(in_path), name);
            // sidecar: everything else the call depends on (core_replay restores it)
            std::snprintf(name, sizeof name, "%s/core_in_%04d.call", dump, n++);
            if (FILE *f = std::fopen(name, "w")) {
                std::fprintf(f, "delta_um %.17g\nmin_coupling %.17g\nforce %d\ngeometry %d\n", delta_um, min_coupling, force, geometry ? 1 : 0);
                for (const auto &[k, v] : st.param) std::fprintf(f, "param %s %.17g\n", k.c_str(), v);
                for (const char *const *e = environ; *e; ++e)
                    if (std::strncmp(*e, "SUPREM4_CORE_", 13) == 0 && std::strncmp(*e, "SUPREM4_CORE_DUMP", 17) != 0 &&
                        std::strncmp(*e, "SUPREM4_CORE_TMP", 16) != 0)
                        std::fprintf(f, "env %s\n", *e);
                std::fclose(f);
            }
        } catch (const std::exception &e) {
            static bool told = false;
            if (!told) std::fprintf(stderr, "[geometry-core] SUPREM4_CORE_DUMP: %s (dump skipped, the call runs)\n", e.what());
            told = true;
        }
        Mesh m = from_str(read_str(in_path));
        int merges = 0;   // etch / deposit: one region per connected piece of a material (after the update)
        // deposit: the new film (SUPREM's region index, its thickness and divisions), for this call only
        int film_region = -1, film_layers = 0;
        double film_thick = 0;
        if (geometry && depth == 0) {
            auto take = [&](const char *k) {
                auto it = st.param.find(k);
                double v = it == st.param.end() ? -1 : it->second;
                if (it != st.param.end()) st.param.erase(it);
                return v;
            };
            const double r = take("deposit_region"), mat = take("deposit_material");
            film_layers = (int)take("deposit_layers");
            film_thick = take("deposit_thick_um");
            if (r >= 0 && r < (double)m.region_material.size() && m.region_material[(int)r] == (int)mat) film_region = (int)r;
        }
        // (2026-12-02, audit C2) deposit metadata is for the geometry call right after the
        // deposit only: an oxidation call drops what an unconsumed deposit left behind
        if (!geometry && depth == 0)
            for (const char *k : {"deposit_region", "deposit_material", "deposit_layers", "deposit_thick_um"}) st.param.erase(k);
        // (2026-12-02, audit C2) a geometry call's reference is SUPREM's structure as given
        // (depth 0); the resolution re-run polishes towards that same reference instead of
        // overwriting it with the first pass's output
        // (2026-12-03) reference/written bookkeeping as before the audit's C2 change: refreshing them at
        // every depth and after kept/no-op updates defeated the lazy update (core calls 1 s -> 30-115 s,
        // CMOS161 NMOS stalled in the first oxidation; measured by hunk bisection)
        if (!st.have_reference || geometry) {
            st.reference = m;
            st.have_reference = true;
            st.budget_regen_failed_pts = 0;
        }
        if (depth == 0) ++st.calls;
        bool valid;
        {
            std::vector<std::string> pr;
            Brep b = extract_brep(m, pr);
            valid = pr.empty() && check_brep(m, b, 1).empty();
        }
        std::vector<Shape> shapes = mesh_shapes_union(m);
        RepairOptions ro;
        ro.delta = delta_um;
        std::vector<RepairEvent> ev = repair_shapes(shapes, ro);
        (void)min_coupling;
        const bool regen_only = env("SUPREM4_CORE_REGENERATE", 0) != 0;   // old policy (comparison)
        std::string why;
        if (!valid) why += "crossing boundaries; ";
        if (regen_only && !ev.empty()) why += std::to_string(ev.size()) + " events; ";
        if (regen_only && force) why += "forced; ";
        if (regen_only && st.calls == 1) why += "first step; ";
        if (regen_only && st.calls > 1) {
            int squeezed = 0;
            for (size_t t = 0; t < m.triangle.size(); ++t) {
                auto it = st.built_area.find(key_of(m.triangle[t]));
                squeezed += it != st.built_area.end() && std::fabs(orient2(m, (int)t)) * 0.5 < 0.3 * it->second;
            }
            if (squeezed) why += std::to_string(squeezed) + " compressed triangles; ";
        }

        char buf[1024];
        // validity in SUPREM's representation, then write; returns the check failure or ""
        auto finish = [&](Mesh &fresh, int &flips) -> std::string {
            if (int rc = outer_boundary_by_geometry(fresh)) std::fprintf(stderr, "[geometry-core] outer boundary: %d faces recoded by geometry\n", rc);
            int still = float_repair(fresh, flips);
            if (still) return std::to_string(still) + " triangles not positive in SUPREM float coordinates";
            auto bad = check_invariants(fresh, 3);
            auto gas = check_gas_nodes(fresh, 3);
            bad.insert(bad.end(), gas.begin(), gas.end());
            if (!bad.empty()) return "invalid: " + bad.front();
            SupremCheck sc = check_suprem(fresh, 3);   // WP6a: never hand SUPREM a mesh it cannot reload or move
            if (!sc.ok()) return "violates the SUPREM contract: " + (sc.messages.empty() ? std::string("?") : sc.messages.front());
            write_str(to_str(fresh), out_path);
            return "";
        };
        // Lazy update (2026-11-28, SUPREM4_CORE_LAZY, default on): an oxidation step that left
        // the mesh healthy needs no update.  The update re-meshed a ~5k-point band on every step
        // (S/D anneal: 5.8 s of each step) although the interface moved < 1 A.  SUPREM edits the
        // mesh between calls (vertical-model grid steps renumber it), so health is judged without
        // triangle identity, against what the core last wrote: no events, valid B-rep, no box
        // coupling below -0.01, no edge below 0.8 x the resolution, and no more than a few extra
        // triangles below 10 degrees (slivers from the sweeping interface).
        if (!geometry && !force && depth == 0 && why.empty() && ev.empty() && st.calls > 1 && !regen_only &&
            st.have_written && env("SUPREM4_CORE_LAZY", 1) != 0) {
            const Quality q0 = measure_quality(m);
            double emin = 1e300;
            for (const Triangle &t : m.triangle)
                for (int k = 0; k < 3; ++k)
                    emin = std::min(emin, std::hypot(m.point[t.v[k]].x - m.point[t.v[(k + 1) % 3]].x, m.point[t.v[k]].y - m.point[t.v[(k + 1) % 3]].y));
            const int extra = q0.below_10 - st.written.below_10;
            const bool healthy = q0.significant_negative == 0 && emin >= 0.8 * kResolutionUm &&
                                 extra <= std::max(5, st.written.below_10 / 100) && st.lazy_skips < (int)env("SUPREM4_CORE_LAZY_MAX", 50);
            if (std::getenv("SUPREM4_CORE_LAZY_DIAG"))
                std::fprintf(stderr, "[lazy] neg %d emin %.3g A below10 %d (written %d) skips %d -> %s\n", q0.significant_negative, emin * 1e4,
                             q0.below_10, st.written.below_10, st.lazy_skips, healthy ? "skip" : "update");
            if (healthy) { ++st.lazy_skips; say("ok (mesh healthy, no update)"); return 0; }
        }
        // WP6c: events applied locally to the mesh (no point created or moved)
        Mesh geom;
        LocalRepairReport lr;
        std::string local;
        bool have_geom = false;
        if (why.empty() && !regen_only) {   // also without events: needles below the shapes' resolution
            geom = m;
            // (2026-12-02, audit C8) the first round reuses the events found above on the same mesh
            bool ok = apply_events_locally(geom, ro, lr, nullptr, 3, &ev);
            if (ok && !lr.relabeled && !lr.removed && !lr.filled && !lr.needles && !lr.contacts) {
                // nothing changed: the plain update
            } else if (ok) {
                std::vector<std::string> pr;
                Brep b = extract_brep(geom, pr);
                if (pr.empty() && check_brep(geom, b, 1).empty()) {
                    have_geom = true;
                    std::snprintf(buf, sizeof buf, "%zu events local (relabelled %d, removed %d, filled %d, needles %d, contacts %d, welds %d, split %d); ",
                                  ev.size(), lr.relabeled, lr.removed, lr.filled, lr.needles, lr.contacts, lr.welds, lr.split);
                    local = buf;
                } else {
                    why += std::to_string(ev.size()) + " events, local repair left an invalid B-rep; ";
                }
            } else {
                why += std::to_string(ev.size()) + " events, local repair failed (" +
                       (lr.notes.empty() ? std::string("?") : lr.notes.back()) + "); ";
            }
        }
        // WP6d: the Lagrangian update (6b) on every regular step
        std::string update_failure;
        if (why.empty() && !regen_only) {
            const Mesh &g0 = have_geom ? geom : m;
            UpdateOptions uo;
            uo.hmax = env("SUPREM4_CORE_HMAX", default_hmax(m));
            uo.scale = env("SUPREM4_CORE_SCALE", uo.scale);
            uo.solution_decades = env("SUPREM4_CORE_SOLUTION_DECADES", uo.solution_decades);
            uo.float_cm_grid = true;
            // M1 interface boundary layer (off unless SUPREM4_CORE_INTERFACE_H > 0, um)
            uo.interface_h = env("SUPREM4_CORE_INTERFACE_H", uo.interface_h);
            uo.interface_depth = env("SUPREM4_CORE_INTERFACE_DEPTH", uo.interface_depth);
            uo.interface_growth = env("SUPREM4_CORE_INTERFACE_GROWTH", uo.interface_growth);
            uo.flow_min_angle = env("SUPREM4_CORE_FLOW_MIN_ANGLE", uo.flow_min_angle);
            uo.reject_encroaching = env("SUPREM4_CORE_REJECT_ENCROACHING", 1) != 0;
            uo.conform_angle = env("SUPREM4_CORE_CONFORM_ANGLE", uo.conform_angle);
            uo.align_films = env("SUPREM4_CORE_ALIGN_FILMS", 1) != 0;
            uo.dose_error = env("SUPREM4_CORE_DOSE_ERROR", 0.0);
            // M1.2 look-ahead: SUPREM's wanted step (SUPREM4_CORE_LOOKAHEAD=0: off)
            if (geometry) {   // etch / deposit: SUPREM's sub-angstrom debris goes (segments < 1 A within the 1 A chord tolerance)
                for (int mat : m.region_material) uo.min_size[mat] = env("SUPREM4_CORE_GEOMETRY_FLOOR", 3 * kResolutionUm);
                uo.cut_snap = env("SUPREM4_CORE_CUT_SNAP", 0.05);
            } else {   // oxidation: motion look-ahead and the grown-oxide floor
                if (auto it = st.param.find("step_dt_s"); it != st.param.end() && env("SUPREM4_CORE_LOOKAHEAD", 1) != 0)
                    uo.step_dt = std::max(0.0, it->second);
                if (auto it = st.param.find("oxide_grid_um"); it != st.param.end() && it->second > 0)
                    uo.min_size[SIO2] = env("SUPREM4_CORE_OXIDE_H", it->second);
                // ... not inside a thin dielectric barrier (a gate oxide under poly, not growing)
                uo.barrier_thick = env("SUPREM4_THIN_FILM_MAX_THICK_UM", 0.03);
            }
            if (force) uo.keep_triangles = false;   // SUPREM predicts squeezed elements: full Delaunay triangulation
            // layers suit films where dopants diffuse (poly, silicon, metal); the flow materials
            // (oxide, nitride, oxynitride) need near-isotropic triangles for the viscous solve,
            // and the flow-quality rule would bisect the layer cells again (+60 % points)
            const bool flow_film = film_region >= 0 && (m.region_material[film_region] == SIO2 ||
                                   m.region_material[film_region] == SINI || m.region_material[film_region] == OXNI);
            // off by default (2026-11-29): polygon_deposit now builds a graded film interior; the
            // layered pass replaced it with columns at the bottom vertices' lateral spacing (10 A on
            // TiSi2) but thickness/divisions apart vertically - stripes and fans through the CMOS180
            // Al.  SUPREM4_CORE_LAYERED_FILM=1 restores it.
            if (film_region >= 0 && !flow_film && env("SUPREM4_CORE_LAYERED_FILM", 0) != 0) {
                uo.film_region = film_region;
                uo.film_layers = film_layers;
                uo.film_thick = film_thick;
            }
            try {
                UpdateReport ur;
                Mesh fresh = update_mesh(g0, st.reference, uo, ur);
                if (geometry) merges = merge_same_material_regions(fresh);   // relabelling only
                if (int dr = drop_empty_regions(fresh)) std::fprintf(stderr, "[geometry-core] update: %d empty region(s) dropped\n", dr);
                // a region the update cut into pieces (a thin film partly welded away) becomes
                // one region per piece; before, the contract check rejected the update and the
                // core regenerated the whole mesh (2-3x the points, SubCmos native oxide)
                if (int sp = split_disconnected_regions(fresh)) std::fprintf(stderr, "[geometry-core] update: %d region piece(s) split off\n", sp);
                if (have_geom)   // vertices of the locally repaired triangles
                    for (size_t i = 0; i < fresh.point.size(); ++i)
                        if (ur.origin[i] >= 0 && lr.touched[ur.origin[i]]) ur.changed[i] = 1;
                int nchanged = 0;
                for (char c : ur.changed) nchanged += c;
                if (!have_geom && !merges && nchanged == 0 && fresh.point.size() == m.point.size()) {
                    // (2026-12-02, audit C2) after an etch / deposit the accepted structure is the
                    // lazy-update reference of the next oxidation (st.written held an older mesh)

                    say("ok");
                    return 0;
                }
                TransferReport tr;
                // from the original mesh: conserve what SUPREM conserves, in SUPREM's own measure
                // (2026-12-02, audit C7: box volumes unless SUPREM runs with SUPREM4_MASS_LUMPING=p1,
                // dbase/geometry.c; the box measure was restored even then)
                update_fields(m, fresh, ur.changed, tr, !solver_p1_lumping());
                int flips = 0;
                // point budget (2026-11-28): an update that multiplies the points (a deposit's
                // sliver film once went 21.9k -> 175k) is set aside and the regeneration below,
                // bounded by the reference size field, is tried; the smaller valid mesh is kept
                const double factor = env("SUPREM4_POINT_BUDGET", 1.5);   // 0: off
                const double max_pts = max_points_limit(st);   // 0: off
                const double eff_max_pts = max_pts > 0 ? max_pts : env("SUPREM4_DEFAULT_MAX_POINTS", 10000.0);
                double budget = factor > 0 ? factor * (double)m.point.size() + (factor > 1.05 ? 2000 : 0) : 1e300;
                if (eff_max_pts > 0) budget = std::min(budget, eff_max_pts);
                // Temporary photoresist / sacrificial Ti masks are stripped right after
                // implant/etch/silicide, and routine geometry ops (deposit/etch/silicide)
                // should not trigger repeated global Silicon remeshes (which numerically
                // smear junctions) unless points genuinely blow up; pre-diffusion regrid
                // enforces max.points once before solving PDEs.
                bool has_temp_film = false;
                for (int mat : fresh.region_material)
                    if (mat == PHRS || mat == TI) { has_temp_film = true; break; }
                const double geom_cap = eff_max_pts > 0 ? (has_temp_film ? 2.5 * eff_max_pts : 1.5 * eff_max_pts) : 1e300;
                const double rel_cap = factor > 0 ? factor * (double)m.point.size() + (factor > 1.05 ? 2000 : 0) : 1e300;
                const double geom_budget = std::min(rel_cap, geom_cap);
                if ((double)fresh.point.size() <= geom_budget) st.budget_regen_failed_pts = 0;
                const bool budget_suppressed = !geometry && st.budget_regen_failed_pts > 0 &&
                                               fresh.point.size() < st.budget_regen_failed_pts + 500;
                bool over = (factor > 0 || eff_max_pts > 0) && depth == 0 && !budget_suppressed &&
                            (double)fresh.point.size() > 1.10 * geom_budget;
                update_failure = finish(fresh, flips);
                if (update_failure.empty() && over) {
                    // Try safe material-aware Mmg2d remesh first (preserves interfaces and
                    // dopant inventories to ~1e-14 without Clipper polygon merges).
                    Mesh trimmed;
                    TransferReport tr_rm;
                    std::string why_rm;
                    if (try_budget_remesh(fresh, budget, trimmed, tr_rm, why_rm)) {
                        const size_t before_pts = fresh.point.size();
                        int trim_flips = 0;
                        std::string tf = finish(trimmed, trim_flips);
                        if (tf.empty()) {
                            std::fprintf(stderr, "[point-budget] material-aware remesh %zu -> %zu points (budget %.0f, inventory error %.2g)\n",
                                         before_pts, trimmed.point.size(), budget, tr_rm.max_rel_final);
                            fresh = std::move(trimmed);
                            flips = trim_flips;
                            tr = tr_rm;
                            st.budget_regen_failed_pts = 0;
                            over = false;
                        }
                    } else {
                        std::fprintf(stderr, "[point-budget] material-aware remesh skipped (%s); trying regeneration\n", why_rm.c_str());
                    }
                }
                if (update_failure.empty() && over) {
                    budget_backup = std::string(out_path) + ".update";
                    std::rename(out_path, budget_backup.c_str());
                    budget_points = fresh.point.size();
                    budget_quality = measure_quality(fresh);
                    std::fprintf(stderr, "[point-budget] core update %zu -> %zu points (budget %.0f): trying the regeneration\n",
                                 m.point.size(), fresh.point.size(), budget);
                    update_failure = "point budget: " + std::to_string(m.point.size()) + " -> " + std::to_string(fresh.point.size());
                }
                if (update_failure.empty()) {
                    // (2026-12-02, audit C2) at any depth: a successful re-run replaces the file
                    // written here, so the last successful write is the mesh SUPREM reloads
                    if (depth == 0) { st.written = measure_quality(fresh); st.have_written = true; st.lazy_skips = 0; }
                    const Quality q = measure_quality(fresh);
                    double emin = 1e300;   // M1.5: shortest edge of the written mesh
                    for (const Triangle &t : fresh.triangle)
                        for (int k = 0; k < 3; ++k) emin = std::min(emin, std::hypot(fresh.point[t.v[k]].x - fresh.point[t.v[(k + 1) % 3]].x, fresh.point[t.v[k]].y - fresh.point[t.v[(k + 1) % 3]].y));
                    std::vector<char> on_border;
                    if (std::getenv("CORE_SHORT_TRACE")) {
                        on_border.assign(fresh.point.size(), 0);
                        for (const Triangle &t : fresh.triangle)
                            for (int j = 0; j < 3; ++j)
                                if (t.nb[j] < 0 || fresh.triangle[t.nb[j]].region != t.region)
                                    on_border[t.v[(j + 1) % 3]] = on_border[t.v[(j + 2) % 3]] = 1;
                    }
                    if (std::getenv("CORE_SHORT_TRACE"))   // attribution: end points of edges below 1 A
                        for (const Triangle &t : fresh.triangle)
                            for (int k = 0; k < 3; ++k) {
                                const int a = t.v[k], b = t.v[(k + 1) % 3];
                                const double l = std::hypot(fresh.point[a].x - fresh.point[b].x, fresh.point[a].y - fresh.point[b].y);
                                if (l < 1e-4 && a < b) {
                                    auto src = [&](int p) {
                                        const int o = ur.origin[p];
                                        if (o < 0) return std::string(on_border[p] ? "new-border" : "new-interior");
                                        const Point &q = g0.point[o];
                                        return "old" + std::string(std::hypot(q.x - fresh.point[p].x, q.y - fresh.point[p].y) > 1e-9 ? "-moved" : "");
                                    };
                                    std::fprintf(stderr, "short %.3g A (%.7f,%.7f) %s - (%.7f,%.7f) %s region %d\n", l * 1e4, fresh.point[a].x,
                                                 fresh.point[a].y, src(a).c_str(), fresh.point[b].x, fresh.point[b].y, src(b).c_str(), t.region);
                                }
                            }
                    std::snprintf(buf, sizeof buf,
                                  "%s%supdate: points %zu -> %zu (removed %d+%d, cut snaps %d, inserted %d+%d, encroach %d, rejected %d, interface rows %d/+%d), new triangles %d, "
                                  "worst coupling %.3g (%d below -0.01, %d unconforming), min edge %.3g A, dose-error nodes %d, float flips %d, inventory error %.2g, box change %.2g",
                                  local.c_str(), force ? "forced, full triangulation; " : "", m.point.size(), fresh.point.size(), ur.removed_interior, ur.removed_boundary, ur.cut_snaps,
                                  ur.inserted_interior, ur.inserted_boundary, ur.encroach_splits, ur.encroach_rejected, ur.interface_points, ur.interface_inserted, ur.new_triangles,
                                  q.worst_coupling, q.significant_negative, ur.conform_residual, emin * 1e4, ur.dose_flagged, flips, tr.max_rel_final, tr.max_rel_box);
                    std::string text = std::string(merges ? "regions merged " + std::to_string(merges) + "; " : "") +
                                       (uo.film_region >= 0 ? "layered film: " + std::to_string(ur.film_points) + " points (" +
                                                                  std::to_string(ur.film_dropped) + " dropped); " : "") + buf;
                    for (const std::string &n : ur.notes)   // M1.4: why the pass stopped short
                        if (n.find("conforming angle") != std::string::npos || n.find("film alignment") != std::string::npos) text += "; " + n;
                    // M1.5: an edge below the 1 A resolution left by this call (new points of
                    // two splits in one round, ...): the same call once more on its own result
                    // (weld, update, conforming pass, conserving transfer), at most twice.
                    // Likewise a box coupling below -0.01 (e.g. a sliver an etch cut left):
                    // the re-run does not keep that triangle (keep_coupling) and rebuilds it.
                    if ((emin < kResolutionUm || q.significant_negative > 0) && depth < 2) {
                        const std::string again = std::string(out_path) + ".again";
                        char m2[4096] = "";
                        ++depth;
                        const int rc2 = core_call(out_path, again.c_str(), delta_um, min_coupling, 0, geometry, m2, (int)sizeof m2);
                        --depth;
                        if (rc2 == 1) std::rename(again.c_str(), out_path);
                        else std::remove(again.c_str());
                        text += std::string("; resolution re-run: ") + (rc2 == 1 ? m2 : rc2 == 0 ? "no change" : "failed, kept");
                    }
                    say(text);
                    return 1;
                }
            } catch (const std::exception &e) {
                update_failure = e.what();
            }
            why = "update failed (" + update_failure + "); ";
        }

        // A resolution re-run (depth > 0) polishes a result that already passed every check:
        // it may update, never regenerate.  A re-run whose update failed regenerated a
        // 10 A native-oxide film's mesh from 8.5k to 18.6k points (SubCmos NMOS); now the
        // first, valid result stands.
        if (depth > 0) { say(why + "re-run: no regeneration, the first result is kept"); return 0; }
        // fallback / events: full regeneration (WP3) from the repaired shapes
        RemeshOptions o;
        o.hmax = env("SUPREM4_CORE_HMAX", default_hmax(m));
        o.scale = env("SUPREM4_CORE_SCALE", o.scale);
        o.float_cm_grid = true;
        // features below the event size are unresolved by definition: boundary
        // simplification at delta/10 removes the sub-angstrom debris of the
        // morphology operations (geometry kept to 1 A for delta = 1 nm).
        // For geometry/budget regenerations, also allow relative chain coarsening
        // (1% of local h) and material-aware sizing so micro-jags from etch/weld
        // passes on thick dielectrics (e.g. LOCOS top surface) collapse cleanly
        // instead of locking dense surface scabs into MMG2D.
        o.coarsen_tol = env("SUPREM4_CORE_COARSEN_TOL", delta_um / 10);
        const char *ma_env = std::getenv("SUPREM4_REGRID_MATERIAL_AWARE");
        const bool ma_disabled = ma_env && (std::string(ma_env) == "0" || std::string(ma_env) == "off" || std::string(ma_env) == "false");
        const bool use_ma_regen = !ma_disabled && (geometry || !budget_backup.empty());
        o.coarsen_rel = env("SUPREM4_CORE_COARSEN_REL", use_ma_regen ? 0.01 : 0.0);
        if (use_ma_regen) {
            o.material_aware = true;
            thin_barrier_layers(o);
        }
        RemeshReport rr;
        std::vector<std::string> notes;
        int cleaned = clean_shapes(shapes, ro);
        // point budget on the regeneration (audit S2): a size field taken from a mesh with
        // sub-nanometre slivers asked for tiny elements around them (40k -> 118k points); above
        // 1.5x the input the size field is coarsened by the excess ratio and the mesh rebuilt
        // (at most twice; areas scale with the square of the size)
        Mesh fresh;
        {
            const double factor = env("SUPREM4_POINT_BUDGET", 1.5);
            const double max_pts = max_points_limit(st);
            double budget = factor > 0 ? factor * (double)m.point.size() + 2000 : 1e300;
            if (max_pts > 0) budget = std::min(budget, max_pts);
            double scale = o.scale;
            double budget_target = 0.90 * budget;
            for (int attempt = 0; attempt < 3; ++attempt) {
                const bool ma_now = use_ma_regen || (!ma_disabled && attempt > 0);
                SizeField h(ma_now ? m : st.reference, SizeField::AREA, scale, o.hmin, o.hmax);
                if (ma_now) {
                    const double dec = env("SUPREM4_CORE_SOLUTION_DECADES", o.solution_decades);
                    h.rebuild_material_aware(dec, std::max(o.si_floor, o.hmin), o.film_across,
                                             o.film_floor, o.film_thin, o.si_surface);
                } else {
                    // (2026-12-02, audit C2) sizes from the reference grid, solution adaptation to the
                    // current profiles (the reference's dopants are those of the start of the
                    // oxidation or of the last etch / deposit: implants since then were not seen)
                    h.adapt_to_solution_of(m, env("SUPREM4_CORE_SOLUTION_DECADES", o.solution_decades));
                }
                if (budget < 1e299) h.enforce_point_budget(budget_target);
                RemeshOptions oa = o;
                oa.scale = scale;
                if (ma_now) {
                    oa.material_aware = true;
                    thin_barrier_layers(oa);
                    if (oa.coarsen_rel <= 0) oa.coarsen_rel = env("SUPREM4_CORE_COARSEN_REL", 0.01);
                }
                rr = RemeshReport();
                notes.clear();
                fresh = mesh_from_shapes(shapes, m, boundary_codes_of(m), &h, oa, rr, &notes);
                if ((double)fresh.point.size() <= budget || attempt == 2) break;
                const double ratio = (double)fresh.point.size() / budget;
                std::fprintf(stderr, "[point-budget] regeneration %zu -> %zu points (budget %.0f): size field x%.2f\n", m.point.size(),
                             fresh.point.size(), budget, std::sqrt(ratio) * 1.05);
                scale *= std::sqrt(ratio) * 1.05;
                budget_target = std::max(0.20 * budget, budget_target / (ratio * 1.10));
            }
        }
        if (!rr.refined) {
            if (!budget_backup.empty()) return keep_update(std::string("regeneration failed: ") + kUnrefined);
            say(why + "rebuilt mesh refused: " + kUnrefined);
            return -2;
        }
        TransferReport tr;
        transfer_fields(m, fresh, tr);
        int flips = 0;
        if (!budget_backup.empty()) {
            if (fresh.point.size() >= budget_points) return keep_update("regeneration not smaller");
            if (tr.max_rel_final > 1e-3)
                return keep_update("regeneration inventory error " + std::to_string(tr.max_rel_final));
            const double si_in = material_area(m, SI), si_out = material_area(fresh, SI);
            if (si_in > 0.0 && std::fabs(si_out - si_in) > 1e-3 * si_in)
                return keep_update("regeneration changed Si area");
        }
        std::string f = finish(fresh, flips);
        if (!f.empty()) {
            if (!budget_backup.empty()) return keep_update("regeneration failed: " + f);
            say(why + "rebuilt mesh " + f);
            return -2;
        }
        if (!budget_backup.empty()) {
            std::remove(budget_backup.c_str());
            std::fprintf(stderr, "[point-budget] regeneration %zu points instead of %zu\n", fresh.point.size(), budget_points);
        }
        if (depth == 0) { st.written = measure_quality(fresh); st.have_written = true; st.lazy_skips = 0; st.budget_regen_failed_pts = 0; }
        if ((double)fresh.point.size() > 1.5 * (double)m.point.size() + 2000)
            std::fprintf(stderr, "[point-budget] core regeneration %zu -> %zu points (over 1.5x; kept: the size field bounds it)\n",
                         m.point.size(), fresh.point.size());
        st.built_area.clear();
        if (regen_only)
            for (size_t t = 0; t < fresh.triangle.size(); ++t)
                st.built_area[key_of(fresh.triangle[t])] = std::fabs(orient2(fresh, (int)t)) * 0.5;
        const Quality q = measure_quality(fresh);
        std::snprintf(buf, sizeof buf, "%sregenerated: slivers cleaned %d, worst coupling -> %.3g (%d below -0.01), points %zu -> %zu, float flips %d, inventory error %.2g",
                      why.c_str(), cleaned, q.worst_coupling, q.significant_negative, m.point.size(), fresh.point.size(), flips,
                      tr.max_rel_final);
        std::string s = buf;
        for (auto &e : ev) {
            std::snprintf(buf, sizeof buf, "; %s %d->%d %.2e um2 at (%.4f, %.4f)", e.kind.c_str(), e.material, e.to,
                          e.area, e.at.x, e.at.y);
            s += buf;
        }
        // The regenerated mesh comes from repaired shapes (Clipper output), without the
        // start-of-call weld: below the resolution or not conforming, it goes once through
        // the regular path (weld, update with the conforming pass, conserving transfer).
        double emin = 1e300;
        for (const Triangle &t : fresh.triangle)
            for (int k = 0; k < 3; ++k)
                emin = std::min(emin, std::hypot(fresh.point[t.v[k]].x - fresh.point[t.v[(k + 1) % 3]].x,
                                                 fresh.point[t.v[k]].y - fresh.point[t.v[(k + 1) % 3]].y));
        std::snprintf(buf, sizeof buf, ", min edge %.3g A", emin * 1e4);
        s += buf;
        if ((emin < kResolutionUm || q.significant_negative > 0) && depth < 2) {
            const std::string again = std::string(out_path) + ".again";
            char m2[4096] = "";
            ++depth;
            const int rc2 = core_call(out_path, again.c_str(), delta_um, min_coupling, 0, geometry, m2, (int)sizeof m2);
            --depth;
            if (rc2 == 1) std::rename(again.c_str(), out_path);
            else std::remove(again.c_str());
            s += std::string("; resolution re-run: ") + (rc2 == 1 ? m2 : rc2 == 0 ? "no change" : "failed, kept");
        }
        say(s);
        return 1;
    } catch (const std::exception &e) {
        if (!budget_backup.empty()) return keep_update(std::string("regeneration failed: ") + e.what());
        say(std::string("exception: ") + e.what());
        return -1;
    }
}
}  // namespace

// Returns 1 when a new mesh was written to out_path, 0 when nothing is
// needed, < 0 on error (msg holds the reason).
extern "C" int suprem_core_oxidation_check(const char *in_path, const char *out_path, double delta_um,
                                           double min_coupling, int force, char *msg, int msglen)
{
    return core_call(in_path, out_path, delta_um, min_coupling, force, false, msg, msglen);
}

// M1.5: after an etch or a deposit.  Same return convention.
extern "C" int suprem_core_geometry_check(const char *in_path, const char *out_path, double delta_um, char *msg, int msglen)
{
    return core_call(in_path, out_path, delta_um, -0.5, 0, true, msg, msglen);
}

// Regrid (deck command `regrid`): regenerate the whole mesh from its B-rep
// with an isotropic size field taken from the current mesh (area-equivalent
// size, so the slivers of a tensor-product grid become graded near-equilateral
// elements), refined where a dopant varies by more than `decades` per element
// and, with coarsen > 1, coarsened by up to that factor in silicon interiors
// where the profiles are flat.  Fields are transferred with the inventory
// restoration of every core call.  Returns 1 (mesh written to out_path) or
// -1 (msg says why; SUPREM keeps its mesh).
// Material-aware sizing is for the deck's `regrid` command only (geometry_core.c sets it around
// user_regrid); the automatic regrids (after initialize, after long diffusions) keep the
// size field taken from the current mesh: the material-aware field there broke the first
// oxidation (native oxide re-spaced) and coarsened surfaces before implants (2026-12-02, m55).
static bool g_regrid_material_aware = false;
extern "C" void suprem_core_regrid_set_material_aware(int on) { g_regrid_material_aware = on != 0; }

extern "C" int suprem_core_regrid(const char *in_path, const char *out_path, double hmax, double scale, double decades,
                                  double coarsen, double hgrad, double hmin, char *msg, int msglen)
{
    auto say = [&](const std::string &s) { if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str()); };
    try {
        Mesh in = from_str(read_str(in_path));
        // Anisotropic silicon grid guard: on large planar devices (span > 20 um), an isotropic
        // auto-regrid (SizeField::AREA_SI) turns a wide, thin-layer tensor grid (e.g. SiOG
        // 2 um x 5 nm, PMOS150 2.5 um x 15 nm, NPN 2 um x 20 nm) into equilateral triangles with
        // h_area ~ sqrt(AR) * dy, destroying near-surface vertical resolution and smearing
        // implants/junctions. Check both full-substrate and top-1 um active-layer p90 aspect
        // ratios so coarse deep bulk rows do not hide a fine surface grid.
        const double max_ar = env("SUPREM4_AUTO_REGRID_MAX_AR", 20.0);
        if (!g_regrid_material_aware && max_ar > 0) {
            double x0 = 1e300, y0 = 1e300, x1 = -1e300, y1 = -1e300;
            for (const Point &p : in.point) {
                x0 = std::min(x0, p.x); y0 = std::min(y0, p.y);
                x1 = std::max(x1, p.x); y1 = std::max(y1, p.y);
            }
            const double span = std::max(x1 - x0, y1 - y0);
            if (span > 20.0) {
                const double p90_all = silicon_p90_aspect_ratio(in);
                const double p90_surf = silicon_p90_aspect_ratio(in, 1.0);
                const double p90_ar = std::max(p90_all, p90_surf);
                if (p90_ar > max_ar) {
                    char buf[200];
                    std::snprintf(buf, sizeof buf, "kept anisotropic silicon grid (span %.1f um, p90 AR %.1f / surf %.1f > %.0f)",
                                  span, p90_all, p90_surf, max_ar);
                    say(buf);
                    return 0;
                }
            }
        }
        RemeshOptions o;
        o.hmax = hmax > 0 ? hmax : default_hmax(in);
        if (scale > 0) o.scale = scale;
        if (decades >= 0) o.solution_decades = decades;
        o.coarsen_factor = coarsen;
        // material-aware (default, 2026-12-02): silicon sized by its dopant gradients, oxide /
        // nitride / poly by their local thickness (film_across elements across), chains re-spaced
        // (curved interfaces may move by 1 % of the local size; inventories are restored).
        // SUPREM4_REGRID_MATERIAL_AWARE=0: the old regrid (sizes from the current mesh, silicon
        // regenerated, boundaries / interfaces / films keep their discretization).
        const char *ma = std::getenv("SUPREM4_REGRID_MATERIAL_AWARE");
        const bool ma_disabled = ma && std::string(ma) == "0";
        // auto regrid (diffusion) passes coarsen > 1 after long anneals: use material-aware
        // sizing with chain coarsening and a non-growing budget so thick dielectrics (TEOS,
        // LOCOS) and deep bulk coarsen cleanly instead of propagating locked boundary spacing.
        // auto regrid (initialize) passes coarsen == 0 and keeps the legacy behavior.
        const bool auto_diff_coarsen = !g_regrid_material_aware && coarsen > 1.0;
        o.material_aware = (g_regrid_material_aware || auto_diff_coarsen) && !ma_disabled;
        o.size_mode = "area_si";
        o.keep_chains = !o.material_aware;
        o.coarsen_rel = o.material_aware ? env("SUPREM4_REGRID_CHAIN_REL", 0.01) : 0;
        o.film_across = env("SUPREM4_REGRID_FILM_ACROSS", o.film_across);
        o.film_floor = env("SUPREM4_REGRID_FILM_FLOOR", o.film_floor);
        o.film_thin = env("SUPREM4_REGRID_FILM_THIN", o.film_thin);
        o.si_surface = env("SUPREM4_REGRID_SI_SURFACE", o.si_surface);
        o.si_floor = env("SUPREM4_REGRID_SI_FLOOR", o.si_floor);
        // Preserve structured right-angled barrier layers across thin gate oxides (SiO2/OxNi
        // separating two semiconductors) so thin_film_conform does not have to chop them
        // isotropically on the next anneal.
        if (!o.material_aware || !thin_barrier_layers(o)) o.film_threshold = 0;
        const double max_pts = max_points_limit(state());
        if (max_pts > 0)
            o.max_points = max_pts;
        if (hgrad > 1) o.hgrad = hgrad;
        if (hmin > 0) o.solution_floor = hmin;
        o.float_cm_grid = true;
        RemeshReport rep;
        Mesh out;
        const double max_limit = o.max_points;
        for (int attempt = 0; attempt < 3; ++attempt) {
            rep = RemeshReport();
            out = remesh(in, o, rep);
            if (max_limit <= 0 || (double)out.point.size() <= 1.02 * max_limit || attempt == 2) break;
            const double ratio = (double)out.point.size() / max_limit;
            std::fprintf(stderr, "[point-budget] regrid %zu -> %zu points (budget %.0f): coarsening x%.2f\n",
                         in.point.size(), out.point.size(), max_limit, std::sqrt(ratio) * 1.08);
            o.scale *= std::sqrt(ratio) * 1.08;
            o.max_points = std::max(0.25 * max_limit, o.max_points / (ratio * 1.08));
        }
        if (!rep.refined) { say(std::string("regrid result rejected: ") + kUnrefined); return -1; }
        const Quality qi = measure_quality(in);
        if ((auto_diff_coarsen || coarsen > 1.0) && out.point.size() >= in.point.size() && qi.significant_negative == 0) {
            say("auto regrid kept existing mesh (" + std::to_string(in.point.size()) + " points <= " +
                std::to_string(out.point.size()) + ")");
            return 0;
        }
        outer_boundary_by_geometry(out);
        // (2026-12-02, audit C4) the float-cm repair every other entry point applies, before the
        // field transfer (the regrid result went to check_suprem without it and was rejected)
        int flips = 0;
        if (int still = float_repair(out, flips)) {
            say("regrid result rejected: " + std::to_string(still) + " triangles not positive in SUPREM float coordinates");
            return -1;
        }
        TransferReport tr;
        transfer_fields(in, out, tr);
        SupremCheck sc = check_suprem(out, 5);
        if (!sc.ok()) { say("regrid result rejected: " + (sc.messages.empty() ? std::string("?") : sc.messages.front())); return -1; }
        auto bad = check_invariants(out);
        if (!bad.empty()) { say("regrid result rejected: " + bad.front()); return -1; }
        const Quality qo = measure_quality(out);
        if (auto_diff_coarsen && qi.significant_negative == 0 && qo.min_angle < 5.0 && qi.min_angle >= 5.0) {
            say("auto regrid kept existing mesh (coarsened min angle " + std::to_string(qo.min_angle) + " < 5 deg)");
            return 0;
        }
        write_str(to_str(out), out_path);
        {   // (2026-12-02, audit C2) the regridded mesh is the core's new size reference and lazy-update
            // reference (the oxidation after a regrid pulled the spacing back to the pre-regrid grid)
            State &st = state();
            st.reference = out; st.have_reference = true;
            st.written = qo; st.have_written = true; st.lazy_skips = 0;
            st.budget_regen_failed_pts = 0;
        }
        char buf[600];
        std::snprintf(buf, sizeof buf, "points %zu -> %zu, triangles %zu -> %zu; %s; inventory error %.2g%s",
                      in.point.size(), out.point.size(), in.triangle.size(), out.triangle.size(),
                      format_quality(qo).c_str(), tr.max_rel_final, o.material_aware ? "; material-aware" : "");
        (void)qi;
        say(buf);
        return 1;
    } catch (const std::exception &e) {
        say(std::string("regrid failed: ") + e.what());
        return -1;
    }
}


// Device mesh (2026-12-12; deck `regrid device`, written by the workbench for Genius after the
// process result).  Genius solved on the process mesh, whose rows under the gate are sized for
// dopants (2-6 nm, with obtuse cells in the current path): the drive current of one UCB 0.4 um
// NMOS spanned 2.3-3.5e-4 A/um over six meshes of the same doping.  The device copy keeps every
// boundary and interface vertex (contacts and geometry exactly as the process left them), keeps the
// process mesh's own sizes and dopant refinement, layers thin gate dielectrics, adds the structured
// silicon surface layer under them (RemeshOptions::surface_first) and optionally refines junctions
// by the equilibrium potential (dpsi_v > 0).  No point budget: max.points is a process setting.
extern "C" int suprem_core_device_mesh(const char *in_path, const char *out_path, double first_um, double depth_um,
                                       double dpsi_v, char *msg, int msglen)
{
    auto say = [&](const std::string &s) { if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str()); };
    try {
        Mesh in = from_str(read_str(in_path));
        RemeshOptions o;
        o.hmax = default_hmax(in);
        o.size_mode = "area_si";
        o.keep_chains = true;
        o.coarsen_tol = 0;
        o.device_dpsi = dpsi_v > 0 ? dpsi_v : 0;
        o.boundary_space = env("SUPREM4_DEVICE_BOUNDARY_SPACE_UM", 0.008);
        // Gate dielectrics of the device are not only the process's thin barriers (2026-12-24): a metal
        // gate counts, and so does an oxide too thick to leak dopant (RIT PMOS150: aluminum on 67 nm)
        if (thin_barrier_layers(o)) {
            o.film_metal_gates = true;
            o.film_threshold = env("SUPREM4_DEVICE_GATE_OXIDE_MAX_UM", 0.1);
        }
        o.surface_first = first_um > 0 ? std::max(first_um, 2 * kResolutionUm) : 0;
        if (depth_um > 0) o.surface_depth = depth_um;
        o.float_cm_grid = true;
        RemeshReport rep;
        Mesh out = remesh(in, o, rep);
        if (!rep.refined) { say(std::string("device mesh rejected: ") + kUnrefined); return -1; }
        outer_boundary_by_geometry(out);
        int flips = 0;
        if (int still = float_repair(out, flips)) {
            say("device mesh rejected: " + std::to_string(still) + " triangles not positive in SUPREM float coordinates");
            return -1;
        }
        TransferReport tr;
        transfer_fields(in, out, tr);
        SupremCheck sc = check_suprem(out, 5);
        if (!sc.ok()) { say("device mesh rejected: " + (sc.messages.empty() ? std::string("?") : sc.messages.front())); return -1; }
        auto bad = check_invariants(out);
        if (!bad.empty()) { say("device mesh rejected: " + bad.front()); return -1; }
        write_str(to_str(out), out_path);
        std::string layer;
        for (const std::string &n : rep.notes)
            if (n.rfind("device ", 0) == 0) layer += "; " + n;
        char buf[600];
        std::snprintf(buf, sizeof buf, "points %zu -> %zu, triangles %zu -> %zu; %s%s; inventory error %.2g",
                      in.point.size(), out.point.size(), in.triangle.size(), out.triangle.size(),
                      format_quality(measure_quality(out)).c_str(), layer.c_str(), tr.max_rel_final);
        say(buf);
        return 1;
    } catch (const std::exception &e) {
        say(std::string("device mesh failed: ") + e.what());
        return -1;
    }
}

// Safety net for the polygon etch / deposit: a stitched mesh that fails validation goes
// through the regular geometry pass (weld, needles, conforming update; regeneration from
// the material outlines when the B-rep is not valid), which always returns a valid mesh.
static int geometry_pass_after(const Mesh &mesh, const char *out_path, const std::string &what, std::string &msg)
{
    const std::string mid = std::string(out_path) + ".stitched";
    write_str(to_str(mesh), mid);
    char m2[4096] = "";
    const int rc = core_call(mid.c_str(), out_path, 1e-3, -0.5, 0, true, m2, (int)sizeof m2);
    std::remove(mid.c_str());
    msg = what + "; geometry pass: " + m2;
    return rc;
}
// Polygon etch (deck `etch`, SUPREM refine/etch.c): remove `material` (< 0: every
// material) inside the closed polygon xy (n points, um) from the mesh in in_path.
// Returns 1 (mesh written), 0 (cutter misses the material) or -1 (msg says why; SUPREM
// then cuts its mesh itself as before).
// The checks and output shared by every etch (polygon and isotropic): SUPREM's float
// coordinates, mesh invariants and contract, untouched materials exactly kept.
static int finish_etch(const Mesh &m, EtchResult &r, int material, const char *out_path,
                       const std::function<void(const std::string &)> &say)
{
    {
        if (!r.ok) { say("polygon etch: " + r.message); return -1; }
        if (!r.changed) { say("polygon etch: " + r.message); return 0; }
        // SUPREM stores float coordinates: repair what flips there, as every core call does
        int flips = 0;
        const std::string head = "polygon etch: removed " + std::to_string(r.removed) + ", crossing " + std::to_string(r.crossing) +
                                 ", band " + std::to_string(r.band_triangles_in) + " -> " + std::to_string(r.band_triangles_out);
        std::string why;
        if (int rc = outer_boundary_by_geometry(r.mesh)) std::fprintf(stderr, "[geometry-core] outer boundary: %d faces recoded by geometry\n", rc);
        int still = float_repair(r.mesh, flips);
        if (still > 0) {
            // A boundary flat ear cannot be fixed by interior flips alone: try local repair
            // before discarding the entire stitched mesh to full regeneration.
            Mesh loc = r.mesh;
            RepairOptions ro;
            ro.delta = 1e-3;
            LocalRepairReport lr;
            if (apply_events_locally(loc, ro, lr)) {
                int lf = 0;
                if (float_repair(loc, lf) == 0 && check_invariants(loc, 1).empty() && check_suprem(loc, 1).ok()) {
                    r.mesh = std::move(loc);
                    flips += lf;
                    still = 0;
                }
            }
        }
        if (still) why = std::to_string(still) + " triangles not positive in float coordinates";
        if (why.empty()) {   // validity: mesh invariants, gas nodes, SUPREM's contract
            auto bad = check_invariants(r.mesh, 3);
            auto gas = check_gas_nodes(r.mesh, 3);
            bad.insert(bad.end(), gas.begin(), gas.end());
            if (!bad.empty()) why = "invalid: " + bad.front();
            else { SupremCheck sc = check_suprem(r.mesh, 3); if (!sc.ok()) why = sc.messages.empty() ? std::string("SUPREM contract") : sc.messages.front(); }
        }
        if (!why.empty()) {
            std::string m2;
            const int rc2 = geometry_pass_after(r.mesh, out_path, head + "; stitched mesh " + why, m2);
            say(m2);
            return rc2 == 1 ? 1 : -1;
        }
        auto total = [](const Mesh &mm, int mat) {
            double a = 0;
            for (int t = 0; t < (int)mm.triangle.size(); ++t)
                if (mat < -1 || mm.material_of(t) == mat) a += 0.5 * std::fabs(orient2(mm, t));
            return a;
        };
        // untouched materials keep their area exactly; the etched material only loses area
        for (size_t k = 0; k < m.region_material.size(); ++k) {
            const int mat = m.region_material[k];
            const double a0 = total(m, mat), a1 = total(r.mesh, mat);
            const bool etched = material < 0 || mat == material;
            // grid rounding where outlines are re-intersected moves areas by ~1e-8 um2;
            // a real change of an unetched material is far larger than (10 A)^2
            if (!etched && std::fabs(a1 - a0) > std::max(1e-9 * a0, 1e-6)) { say("polygon etch changed the area of an unetched material"); return -1; }
            if (etched && a1 > a0 * (1 + 1e-9) + 1e-12) { say("polygon etch grew the etched material"); return -1; }
        }
        const Quality q = measure_quality(r.mesh);
        write_str(to_str(r.mesh), out_path);
        char buf[600];
        std::snprintf(buf, sizeof buf, "polygon etch: removed %d, crossing %d, crumbs %d; band %d -> %d triangles; points %zu -> %zu; "
                      "worst coupling %.3g (%d below -0.01); float flips %d; inventory error %.2g",
                      r.removed, r.crossing, r.crumbs, r.band_triangles_in, r.band_triangles_out, m.point.size(), r.mesh.point.size(),
                      q.worst_coupling, q.significant_negative, flips, r.inventory_error);
        say(buf);
        return 1;
    }
}


extern "C" int suprem_core_etch(const char *in_path, const char *out_path, const double *xy, int n, int material,
                                char *msg, int msglen)
{
    auto say = [&](const std::string &s) { if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str()); };
    try {
        Mesh m = from_str(read_str(in_path));
        std::vector<Point> cutter;
        for (int i = 0; i < n; ++i) cutter.push_back({xy[2 * i], xy[2 * i + 1]});
        EtchResult r = polygon_etch(m, cutter, material);
        return finish_etch(m, r, material, out_path, say);
    } catch (const std::exception &e) {
        say(std::string("polygon etch failed: ") + e.what());
        return -1;
    }
}

// Isotropic (wet) etch (deck `etch <material> isotropic thick=`): remove the material within
// thick_um of its exposed surface.  Returns 1 (mesh written), 0 (nothing to etch) or -1.
extern "C" int suprem_core_isotropic_etch(const char *in_path, const char *out_path, int material, double thick_um,
                                          char *msg, int msglen)
{
    auto say = [&](const std::string &s) { if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str()); };
    try {
        Mesh m = from_str(read_str(in_path));
        EtchResult r = isotropic_etch(m, material, thick_um);
        const int rc = finish_etch(m, r, material, out_path, say);
        if (rc == 1) {
            char buf[700];
            std::snprintf(buf, sizeof buf, "isotropic %s", msg ? msg : "");
            say(buf);
        }
        return rc;
    } catch (const std::exception &e) {
        say(std::string("isotropic etch failed: ") + e.what());
        return -1;
    }
}

// Silicide (2026-11-29, TSUPREM-4's TiSi2 model).  Validity of a relabelled mesh: the
// same checks as an etch; the total area is conserved (relabelling only).
static int finish_relabel(const Mesh &m0, Mesh &mm, const char *out_path, const std::string &head,
                          const std::function<void(const std::string &)> &say)
{
    int flips = 0;
    std::string why;
    outer_boundary_by_geometry(mm);
    if (int still = float_repair(mm, flips)) why = std::to_string(still) + " triangles not positive in float coordinates";
    if (why.empty()) {
        auto bad = check_invariants(mm, 3);
        auto gas = check_gas_nodes(mm, 3);
        bad.insert(bad.end(), gas.begin(), gas.end());
        if (!bad.empty()) why = "invalid: " + bad.front();
        else { SupremCheck sc = check_suprem(mm, 3); if (!sc.ok()) why = sc.messages.empty() ? std::string("SUPREM contract") : sc.messages.front(); }
    }
    auto total = [](const Mesh &x) { double a = 0; for (int t = 0; t < (int)x.triangle.size(); ++t) a += 0.5 * std::fabs(orient2(x, t)); return a; };
    if (why.empty() && std::fabs(total(mm) - total(m0)) > std::max(1e-9 * total(m0), 1e-6)) why = "the total area changed";
    if (!why.empty()) {
        std::string m2;
        const int rc2 = geometry_pass_after(mm, out_path, head + "; " + why, m2);
        say(m2);
        return rc2 == 1 ? 1 : -1;
    }
    write_str(to_str(mm), out_path);
    return 1;
}

// The silicide's first 2 nm (TSUPREM-4 inserts it wherever titanium will touch silicon or
// poly): exposed silicon and poly within 2 nm x 2.27/2.43 of the surface become TiSi2.
extern "C" int suprem_core_silicide_init(const char *in_path, const char *out_path, char *msg, int msglen)
{
    auto say = [&](const std::string &s) { if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str()); };
    try {
        const Mesh m = from_str(read_str(in_path));
        const double d = 0.002 * 2.27 / 2.43;
        Mesh cur = m;
        bool changed = false;
        for (int from : {SI, POLY}) {
            EtchResult r = relabel_near(cur, from, GAS, d, TISI2);
            if (!r.ok) { say("silicide init: " + r.message); return -1; }
            if (r.changed) { cur = std::move(r.mesh); changed = true; }
        }
        if (!changed) { say("silicide init: no exposed silicon or poly"); return 0; }
        const int rc = finish_relabel(m, cur, out_path, "silicide init", say);
        if (rc == 1) say("silicide init: 2 nm TiSi2 on the exposed silicon and poly");
        return rc;
    } catch (const std::exception &e) { say(std::string("silicide init failed: ") + e.what()); return -1; }
}

// One silicidation step: TSUPREM-4's kinetics integrated over `time_s` (temperature linear
// from t0 to t1, deg C), the growth applied as converted layers.  ti_left_um: titanium left
// to react; *ti_reacted_um: what this step used.  Returns 1 (mesh written), 0 (no growth)
// or -1.
extern "C" int suprem_core_silicide(const char *in_path, const char *out_path, double t0_C, double t1_C, double time_s,
                                    double ti_left_um, double *ti_reacted_um, char *msg, int msglen)
{
    auto say = [&](const std::string &s) { if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str()); };
    if (ti_reacted_um) *ti_reacted_um = 0;
    try {
        const Mesh m = from_str(read_str(in_path));
        const double Lsi = interface_length(m, TISI2, SI) + interface_length(m, TISI2, POLY);
        const double Lti = interface_length(m, TISI2, TI);
        if (!(Lsi > 0) || !(Lti > 0) || !(ti_left_um > 0) || !(time_s > 0)) { say("silicide: nothing to react"); return 0; }
        double area = 0;
        for (int t = 0; t < (int)m.triangle.size(); ++t) if (m.material_of(t) == TISI2) area += 0.5 * std::fabs(orient2(m, t));
        // TSUPREM-4 defaults: Si diffuses through TiSi2 (steady state); Si(Si) <-> Si(TiSi2)
        // at the silicon (rate 1e-3 cm/s, equilibrium 1e20 cm-3); 2 Si + Ti -> TiSi2 at the
        // titanium (104 exp(-1.0 eV/kT) cm/s).  Flux F = Ceq / (1/k1 + x/D + 1/k2); the
        // silicide grows by F / (2 N), N = 2.34e22 cm-3 (density 4.043, M 104.038).
        const double kB = 8.617333e-5, Ceq = 1e20, N = 4.043 / 104.038 * 6.02214e23, k1 = 1e-3;
        double x = area / Lsi * 1e-4;   // cm, mean silicide thickness
        const double x_start = x;
        const int nsub = 50;
        for (int i = 0; i < nsub; ++i) {
            const double T = 273.15 + t0_C + (t1_C - t0_C) * (i + 0.5) / nsub;
            const double D = 2.0 * std::exp(-1.86 / (kB * T)), k2 = 104.0 * std::exp(-1.0 / (kB * T));
            const double a = 1.0 / (2 * D), b = 1.0 / k1 + 1.0 / k2, c = Ceq / (2 * N);
            const double rhs = a * x * x + b * x + c * time_s / nsub;
            x = (-b + std::sqrt(b * b + 4 * a * rhs)) / (2 * a);
        }
        double dx = (x - x_start) * 1e4;   // um of silicide
        double ti = dx / 2.43;            // um of titanium reacted
        if (ti > ti_left_um) { ti = ti_left_um; dx = 2.43 * ti; }
        if (dx < 1e-4) { char b2[200]; std::snprintf(b2, sizeof b2, "silicide: %.2g A of growth, not applied", dx * 1e4); say(b2); return 0; }
        const double dsi = 2.27 / 2.43 * dx, dti = (2.43 - 2.27) / 2.43 * dx;
        Mesh cur = m;
        for (int from : {SI, POLY}) {
            EtchResult r = relabel_near(cur, from, TISI2, dsi, TISI2);
            if (!r.ok) { say("silicide: " + r.message); return -1; }
            if (r.changed) cur = std::move(r.mesh);
        }
        if (dti >= 5e-4) {   // the titanium part of the volume balance, when above the resolution
            EtchResult r = relabel_near(cur, TI, TISI2, dti, TISI2);
            if (!r.ok) { say("silicide: " + r.message); return -1; }
            if (r.changed) cur = std::move(r.mesh);
        }
        const int rc = finish_relabel(m, cur, out_path, "silicide", say);
        if (rc == 1) {
            if (ti_reacted_um) *ti_reacted_um = ti;
            char b3[400];
            std::snprintf(b3, sizeof b3, "silicide: %.1f -> %.1f nm TiSi2 (Si consumed %.1f nm, Ti reacted %.1f nm, %.0f..%.0f C, %.3g s); points %zu -> %zu",
                          x_start * 1e7, x_start * 1e7 + dx * 1e3, dsi * 1e3, ti * 1e3, t0_C, t1_C, time_s, m.point.size(), cur.point.size());
            say(b3);
        }
        return rc;
    } catch (const std::exception &e) { say(std::string("silicide failed: ") + e.what()); return -1; }
}

// Polygon deposit (deck `deposit`, SUPREM refine/deposit.c): conformal film of `material`,
// thickness thick_um, outer-edge spacing space_um, on the mesh in in_path.  Returns the
// film's region index (>= 0; mesh written to out_path) or -1 (msg says why; SUPREM then
// builds the film itself as before).
extern "C" int suprem_core_deposit(const char *in_path, const char *out_path, int material, double thick_um, double space_um,
                                   int layers, char *msg, int msglen)
{
    auto say = [&](const std::string &s) { if (msg && msglen > 0) std::snprintf(msg, (size_t)msglen, "%s", s.c_str()); };
    try {
        Mesh m = from_str(read_str(in_path));
        EtchResult r = polygon_deposit(m, material, thick_um, space_um, layers);
        if (!r.ok) { say("polygon deposit: " + r.message); return -1; }
        int flips = 0;
        std::string why;
        if (int rc = outer_boundary_by_geometry(r.mesh)) std::fprintf(stderr, "[geometry-core] outer boundary: %d faces recoded by geometry\n", rc);
        int still = float_repair(r.mesh, flips);
        if (still > 0) {
            // A boundary flat ear cannot be fixed by interior flips alone: try local repair
            // before discarding the entire stitched mesh to full regeneration.
            Mesh loc = r.mesh;
            RepairOptions ro;
            ro.delta = 1e-3;
            LocalRepairReport lr;
            if (apply_events_locally(loc, ro, lr)) {
                int lf = 0;
                if (float_repair(loc, lf) == 0 && check_invariants(loc, 1).empty() && check_suprem(loc, 1).ok()) {
                    r.mesh = std::move(loc);
                    flips += lf;
                    still = 0;
                }
            }
        }
        if (still) why = std::to_string(still) + " triangles not positive in float coordinates";
        if (why.empty()) {
            auto bad = check_invariants(r.mesh, 3);
            auto gas = check_gas_nodes(r.mesh, 3);
            bad.insert(bad.end(), gas.begin(), gas.end());
            if (!bad.empty()) why = "invalid: " + bad.front();
            else { SupremCheck sc = check_suprem(r.mesh, 3); if (!sc.ok()) why = sc.messages.empty() ? std::string("SUPREM contract") : sc.messages.front(); }
        }
        if (!why.empty()) {
            std::string m2;
            const int rc2 = geometry_pass_after(r.mesh, out_path, "polygon deposit: stitched mesh " + why, m2);
            say(m2);
            // the film keeps its region number through the pass only if no region was merged;
            // SUPREM finds the film as the region of the deposited material at the top
            return rc2 == 1 ? r.new_region : -1;
        }
        // total area = old structure + the triangulated coat (old triangles may be split at
        // T-junctions, so the film is not identified by position)
        double a0 = 0, a1 = 0;
        const double film = r.film_area;
        for (int t = 0; t < (int)m.triangle.size(); ++t) a0 += 0.5 * std::fabs(orient2(m, t));
        for (int t = 0; t < (int)r.mesh.triangle.size(); ++t) a1 += 0.5 * std::fabs(orient2(r.mesh, t));
        if (std::fabs(a1 - film - a0) > std::max(1e-6 * film, 1e-6)) { say("polygon deposit changed the existing structure's area"); return -1; }
        const Quality q = measure_quality(r.mesh);
        write_str(to_str(r.mesh), out_path);
        char buf[400];
        std::snprintf(buf, sizeof buf, "polygon deposit: film %.4g um2 in %d triangles (region %d); points %zu -> %zu; worst coupling %.3g; float flips %d",
                      film, r.band_triangles_out, r.new_region, m.point.size(), r.mesh.point.size(), q.worst_coupling, flips);
        say(buf);
        return r.new_region;
    } catch (const std::exception &e) {
        say(std::string("polygon deposit failed: ") + e.what());
        return -1;
    }
}
