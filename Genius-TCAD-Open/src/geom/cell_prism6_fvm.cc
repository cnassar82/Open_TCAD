#include "cell_prism6_fvm.h"
#include "face_tri3_fvm.h"
#include "face_quad4_fvm.h"
#include <TNT/tnt.h>
#include <TNT/jama_lu.h>
#include <cmath>

AutoPtr<Elem> Prism6_FVM::build_fvm_side(const unsigned int i, bool proxy) const
{
  assert(i < 5);
  if (proxy) return Prism6::build_side(i, proxy);

  if (side_n_nodes[i] == 3)
  {
    Tri3_FVM* face = new Tri3_FVM;
    for (unsigned int n = 0; n < 3; ++n)
    {
      unsigned int id = side_nodes_map[i][n];
      face->set_node(n) = this->get_node(id);
      face->hold_fvm_node(n, this->get_fvm_node(id));
    }
    face->subdomain_id() = this->subdomain_id();
    face->prepare_for_fvm();
    return AutoPtr<Elem>(face);
  }
  else
  {
    Quad4_FVM* face = new Quad4_FVM;
    for (unsigned int n = 0; n < 4; ++n)
    {
      unsigned int id = side_nodes_map[i][n];
      face->set_node(n) = this->get_node(id);
      face->hold_fvm_node(n, this->get_fvm_node(id));
    }
    face->subdomain_id() = this->subdomain_id();
    face->prepare_for_fvm();
    return AutoPtr<Elem>(face);
  }
}

void Prism6_FVM::prepare_for_fvm()
{
  vol = Prism6::volume();
  for (unsigned int i = 0; i < 6; ++i) { v[i] = 0.0; vt[i] = 0.0; }
  for (unsigned int e = 0; e < 9; ++e) { d[e] = 0.0; dt[e] = 0.0; l[e] = this->edge_length(e); }

  // 2D Voronoi decomposition of the bottom triangle (0, 1, 2) projected onto the plane
  // normal to the extrusion axis (the mean side edge). The prism's volume is that
  // projected area times the mean side-edge length, also when the end triangles are
  // tilted (surface-following levels with vertical side edges); the tilted triangle
  // itself would overstate volumes and vertical-face areas by 1/cos(tilt). For a right
  // prism the projection is the triangle itself.
  Point axis = (this->point(3) - this->point(0)) + (this->point(4) - this->point(1))
             + (this->point(5) - this->point(2));
  // a collapsed prism (no height) has no side-edge axis: use the end triangle's normal, or
  // none at all (projection = identity) if that is degenerate too
  const Real axis_len = axis.size();
  if (axis_len > 0.0)
    axis = axis * (1.0 / axis_len);
  else
  {
    const Point nrm = (this->point(1) - this->point(0)).cross(this->point(2) - this->point(0));
    const Real nrm_len = nrm.size();
    axis = nrm_len > 0.0 ? nrm * (1.0 / nrm_len) : Point(0.0, 0.0, 0.0);
  }
  auto proj = [&axis](const Point & p) -> Point { return p - axis * p.dot(axis); };
  const Point pp[3] = { proj(this->point(0)), proj(this->point(1)), proj(this->point(2)) };
  const Point& p0 = pp[0];
  const Point& p1 = pp[1];
  const Point& p2 = pp[2];
  Real area2d = 0.5 * (p1 - p0).cross(p2 - p0).size();

  Point cc;
  {
    Point v12 = p0 - p1;
    Point v23 = p1 - p2;
    Point v13 = p0 - p2;
    Real ccdet = v12.cross(v23).size_sq();
    if (ccdet > 1e-30)
    {
      Real alpha =  v23.size_sq() * v12.dot(v13) / (2.0 * ccdet);
      Real beta  = -v13.size_sq() * v12.dot(v23) / (2.0 * ccdet);
      Real gamma =  v12.size_sq() * v13.dot(v23) / (2.0 * ccdet);
      cc = alpha * p0 + beta * p1 + gamma * p2;
    }
    else
    {
      cc = (p0 + p1 + p2) / 3.0;
    }
  }

  Real d2d[3], dt2d[3], l2d[3];
  unsigned int obtuse_edge = invalid_uint;
  const unsigned int tri_edges[3][2] = {{0,1},{1,2},{2,0}};
  for (unsigned int i = 0; i < 3; ++i)
  {
    Point a = pp[tri_edges[i][0]];
    Point b = pp[tri_edges[i][1]];
    Point c = pp[(2 + i) % 3];
    Point mid = 0.5 * (a + b);
    l2d[i] = (a - b).size();
    if ((a - c).cos_angle(b - c) < 0.0)
    {
      d2d[i] = -(mid - cc).size();
      obtuse_edge = i;
    }
    else
    {
      d2d[i] = (mid - cc).size();
    }
    dt2d[i] = d2d[i];
  }

  if (obtuse_edge != invalid_uint)
  {
    unsigned int obtuse_node = (2 + obtuse_edge) % 3;
    Point a = pp[tri_edges[obtuse_edge][0]];
    Point b = pp[tri_edges[obtuse_edge][1]];
    Point c = pp[obtuse_node];
    Real a1 = (a - b).angle(a - c);
    Real a2 = (b - a).angle(b - c);
    Point pre_mid = 0.5 * (a + c);
    Point pos_mid = 0.5 * (b + c);
    Point m1 = a + (b - a).unit() * ((pre_mid - a).size() / std::cos(a1));
    Point m2 = b + (a - b).unit() * ((pos_mid - b).size() / std::cos(a2));
    dt2d[obtuse_edge] = 0.0;
    dt2d[(obtuse_edge + 2) % 3] = (pre_mid - m1).size();
    dt2d[(obtuse_edge + 1) % 3] = (pos_mid - m2).size();
  }

  Real a2d[3] = {0.0, 0.0, 0.0};
  Real at2d[3] = {0.0, 0.0, 0.0};
  for (unsigned int i = 0; i < 3; ++i)
  {
    unsigned int n1 = tri_edges[i][0];
    unsigned int n2 = tri_edges[i][1];
    a2d[n1]  += 0.25 * l2d[i] * d2d[i];
    a2d[n2]  += 0.25 * l2d[i] * d2d[i];
    at2d[n1] += 0.25 * l2d[i] * dt2d[i];
    at2d[n2] += 0.25 * l2d[i] * dt2d[i];
  }
  if (obtuse_edge != invalid_uint)
  {
    unsigned int obtuse_node = (2 + obtuse_edge) % 3;
    unsigned int n1 = tri_edges[obtuse_edge][0];
    unsigned int n2 = tri_edges[obtuse_edge][1];
    at2d[obtuse_node] = area2d - at2d[n1] - at2d[n2];
  }

  // Average extrusion height dz (along the axis)
  Real dz = ((this->point(3) - this->point(0)).dot(axis) + (this->point(4) - this->point(1)).dot(axis)
           + (this->point(5) - this->point(2)).dot(axis)) / 3.0;

  // Bottom triangle edges (0,1,2) and top triangle edges (6,7,8): the strip dz/2 x d2d
  // across the projected bisector. On tilted end faces no two-point weight is exact for
  // every field direction; this one keeps fields along the tilted surface (channel
  // current on surface-following meshes) closest and makes Truncation=no and the default
  // truncation agree (2026-12-16: a weight scaled by l / l_proj, exact for horizontal
  // fields, read 4 % high on a surface-following MOSFET slice against Kuhn tets)
  for (unsigned int i = 0; i < 3; ++i)
  {
    d[i]      = 0.5 * dz * d2d[i];
    dt[i]     = 0.5 * dz * dt2d[i];
    d[i + 6]  = 0.5 * dz * d2d[i];
    dt[i + 6] = 0.5 * dz * dt2d[i];
  }
  // Vertical z edges (3,4,5): Voronoi face area equals 2D node area
  for (unsigned int i = 0; i < 3; ++i)
  {
    d[i + 3]  = a2d[i];
    dt[i + 3] = at2d[i];
  }
  // Node partial volumes
  for (unsigned int i = 0; i < 3; ++i)
  {
    v[i]      = 0.5 * dz * a2d[i];
    v[i + 3]  = 0.5 * dz * a2d[i];
    vt[i]     = 0.5 * dz * at2d[i];
    vt[i + 3] = 0.5 * dz * at2d[i];
  }

  prepare_for_vector_reconstruct();
}

void Prism6_FVM::prepare_for_vector_reconstruct()
{
  // Least-squares matrix inv(A^T A) A^T where rows of A are the 9 unit edge vectors
  TNT::Array2D<Real> A(9, 3, 0.0);
  for (unsigned int e = 0; e < 9; ++e)
  {
    Point dir = (this->point(edge_nodes_map[e][1]) - this->point(edge_nodes_map[e][0])).unit(true);   // a zero-length edge: zero row
    A[e][0] = dir(0);
    A[e][1] = dir(1);
    A[e][2] = dir(2);
  }
  TNT::Array2D<Real> AtA(3, 3, 0.0);
  for (int i = 0; i < 3; ++i)
    for (int j = 0; j < 3; ++j)
      for (int k = 0; k < 9; ++k)
        AtA[i][j] += A[k][i] * A[k][j];

  TNT::Array2D<Real> I(3, 3, 0.0);
  I[0][0] = I[1][1] = I[2][2] = 1.0;
  JAMA::LU<Real> lu(AtA);
  if (!lu.isNonsingular())
  {
    // degenerate (flat) prism: no gradient reconstruction (as Tet4_FVM)
    for (int i = 0; i < 3; ++i)
      for (int e = 0; e < 9; ++e)
        least_squares_vector_reconstruct_matrix[i][e] = 0.0;
    return;
  }
  TNT::Array2D<Real> invAtA = lu.solve(I);

  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 9; ++e)
    {
      Real sum = 0.0;
      for (int k = 0; k < 3; ++k)
        sum += invAtA[i][k] * A[e][k];
      least_squares_vector_reconstruct_matrix[i][e] = sum;
    }
}

VectorValue<PetscScalar> Prism6_FVM::reconstruct_vector(const std::vector<PetscScalar> & var) const
{
  VectorValue<PetscScalar> V(0.0, 0.0, 0.0);
  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 9; ++e)
      V(i) += least_squares_vector_reconstruct_matrix[i][e] * var[e];
  return V;
}

VectorValue<AutoDScalar> Prism6_FVM::reconstruct_vector(const std::vector<AutoDScalar> & var) const
{
  VectorValue<AutoDScalar> V(AutoDScalar(0.0), AutoDScalar(0.0), AutoDScalar(0.0));
  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 9; ++e)
      V(i) += least_squares_vector_reconstruct_matrix[i][e] * var[e];
  return V;
}

template <typename T>
static VectorValue<T> prism6_grad(const Prism6_FVM * elem, const std::vector<T> & var)
{
  // Reconstruct gradient from edge finite differences using least-squares matrix:
  // for each edge e=(a,b), (var[b]-var[a]) / l[e] = grad(var) . unit_dir(e)
  std::vector<T> df(9);
  for (unsigned int e = 0; e < 9; ++e)
  {
    unsigned int a = Prism6::edge_nodes_map[e][0];
    unsigned int b = Prism6::edge_nodes_map[e][1];
    Real len = elem->edge_length(e);
    df[e] = (var[b] - var[a]) / len;
  }
  return elem->reconstruct_vector(df);
}

VectorValue<PetscScalar> Prism6_FVM::gradient(const std::vector<PetscScalar> & var) const
{
  return prism6_grad(this, var);
}

VectorValue<AutoDScalar> Prism6_FVM::gradient(const std::vector<AutoDScalar> & var) const
{
  return prism6_grad(this, var);
}

VectorValue<Complex> Prism6_FVM::gradient(const std::vector<Complex> & var) const
{
  VectorValue<Complex> V(Complex(0,0), Complex(0,0), Complex(0,0));
  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 9; ++e)
    {
      unsigned int a = Prism6::edge_nodes_map[e][0];
      unsigned int b = Prism6::edge_nodes_map[e][1];
      Complex df = (var[b] - var[a]) / l[e];
      V(i) += least_squares_vector_reconstruct_matrix[i][e] * df;
    }
  return V;
}
