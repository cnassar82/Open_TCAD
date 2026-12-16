// Standalone check of Genius Tet4_FVM dual volumes (process3d audit P0.1 / P2.1).
// Built and run by suprem4/tests/test_genius_tet4_fvm.py against the Genius objects.
#include <cstdio>
#include <cmath>
#include <vector>
#include "node.h"
#include "cell_tet4_fvm.h"
#include "cell_prism6_fvm.h"

static int check(const char* name, const Point q[4], int expect_obtuse)
{
  std::vector<Node*> nodes;
  for (int i = 0; i < 4; ++i) nodes.push_back(Node::build(q[i], i).release());
  Tet4_FVM t;
  for (int i = 0; i < 4; ++i) t.set_node(i) = nodes[i];
  t.prepare_for_fvm();
  const Real vol = t.volume();
  Real sv = 0, svt = 0, sd = 0, sdt = 0, vmin = 1e300;
  bool neg = false;
  for (int i = 0; i < 4; ++i)
  {
    sv += t.partial_volume(i);
    svt += t.partial_volume_truncated(i);
    vmin = std::min(vmin, t.partial_volume_truncated(i));
  }
  for (int e = 0; e < 6; ++e)
  {
    sd += t.partial_volume_with_edge(e);
    sdt += t.partial_volume_with_edge_truncated(e);
    if (t.partial_area_with_edge(e) < 0) neg = true;
    if (t.partial_area_with_edge_truncated(e) < 0) return printf("FAIL %s dt<0\n", name), 1;
  }
  Real old_vt[4] = {0, 0, 0, 0}, vpos = 0;
  for (int e = 0; e < 6; ++e)
  {
    const Real de = std::max(0.0, t.partial_area_with_edge(e));
    const Real ve = de * t.fvm_edge_length(e) / 6.0;
    old_vt[Tet4::edge_nodes_map[e][0]] += ve;
    old_vt[Tet4::edge_nodes_map[e][1]] += ve;
    vpos += 2 * ve;
  }
  Real old_min = 1e300;
  for (int i = 0; i < 4; ++i) old_min = std::min(old_min, old_vt[i] + (vol - vpos) / 4);
  printf("   %s: clipped-coupling volume %.3g x vol, old min vt/vol %.3g\n", name, vpos / vol, old_min / vol);
  int bad = 0;
  const Real tol = 1e-10 * std::max(vol, 1e-300);
  if (std::fabs(sv - vol) > tol) bad = 1;
  if (std::fabs(svt - vol) > tol) bad = 1;
  if (std::fabs(sd - vol) > tol) bad = 1;
  if (std::fabs(sdt - vol) > tol) bad = 1;
  if (!(vmin > 0)) bad = 1;
  if (expect_obtuse >= 0 && int(neg) != expect_obtuse) bad = 1;
  // gradient of a linear field is exact
  std::vector<PetscScalar> f(4);
  for (int i = 0; i < 4; ++i) f[i] = 2.0 * q[i](0) - 3.0 * q[i](1) + 0.5 * q[i](2);
  VectorValue<PetscScalar> g = t.gradient(f);
  if (std::fabs(g(0) - 2.0) + std::fabs(g(1) + 3.0) + std::fabs(g(2) - 0.5) > 1e-8) bad = 1;
  printf("%s %s vol=%.6g sum_v=%.6g sum_vt=%.6g sum_dt=%.6g min_vt=%.6g obtuse=%d\n",
         bad ? "FAIL" : "ok", name, vol, sv, svt, sdt, vmin, int(neg));
  for (int i = 0; i < 4; ++i) delete nodes[i];
  return bad;
}

// Prism6_FVM on levels that tilt (surface-following meshes: vertical side edges, tilted
// triangles; audit P2.4). Exact volume = projected area x mean height; the node volumes
// must sum to it. The discrete energies sum_e d_e/l_e (du_e)^2 / (vol |g|^2) are reported:
// on tilted end faces no two-point weight is exact for every direction (O(sin tilt)).
static int check_prism(const char* name, Real slope_x, Real slope_z, Real ytop)
{
  // acute bottom triangle in x-z, levels y = slope_x x + slope_z z, vertical side edges
  const Real xz[3][2] = { {0.0, 0.0}, {1.0, 0.1}, {0.4, 0.9} };
  Point q[6];
  for (int i = 0; i < 3; ++i)
  {
    const Real yb = slope_x * xz[i][0] + slope_z * xz[i][1];
    q[i] = Point(xz[i][0], yb, xz[i][1]);
    q[i + 3] = Point(xz[i][0], yb + ytop * (1.0 + 0.1 * i), xz[i][1]);
  }
  std::vector<Node*> nodes;
  for (int i = 0; i < 6; ++i) nodes.push_back(Node::build(q[i], i).release());
  Prism6_FVM t;
  for (int i = 0; i < 6; ++i) t.set_node(i) = nodes[i];
  t.prepare_for_fvm();
  const Real vol = t.volume();
  Real sv = 0, svt = 0;
  for (int i = 0; i < 6; ++i) { sv += t.partial_volume(i); svt += t.partial_volume_truncated(i); }
  // horizontal energy for g = (1, 0, 0) and (0, 0, 1)
  Real ex = 0, ez = 0, ey = 0;
  for (int e = 0; e < 9; ++e)
  {
    const Point dx = q[Prism6::edge_nodes_map[e][1]] - q[Prism6::edge_nodes_map[e][0]];
    const Real w = t.partial_area_with_edge(e) / dx.size();
    ex += w * dx(0) * dx(0);
    ez += w * dx(2) * dx(2);
    ey += w * dx(1) * dx(1);
  }
  int bad = 0;
  if (std::fabs(sv / vol - 1) > 1e-10 || std::fabs(svt / vol - 1) > 1e-10) bad = 1;
  if (std::fabs(ex / vol - 1) > 0.25 || std::fabs(ez / vol - 1) > 0.25) bad = 1;
  printf("%s prism %s: sum_v/vol %.6f sum_vt/vol %.6f  energy_x/vol %.4f energy_z/vol %.4f"
         " energy_y/vol %.4f\n", bad ? "FAIL" : "ok", name, sv / vol, svt / vol, ex / vol, ez / vol, ey / vol);
  for (int i = 0; i < 6; ++i) delete nodes[i];
  return bad;
}

int main()
{
  int bad = 0;
  const Point reg[4] = { Point(1,1,1), Point(1,-1,-1), Point(-1,1,-1), Point(-1,-1,1) };
  bad += check("regular", reg, false);
  const Point corner[4] = { Point(0,0,0), Point(1,0,0), Point(0,1,0), Point(0,0,1) };
  bad += check("corner", corner, true);
  const Point flat[4] = { Point(0,0,0), Point(1,0,0), Point(0.5,0.9,0), Point(0.5,0.3,0.02) };
  bad += check("flat", flat, true);
  const Point cap[4] = { Point(0,0,0), Point(1,0,0), Point(0.5,0.866,0), Point(0.5,0.289,0.05) };
  bad += check("cap", cap, true);
  const Point sliver[4] = { Point(0,0,0), Point(1,1,0), Point(1,0,0.05), Point(0,1,0.05) };
  bad += check("sliver", sliver, -1);
  const Point needle[4] = { Point(0,0,0), Point(0.01,0,0), Point(0,0.01,0), Point(0.003,0.003,1) };
  bad += check("needle", needle, true);

  // degenerate (coplanar) tet must not crash the least-squares setup
  {
    std::vector<Node*> n;
    const Point d[4] = { Point(0,0,0), Point(1,0,0), Point(0,1,0), Point(1,1,0) };
    for (int i = 0; i < 4; ++i) n.push_back(Node::build(d[i], i).release());
    Tet4_FVM t;
    for (int i = 0; i < 4; ++i) t.set_node(i) = n[i];
    t.prepare_for_fvm();
    std::vector<PetscScalar> f(4, 1.0);
    VectorValue<PetscScalar> g = t.gradient(f);
    printf("ok degenerate g=(%g,%g,%g)\n", g(0), g(1), g(2));
    for (int i = 0; i < 4; ++i) delete n[i];
  }
  bad += check_prism("right", 0.0, 0.0, 0.3);
  bad += check_prism("tilt-15", std::tan(15 * M_PI / 180), 0.0, 0.3);
  bad += check_prism("tilt-30", std::tan(30 * M_PI / 180), 0.0, 0.3);
  bad += check_prism("tilt-45xz", std::tan(30 * M_PI / 180), std::tan(30 * M_PI / 180), 0.3);
  printf(bad ? "FAILED %d\n" : "ALL OK\n", bad);
  return bad ? 1 : 0;
}
