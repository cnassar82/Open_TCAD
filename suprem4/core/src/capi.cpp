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
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>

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
    for (int pass = 0; pass < 200; ++pass) {
        bool changed = false;
        for (int t = 0; t < (int)m.triangle.size() && !changed; ++t) {
            const Triangle tr = m.triangle[t];
            if (orient_float(m, tr.v[0], tr.v[1], tr.v[2]) > 0) continue;
            for (int j = 0; j < 3 && !changed; ++j) {
                int u = tr.nb[j];
                if (u < 0 || m.triangle[u].region != tr.region) continue;
                int c = tr.v[j], a = tr.v[(j + 1) % 3], b = tr.v[(j + 2) % 3];
                const Triangle tu = m.triangle[u];
                int d = -1;
                for (int k = 0; k < 3; ++k)
                    if (tu.v[k] != a && tu.v[k] != b) d = tu.v[k];
                if (d < 0) continue;
                if (orient_float(m, c, a, d) <= 0 || orient_float(m, c, d, b) <= 0) continue;
                Triangle n1 = tr, n2 = tu;
                n1.v[0] = c; n1.v[1] = a; n1.v[2] = d;
                n2.v[0] = c; n2.v[1] = d; n2.v[2] = b;
                m.triangle[t] = n1;
                m.triangle[u] = n2;
                rebuild_neighbours(m, code);
                ++flips;
                changed = true;
            }
        }
        if (!changed) break;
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
};
State &state()
{
    static State s;
    return s;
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
    try {
        State &st = state();
        if (const char *dump = std::getenv("SUPREM4_CORE_DUMP"); dump && *dump && depth == 0) {   // test data: every input
            static int n = 0;
            char name[1024];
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
        if (!st.have_reference || geometry) {
            st.reference = m;
            st.have_reference = true;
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
        // WP6c: events applied locally to the mesh (no point created or moved)
        Mesh geom;
        LocalRepairReport lr;
        std::string local;
        bool have_geom = false;
        if (why.empty() && !regen_only) {   // also without events: needles below the shapes' resolution
            geom = m;
            bool ok = apply_events_locally(geom, ro, lr);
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
            uo.hmax = env("SUPREM4_CORE_HMAX", uo.hmax);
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
            }
            if (force) uo.keep_triangles = false;   // SUPREM predicts squeezed elements: full Delaunay triangulation
            // layers suit films where dopants diffuse (poly, silicon, metal); the flow materials
            // (oxide, nitride, oxynitride) need near-isotropic triangles for the viscous solve,
            // and the flow-quality rule would bisect the layer cells again (+60 % points)
            const bool flow_film = film_region >= 0 && (m.region_material[film_region] == SIO2 ||
                                   m.region_material[film_region] == SINI || m.region_material[film_region] == OXNI);
            if (film_region >= 0 && !flow_film && env("SUPREM4_CORE_LAYERED_FILM", 1) != 0) {
                uo.film_region = film_region;
                uo.film_layers = film_layers;
                uo.film_thick = film_thick;
            }
            try {
                UpdateReport ur;
                Mesh fresh = update_mesh(g0, st.reference, uo, ur);
                if (geometry) merges = merge_same_material_regions(fresh);   // relabelling only
                if (have_geom)   // vertices of the locally repaired triangles
                    for (size_t i = 0; i < fresh.point.size(); ++i)
                        if (ur.origin[i] >= 0 && lr.touched[ur.origin[i]]) ur.changed[i] = 1;
                int nchanged = 0;
                for (char c : ur.changed) nchanged += c;
                if (!have_geom && !merges && nchanged == 0 && fresh.point.size() == m.point.size()) {
                    say("ok");
                    return 0;
                }
                TransferReport tr;
                update_fields(m, fresh, ur.changed, tr, true);   // from the original mesh: conserve what SUPREM conserves
                int flips = 0;
                update_failure = finish(fresh, flips);
                if (update_failure.empty()) {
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
                        if (n.find("conforming angle") != std::string::npos) text += "; " + n;
                    // M1.5: an edge below the 1 A resolution left by this call (new points of
                    // two splits in one round, ...): the same call once more on its own result
                    // (weld, update, conforming pass, conserving transfer), at most twice
                    if (emin < kResolutionUm && depth < 2) {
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

        // fallback / events: full regeneration (WP3) from the repaired shapes
        RemeshOptions o;
        o.hmax = env("SUPREM4_CORE_HMAX", o.hmax);
        o.scale = env("SUPREM4_CORE_SCALE", o.scale);
        o.float_cm_grid = true;
        // features below the event size are unresolved by definition: boundary
        // simplification at delta/10 removes the sub-angstrom debris of the
        // morphology operations (geometry kept to 1 A for delta = 1 nm)
        o.coarsen_tol = env("SUPREM4_CORE_COARSEN_TOL", delta_um / 10);
        SizeField h(st.reference, SizeField::AREA, o.scale, o.hmin, o.hmax);
        h.adapt_to_solution(env("SUPREM4_CORE_SOLUTION_DECADES", o.solution_decades));
        RemeshReport rr;
        std::vector<std::string> notes;
        int cleaned = clean_shapes(shapes, ro);
        Mesh fresh = mesh_from_shapes(shapes, m, boundary_codes_of(m), &h, o, rr, &notes);
        TransferReport tr;
        transfer_fields(m, fresh, tr);
        int flips = 0;
        std::string f = finish(fresh, flips);
        if (!f.empty()) {
            say(why + "rebuilt mesh " + f);
            return -2;
        }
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
        say(std::string("error: ") + e.what());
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
