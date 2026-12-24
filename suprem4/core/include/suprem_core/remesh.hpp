// WP3: mesh generation from the B-rep.
//
// Pipeline (remesh):
//  1. B-rep -> canonical chains (each interface stored once, shared by both
//     regions, so the regenerated mesh is conforming by construction).
//  2. Chain discretisation: chain vertices are dropped only where the chord
//     stays within coarsen_tol of them and is not longer than the target
//     size (coarsen_tol = 0 keeps every vertex: exact geometry); segments
//     longer than the target size are subdivided on the straight segment.
//  3. Thin films (local thickness < film_threshold): boundary vertices are
//     projected across the film onto the opposite side; the matched pairs
//     carry film_layers - 1 interior layer points, giving aligned,
//     near-rectangular film elements (good for box-method discretisation).
//  4. Constrained Delaunay triangulation (CDT) of all chains + film points,
//     triangles labelled by flood fill from the region loops.
//  5. Mmg2d remesh of the non-film part with all chain edges and film
//     triangles required; isotropic size from the old mesh's size field.
//  6. M1.4 conforming pass: Delaunay edge flips inside regions, then
//     boundary/interface edges whose opposite angle exceeds conform_angle are
//     split (perpendicular foot, concentric shells at small corners) and
//     flips restore the Delaunay property; repeated until none is left.
// Node values are allocated (zero) but not transferred: that is WP4.
#pragma once
#include <map>
#include <string>
#include <vector>

#include "suprem_core/mesh.hpp"

namespace suprem_core {

// The core's geometric resolution: no edge of a mesh it writes is shorter, and
// features below it are events (weld, blunting).  5 A = SUPREM's own absolute
// position tolerance (abstol 5e-8 cm): SUPREM's legacy grid code, which still
// runs where the core is inactive (vertical-model oxidation), treats shorter
// edges as degenerate; a 1 A resolution left bird's-beak tips that collapsed
// the time step of the following vertical-model oxidation (RIT SubCmos PMOS).
constexpr double kResolutionUm = 5e-4;

struct RemeshOptions {
    std::string size_mode = "area";   // "area" or "min" (see SizeField)
    double scale = 1.0;               // multiplies the old mesh size
    // (2026-12-02, audit C8) hmin = the resolution: at 2 A the size field asked Mmg for 2-5 A
    // edges that the core then treats as sub-resolution (weld / re-run churn)
    double hmin = kResolutionUm, hmax = 0.5;   // um
    double hgrad = 1.3;
    double solution_decades = 0.25;   // max dopant variation (log10) per old element before refining (0: off)
    double device_dpsi = 0;          // > 0: refine silicon junctions to this potential step (V)
    double solution_floor = 0;       // > 0: dopant refinement may go down to this size (um); 0: the local finest
    bool keep_chains = false;         // boundary / interface vertices unchanged (regrid: films keep their discretization)
    // > 0 (um), with keep_chains (device mesh): the boundaries are thinned to this spacing instead of
    // keeping every vertex the process steps left (a spacer etch or a silicide leaves one per 2 nm).
    // surface_layer stops where its row spacing passes the surface's own, so a 1.6 nm surface got
    // rows down to 1-2 nm only and the mobility model saw unstructured triangles in the inversion layer.
    double boundary_space = 0;
    double boundary_tol = 3e-4;       // um: ... staying this close to the removed vertices
    double coarsen_factor = 0;        // > 1: silicon interiors may coarsen by up to this per remesh (SizeField::coarsen_to_solution)
    double coarsen_tol = 1e-5;        // um; chain vertices may be dropped within this (0: keep all)
    double coarsen_rel = 0;           // > 0: ... or within this fraction of the local size (regrid, material-aware)
    bool material_aware = false;      // regrid size field: silicon by dopant gradient, other materials by thickness
    double film_across = 2.5;         // material-aware: elements across a non-silicon layer
    double film_floor = 0.002;        // material-aware: smallest non-silicon size (um)
    double film_thin = 0.02;          // material-aware: layers thinner than this (um) get one element across
    double si_surface = 0.005;        // material-aware: largest silicon size on interfaces / the exposed surface (um)
    double si_floor = 0.002;          // material-aware: smallest silicon size when no solution_floor is given (um)
    double film_threshold = 0.04;     // um
    bool film_barriers_only = false;  // true: project only thin dielectric barriers (SiO2/OxNi) between two semiconductor regions
    bool film_metal_gates = false;    // ... and those between silicon and a metal (Al, Ti, TiSi2, Mo): the device mesh's metal gates
    int film_layers = 2;              // layers across a film ...
    double film_min_layer = 0.002;    // ... each at least this thick (um)
    double film_max_angle = 100;      // deg: film triangles above this are left to Mmg
    double max_points = 0;            // > 0: analytic global point budget enforced on the size field before meshing
    // > 0 (um): device mesh.  Under every thin dielectric barrier between silicon and a gate
    // (the film pairs of film_barriers_only and film_metal_gates), rows of points along the silicon's inward normal at
    // depths surface_first, then each spacing x surface_growth, down to surface_depth (or until a
    // spacing reaches the surface's own vertex spacing): a structured, right-angled layer that
    // resolves the inversion layer, locked through Mmg like the film layers.
    double surface_first = 0;
    double surface_growth = 1.3;
    double surface_depth = 0.025;
    double surface_edge = 0.025;      // ... and under the dielectric beside the gate, this far past its edges (um)
    bool surface_poly = true;        // the rows also go into a poly gate, on the other side of the film
    double conform_angle = 90.5;      // deg: M1.4 conforming pass (no negative box coupling)
    double min_split_length = kResolutionUm;   // um: the conforming pass creates no edge below the resolution
    int mmg_passes = 2;
    bool mmg = true;
    bool float_cm_grid = false;       // create points on SUPREM's coordinate grid (float cm)
    bool flips = true;
    int verbose = 0;
};

struct Quality {
    int points = 0, triangles = 0;
    double min_angle = 180, max_angle = 0;
    int below_20 = 0, below_10 = 0, above_120 = 0;
    int negative_couplings = 0;   // box-method edge couplings (cot sums per region) < 0
    int obtuse_boundary = 0;      // region-boundary edges whose opposite angle > 90.5 deg
    int significant_negative = 0; // couplings below -0.01 (e.g. a boundary edge opposite > 91.1 deg)
    double worst_coupling = 0;
};

struct RemeshReport {
    std::vector<std::string> notes;
    int coarsened = 0, chain_points = 0, film_pairs = 0, film_points = 0, film_triangles = 0;
    int encroach_splits = 0, flips = 0, mmg_failures = 0;
    // false: the mesher failed and the mesh is the bare triangulation of the outlines, without
    // interior points.  It carries no profile (a rebuild after an etch took 5998 points to 1831
    // and spread a 180 nm junction to 1.3 um): a caller that transfers fields must not use it.
    bool refined = true;
};

class SizeField;

// WP6b: Lagrangian update (remesh mode "update").  The points of m and their
// node values are kept; the mesh is changed only where the spacing no longer
// matches the reference mesh (the grid at the start of the oxidation).  The
// reference supplies three size fields, so its anisotropic elements are
// their own target (an update of the reference itself changes little):
// finest (smallest altitude), area (area-equivalent edge) and longest edge.
//  - boundary/interface: a chain vertex (not a junction) is removed when one
//    of its segments is shorter than short_edge x finest and the chord
//    replacing it stays within tol of it (chains that would then intersect
//    or collapse are restored); segments longer than long_edge x longest are
//    subdivided (exact geometry);
//  - interior: a point closer than near x finest to a boundary/interface
//    chain or to an already kept interior point is removed (the encroaching
//    interface of a consumed material); a triangle whose area exceeds
//    grow x the reference area there gets a point (midpoint of its longest
//    edge, or its centroid when that edge is a boundary);
//  - constrained Delaunay triangulation of the kept and inserted points with
//    the chains as constraints, then the M1.4 conforming pass (the same as
//    remesh step 6, no exemptions): every region boundary-conforming
//    Delaunay, whoever made the encroachment.  The insertion / removal rules
//    (reject_encroaching) only prevent work for it.
// The B-rep is kept exactly apart from the tol-bounded vertex removals.
struct UpdateOptions {
    double near = 1.0 / 3;         // x finest: interior points this close to a chain / each other are removed
    double short_edge = 1.0 / 3;   // x finest: chain vertices on shorter segments may be removed ...
    double tol = 1e-4;             // um: ... when the chord stays this close (0: never)
    double long_edge = 1.5;        // x longest: chain segments longer than this are subdivided
    double grow = 2.5;             // x reference area: larger triangles get a point
    int rounds = 8;                // interior insertion rounds
    double scale = 1.0, hmin = kResolutionUm, hmax = 0.5;   // size fields (um; hmin: 2026-12-02, audit C8, was 2 A; hmax: only outside the reference, 2026-12-10)
    double solution_decades = 0;   // area field: dopant adaptation as in WP3 (0: off)
    double device_dpsi = 0;        // > 0: refine silicon to this equilibrium-potential step per element (V; device export)
    // deg: prevention rules (reject_encroaching); the pass uses conform_angle.  Stricter than the
    // pass (2026-12-10): at 91 a point between 90.5 and 91 deg (a diagonal's midpoint, on the
    // Thales circle of the edge below it) was inserted and the pass then split that edge, an
    // interface vertex the silicon tensor grid below fanned to nodes a micron deep.
    double encroach_angle = 89.5;
    double min_split_length = kResolutionUm;   // um: the conforming pass creates no edge below the resolution
    bool float_cm_grid = false;    // inserted points on SUPREM's float cm grid
    bool timing = false;           // stage times as notes
    std::map<int, double> min_size; // material -> lower bound of its target sizes (um), e.g. SiO2: SUPREM's grid.oxide
    // um: a dielectric (SiO2, oxynitride) film no thicker than this between two distinct
    // semiconductor regions is a dopant barrier (a gate oxide under poly); min_size does not
    // apply inside it, so it keeps the through-thickness layers it has (0: off)
    double barrier_thick = 0;
    bool keep_triangles = true;    // old triangles stay unless something changed there ...
    double keep_coupling = -0.01;  // ... or one of their edges has a coupling (cot sum / 2) below this
    // M1 interface boundary layer: on the consumed side (silicon, poly) of every
    // interface with oxide, rows of points at normal spacing interface_h up to
    // depth interface_depth, then graded by interface_growth per row until the
    // spacing reaches the material's own size there.  Along the interface the
    // rows keep the interface's vertex spacing (anisotropic elements, so the
    // point count grows with the number of rows, not with 1/h^2).  Lagrangian:
    // rows the interface has not reached are kept with their values; rows the
    // interface eats (closer than near x interface_h) are removed; new rows
    // are added at the deep end, where the profile is smooth.  0: off.
    // thin films over a semiconductor interface face it vertex for vertex (2026-12-10, align_films
    // in remesh.cpp): no conforming split of the interface, whose tensor grid stays intact
    bool align_films = true;
    double interface_h = 0;        // um
    double interface_depth = 0.05; // um
    double interface_growth = 1.5;
    // M1.2 look-ahead: the step SUPREM wants next (s), with node velocities
    // from the mesh's XVEL/YVEL solutions.  Interior points and interface
    // layer rows that a boundary of their material would approach within
    // twice that step's motion are removed now, so SUPREM's half-area step
    // limit does not cut the step (and again at every step while the gap
    // halves).  0: off.
    double step_dt = 0;
    // Flow quality: oxide/nitride triangles with an angle below this (deg)
    // are refined by longest-edge bisection (graded to the boundary), since
    // the flow's Newton solve stalls on needles.  0: off.
    double flow_min_angle = 15;
    // M1.4: interior points inside the diametral circle of a boundary segment
    // (seeing it under more than encroach_angle) are not inserted (Ruppert).
    bool reject_encroaching = true;
    // M1.4 conforming pass (end of every update): boundary/interface edges
    // seen under more than conform_angle are split, at most conform_budget x
    // points splits (min 1000); see Quality / UpdateReport::conform_residual.
    double conform_angle = 90.5;
    double conform_budget = 0.5;
    // Snap to the cut (etch / deposit calls): a regular chain vertex whose shorter
    // adjacent segment is below cut_snap x its longer one is a cut point that landed
    // next to an existing vertex; it is merged away (the boundary moves by at most
    // that short segment) instead of leaving a sliver.  0: off.
    double cut_snap = 0;
    // Dose-error refinement: where the box method's lumped dose differs from the
    // linear profile's over a node's box by more than dose_error x peak x box area
    // (current profiles), triangles there get points down to half their size
    // (bounded by half the reference's finest spacing and 2 x min_split_length).  0: off.
    double dose_error = 0;
    // Layered film (after a deposit): the interior points of region film_region are
    // replaced by film_layers - 1 layers along the normals of its bottom interface,
    // at film_thick / film_layers apart; a layer point is used only inside the film
    // and clear (0.45 x layer spacing) of its boundaries and of the other layer
    // points, so converging normals at concave corners drop out and the regular
    // insertion fills there.  -1: off.
    int film_region = -1;
    int film_layers = 0;
    double film_thick = 0;   // um
};

struct UpdateReport {
    int interface_points = 0, interface_inserted = 0;
    int kept = 0, removed_interior = 0, removed_boundary = 0, inserted_boundary = 0, inserted_interior = 0;
    int encroach_splits = 0, flips = 0, new_triangles = 0;
    int encroach_rejected = 0;     // M1.4: candidate points not inserted (inside a segment's diametral circle)
    int cut_snaps = 0;             // chain vertices merged into a cut (cut_snap)
    int dose_flagged = 0;          // nodes above the dose-error tolerance
    int film_points = 0, film_dropped = 0;   // layered film: layer points used / rejected
    int conform_residual = 0;      // M1.4: boundary edges still encroached after the conforming pass (0 = invariant holds)
    std::vector<int> origin;       // per new point: old point index, -1 for inserted points
    std::vector<char> changed;     // per new point: inserted, or a vertex of a triangle the old mesh did not have
    std::vector<std::string> notes;
};

// Topology/geometry only: node values of the result are zero; use
// update_fields (transfer.hpp) with rep.changed.  Throws if m's B-rep is invalid.
Mesh update_mesh(const Mesh &m, const Mesh &reference, const UpdateOptions &o, UpdateReport &rep);

Quality measure_quality(const Mesh &m);
std::string format_quality(const Quality &q);

class SizeField;
// size: target size field (default: derived from m itself, with solution
// adaptation).  An external field is used when m is a coarse mesh built
// from repaired geometry (WP5) and the sizes come from the previous mesh.
Mesh remesh(const Mesh &m, const RemeshOptions &o, RemeshReport &rep, const SizeField *size = nullptr);

// Geometry preservation of a remesh: two-sided Hausdorff distance between
// the old and new boundaries <= tol, region areas equal within tol x
// perimeter (exact, up to rounding, for tol = 0).  Returns violations.
std::vector<std::string> compare_geometry(const Mesh &before, const Mesh &after, double tol = 0,
                                          size_t max_reports = 20);

// Gas nodes: a GAS node at exactly the points on EXPOSED or BACKSIDE faces
// (SUPREM mtest1: is_surf(p) || is_back(p)).
std::vector<std::string> check_gas_nodes(const Mesh &m, size_t max_reports = 20);

}  // namespace suprem_core
