// Polygon etch: material outlines minus a cutter polygon, remeshing only the band of
// triangles the cutter touches, with conservative field transfer (see src/etch.cpp).
#pragma once
#include <string>
#include <vector>

#include "suprem_core/mesh.hpp"
#include "suprem_core/remesh.hpp"

namespace suprem_core {

struct EtchOptions {
    double resolution_um = kResolutionUm;   // pieces smaller than resolution^2 are dropped
    // >= 0: the cut part is not removed but becomes this material (silicide growth); its
    // nodes take the old field there (dopant moves with the converted material)
    int relabel_to = -1;
};

struct EtchResult {
    bool ok = false, changed = false;
    std::string message;
    int removed = 0, crossing = 0, crumbs = 0, cleaned = 0, merged = 0, split_regions = 0;
    int points_kept = 0, triangles_kept = 0, band_triangles_in = 0, band_triangles_out = 0;
    double inventory_error = 0;
    int new_region = -1;
    double film_area = 0;   // deposit: area of the triangulated coat (um2)
    Mesh mesh;
};

// One connected piece per region (SUPREM's contract): further pieces of a region become
// new regions of the same material; empty regions are dropped.  Returns the regions added.
int split_disconnected_regions(Mesh &m);

// material: SUPREM material number of the etched material, or < 0 for every material.
// cutter: closed polygon (um), the region to remove.
EtchResult polygon_etch(const Mesh &m, const std::vector<Point> &cutter, int material, const EtchOptions &opt = {});

// Deposit `material` of thickness thick_um conformally (round joins, outer-edge spacing
// space_um); the film is the new region res.new_region, its nodes zero.
// Isotropic (wet) etch: remove `material` within `thick_um` of its exposed surface.
EtchResult isotropic_etch(const Mesh &m, int material, double thick_um, const EtchOptions &opt = {});
// Material `from` within d_um of its edges with `near` (GAS: its exposed edges) becomes
// `to` (exact relabelling; the converted part keeps its dopant).
EtchResult relabel_near(const Mesh &m, int from, int near, double d_um, int to, const EtchOptions &opt = {});
// Length of the edges between materials a and b (b = GAS: a's exposed edges), um.
double interface_length(const Mesh &m, int a, int b);
EtchResult polygon_deposit(const Mesh &m, int material, double thick_um, double space_um, int layers = 1);

}  // namespace suprem_core
