// Point location in a triangle mesh and the size field derived from it.
#pragma once
#include <array>
#include <vector>

#include "suprem_core/mesh.hpp"

namespace suprem_core {

// Bucket-grid point locator over the triangles of a mesh.
class TriangleLocator {
  public:
    // material >= 0: only triangles of that material are searched
    explicit TriangleLocator(const Mesh &m, int material = -1);
    // Triangle containing p and its barycentric coordinates.  When p lies
    // outside the mesh the triangle at the smallest Euclidean distance is
    // returned, with the coordinates of the closest point on it (2026-12-02,
    // audit C6).  Returns -1 only for an empty mesh.
    int locate(const Point &p, double bary[3]) const;

  private:
    const Mesh &m_;
    double x0_ = 0, y0_ = 0, cell_ = 1;
    int nx_ = 1, ny_ = 1;
    std::vector<std::vector<int>> bucket_;
    double score(int t, const Point &p, double bary[3]) const;
    double distance(int t, const Point &p, double bary[3]) const;
};

// Isotropic mesh-size field of an existing mesh.  Per triangle the size is
// the area-equivalent edge length ("area"), the smallest altitude ("min")
// or the longest edge (LONGEST);
// vertex sizes are area-weighted means (degenerate triangles carry no
// weight) and are interpolated linearly, then scaled and clamped.
// Optionally tightened where the dopant profiles are steep.
class SizeField {
  public:
    enum Mode { AREA, FINEST, LONGEST, AREA_SI };   // LONGEST: area-weighted longest edge;
    // AREA_SI (regrid): AREA in silicon, LONGEST in every other material (thin films stay thin-and-long)
    // material >= 0: built from the triangles of that material only, and
    // evaluated in the nearest of them (the size a material had, also where
    // it has since moved)
    SizeField(const Mesh &m, Mode mode, double scale, double hmin, double hmax, int material = -1);
    double operator()(const Point &p) const;
    // Solution adaptation: where a conserved dopant varies by more than
    // `decades` (log10) across an old triangle, the size there shrinks in
    // proportion, but never below the old mesh's finest local size (smallest
    // altitude): the new mesh resolves at least what the old one did, and
    // is never refined beyond it.
    void adapt_to_solution(double decades, double floor_um = 0);
    // The same with the dopant variation measured on another mesh `cur` (the current
    // profiles) while the sizes stay those of this field's mesh (2026-12-02, audit C2: the
    // regeneration adapted to the reference mesh's stale profiles).  The target size of a
    // point of this field is the smallest target of the vertices of the cur triangle
    // containing (or nearest to) it.
    void adapt_to_solution_of(const Mesh &cur, double decades, double floor_um = 0);
    // device export: refine silicon where the equilibrium potential psi = kT asinh(N/2ni) of the
    // net doping varies by more than dpsi_v volts across a triangle (junctions)
    void adapt_to_potential(double dpsi_v);
    // Solution coarsening (regrid): inside silicon, away from every material
    // boundary, the size may grow to where a conserved dopant varies by
    // `decades` (log10) per element, by at most `factor` per call (and up to
    // hmax).  Points on boundaries, interfaces and other materials keep
    // their size: geometry resolution is unchanged.
    void coarsen_to_solution(double decades, double factor);
    // Device mesh: at least `size` um at every material boundary and exposed surface, and
    // everywhere in dielectrics and TiSi2; the interiors of silicon and poly keep their sizes
    void coarsen_boundaries(double size);
    // Material-aware regrid size field (2026-12-02), replacing the sizes taken from the old mesh:
    //  - silicon: hmax, refined where a conserved dopant's gradient asks for it (`decades` per
    //    element, from the old triangles' variation per unit length), never below si_floor;
    //  - every other material (oxide, nitride, poly, ...): local thickness / across, at least
    //    film_floor (one element across films thinner than film_thin); the thickness at a region-boundary vertex is the distance along its inward
    //    normal to the facing boundary of the same region, inside the region the value of the
    //    nearest boundary vertex.  Dopant gradients in these materials do not refine them;
    //  - silicon points on an interface or the exposed surface: at most si_surface;
    //  - a point shared by several materials takes the smallest of their sizes.
    // Grading is left to the mesher (hgrad).  Returns the number of non-silicon points sized.
    int rebuild_material_aware(double decades, double si_floor, double across, double film_floor, double film_thin = 0.02,
                               double si_surface = 0.005);
    // Analytic Euler estimate of the 2D vertex count an isotropic mesh with this size field
    // will generate: 0.5 * sum(Area / (sqrt(3)/4 * h^2)) + 0.5 * sum(L_bnd / h_bnd).
    double estimate_points() const;
    // Smoothly coarsen this size field so estimate_points() <= max_points.  Thick non-silicon
    // regions and deep bulk silicon coarsen first; thin dielectric barriers and silicon
    // interfaces are preserved unless a uniform fallback is still needed.  Returns the
    // effective coarsening multiplier applied (1.0 when already within budget).
    double enforce_point_budget(double max_points);
    double hmin() const { return hmin_; }
    double hmax() const { return hmax_; }
    // Inside the mesh's own triangles the sizes are not clamped to hmax (hmax stays the value
    // outside them).  The Lagrangian update measures a mesh against its own reference: a tensor
    // grid's 2 um x 20 nm cells are their own target, and clamping their 2 um edges to hmax split
    // every interface edge, and the Delaunay triangulation then fanned each new surface point
    // to nodes a micron deep (2026-12-10, NPN emitter: junction depth 0.25 -> 0.25-1.1 um in
    // one 750 C step).
    void uncap() { capped_ = false; }

  private:
    double estimate_points_for(const std::vector<double> &sz) const;
    const Mesh &m_;
    TriangleLocator loc_;
    std::vector<double> size_;     // per point
    std::vector<double> finest_;   // per point: area-weighted smallest altitude
    Mode mode_;
    double scale_, hmin_, hmax_;
    bool capped_ = true;
    int material_ = -1;
};

}  // namespace suprem_core
