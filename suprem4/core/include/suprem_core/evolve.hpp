// WP5: boundary motion, geometric events and repair.
//
// Geometry is represented per material as polygons on an exact integer grid
// (Clipper2, 1e-6 um).  Events are found by morphology with the event size
// delta (default 1 nm):
//   thin    part of a consumed-material region narrower than delta (opening;
//           protected growing materials such as oxide are exempt)
//           -> given to the neighbour sharing most of its boundary
//              (removed if that neighbour is the ambient)
//   crumb   connected component narrower than delta/8 everywhere (e.g. a
//           remnant of a removed piece) -> as thin
//   gap     ambient gap narrower than delta (opening of the ambient)
//           -> filled by the highest-priority adjacent material
//   cavity  ambient pocket enclosed by material (cannot be represented)
//           -> filled by the highest-priority adjacent material
// The repaired polygons are turned back into a mesh: planar straight-line
// graph of all polygon edges (T-junctions split, crossings resolved by the
// CDT), triangles labelled by point in polygon, regions = connected
// components per material (cut to be simply connected: SUPREM regions have
// one boundary loop), then the WP3 remesh with the previous mesh's size
// field and the WP4 field transfer.
#pragma once
#include <functional>
#include <string>
#include <vector>

#include "suprem_core/mesh.hpp"
#include "suprem_core/remesh.hpp"

namespace suprem_core {

class SizeField;

struct Shape {
    int material = 0;
    std::vector<std::vector<Point>> loops;   // outer boundary and holes (um)
};

// Boundary code of a domain-boundary segment (EXPOSED, BACKSIDE, BC_OFFSET).
using BoundaryCode = std::function<int(const Point &, const Point &)>;

std::vector<Shape> mesh_shapes(const Mesh &m);   // one shape per region (needs a valid B-rep)
// Per material, the union of its triangles: robust to overlapping or
// crossing boundaries (a collision produced by the motion).
std::vector<Shape> mesh_shapes_union(const Mesh &m);
// Codes taken from the coded (non-exposed) boundary of m; EXPOSED elsewhere.
BoundaryCode boundary_codes_of(const Mesh &m);

struct RepairOptions {
    double delta = 1e-3;   // um
    std::vector<int> fill_priority = {SIO2, OXNI, SINI, POLY, SI, AL, PHRS, GAAS, TISI2, TI, MO};
    // Growing materials: a film thinner than delta is real (native / early
    // oxide), never thinned away; only their crumbs smaller than delta^2 go.
    std::vector<int> protect = {SIO2};
};

struct RepairEvent {
    std::string kind;      // thin | crumb | gap | cavity
    int material = 0;      // material the piece came from (GAS for gaps/cavities)
    int to = 0;            // material it went to (GAS = removed)
    double area = 0;       // um^2
    Point at;              // a point of the piece
    std::vector<std::vector<Point>> piece;   // the piece itself (loops, nonzero winding; um)
};

std::vector<RepairEvent> repair_shapes(std::vector<Shape> &shapes, const RepairOptions &o);

// WP6c: the events applied to the mesh itself, locally.  thin / crumb
// pieces: the triangles whose centroid lies in the piece change to the
// receiving material (or are removed when it goes to the ambient); gap /
// cavity pieces: a constrained triangulation of the boundary points around
// the piece, and its triangles inside the piece join the receiving material.
// No point is moved; the only points created are the mouths of gap pieces on
// the boundary edges (so that the fill fits the piece); everything outside
// the pieces is unchanged.
// Node values of new (point, material) pairs are copies from the point's
// other nodes (the caller transfers the fields from the original mesh).
struct LocalRepairReport {
    int relabeled = 0, removed = 0, filled = 0, dropped_points = 0, split = 0;
    int contacts = 0;            // zipper operations closing surfaces closer than delta/2
    int needles = 0;             // triangles of sub-delta/8 needles given to their neighbour (also without events)
    int welds = 0;               // M1.5: edges below delta/10 (1 A) collapsed (counted in contacts too)
    std::vector<int> origin;     // per point of the result: point of the input (-1: split point at a gap mouth)
    std::vector<char> touched;   // per point of the result: vertex of a changed triangle
    std::vector<std::string> notes;
};
// Returns false (m unchanged) when an event cannot be applied locally;
// true with nothing changed when every piece is below the mesh scale.
// delta: event size (um); a fan smaller than delta^2 left touching its region at
// one point goes to its neighbour material.
bool local_event_repair(Mesh &m, const std::vector<RepairEvent> &ev, LocalRepairReport &rep, double delta = 1e-3);
// Adjacent regions of one material merged into one (kept only when the SUPREM
// contract still holds); returns the number of merges.
int merge_same_material_regions(Mesh &m);
// Detection (mesh_shapes_union + repair_shapes) and local repair, repeated
// until no event is left (at most `rounds` times): pieces of a piece that
// were below the mesh scale in one round can be resolved in the next.
// origin / touched refer to the input mesh; events: all events seen.
// first_events (2026-12-02, audit C8): the events repair_shapes already found on this very mesh,
// used for the first round instead of computing them again
bool apply_events_locally(Mesh &m, const RepairOptions &o, LocalRepairReport &rep, std::vector<RepairEvent> *events = nullptr,
                          int rounds = 3, const std::vector<RepairEvent> *first_events = nullptr);

// Before a regeneration: fill every ambient slit narrower than delta that is
// bounded by material along its length, including those below the
// significance filter (no event: e.g. a sub-grid slit left between two
// surfaces, which SUPREM's float coordinates would close by motion), and
// give needles of any material narrower than delta/8 (folded-back spikes) to
// their neighbour.
// Returns the number of pieces resolved.
int clean_shapes(std::vector<Shape> &shapes, const RepairOptions &o);

// Mesh of the shapes: metadata and species from `reference`, node values zero.
// size: target sizes (nullptr: from the coarse mesh itself).
Mesh mesh_from_shapes(const std::vector<Shape> &shapes, const Mesh &reference, const BoundaryCode &code,
                      const SizeField *size, const RemeshOptions &o, RemeshReport &rep,
                      std::vector<std::string> *notes = nullptr);

using Velocity = std::function<Point(const Point &, double t)>;   // um per time unit at time t

struct EvolveOptions {
    RepairOptions repair;
    RemeshOptions remesh;
    double max_step = 1e-3;          // um per step (also limited to delta / 4 so that gaps are seen before closing)
    double min_area_ratio = 0.5;     // no triangle loses more than this fraction... kept per step
    double rebuild_area_ratio = 0.3; // rebuild when a triangle falls below this fraction of its area at the last rebuild
    int max_steps = 100000;
    bool check_every_step = true;    // invariants + B-rep after every step (test mode)
};

struct EvolveReport {
    int steps = 0, rebuilds = 0, halvings = 0;
    std::vector<RepairEvent> events;
    std::vector<std::string> notes;
    std::vector<std::string> failures;   // invariant / B-rep violations (empty = ok)
};

// Move the mesh with the velocity field for `time`, detecting and repairing
// events and regenerating the mesh (with field transfer) as needed.
void evolve(Mesh &m, const Velocity &v, double time, const EvolveOptions &o, EvolveReport &rep);

}  // namespace suprem_core
