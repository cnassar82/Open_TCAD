#include "cell_tet4_fvm.h"
#include "face_tri3_fvm.h"
#include <TNT/tnt.h>
#include <TNT/jama_lu.h>
#include <cmath>

AutoPtr<Elem> Tet4_FVM::build_fvm_side(const unsigned int i, bool proxy) const
{
  assert(i < 4);
  if (proxy) return Tet4::build_side(i, proxy);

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

// circumcentre of triangle (a, b, c) in its plane
static Point tri_circumcentre(const Point& a, const Point& b, const Point& c)
{
  const Point u = b - a, w = c - a;
  const Point n = u.cross(w);
  const Real nn = n.size_sq();
  if (nn < 1e-300) return (a + b + c) / 3.0;
  // a + (|u|^2 (w x n) + |w|^2 (n x u)) / (2 |n|^2)
  return a + (u.size_sq() * w.cross(n) + w.size_sq() * n.cross(u)) / (2.0 * nn);
}

void Tet4_FVM::prepare_for_fvm()
{
  const Point p[4] = { this->point(0), this->point(1), this->point(2), this->point(3) };
  vol = Tet4::volume();
  for (unsigned int e = 0; e < 6; ++e) { d[e] = 0.0; dt[e] = 0.0; l[e] = this->edge_length(e); }
  for (unsigned int i = 0; i < 4; ++i) { v[i] = 0.0; vt[i] = 0.0; }

  // tet circumcentre: 2 (p_i - p_0) . C = |p_i|^2 - |p_0|^2, i = 1..3
  Point C = 0.25 * (p[0] + p[1] + p[2] + p[3]);
  {
    const Point a = p[1] - p[0], b = p[2] - p[0], c = p[3] - p[0];
    const Real det = a.dot(b.cross(c));
    if (std::fabs(det) > 1e-300)
      C = p[0] + (a.size_sq() * b.cross(c) + b.size_sq() * c.cross(a) + c.size_sq() * a.cross(b))
                 / (2.0 * det);
  }

  // side circumcentres, inward unit normals and signed distance of C to each side
  Point F[4];
  Real hC[4];
  for (unsigned int s = 0; s < 4; ++s)
  {
    const Point& a = p[side_nodes_map[s][0]];
    const Point& b = p[side_nodes_map[s][1]];
    const Point& c = p[side_nodes_map[s][2]];
    F[s] = tri_circumcentre(a, b, c);
    Point n_in = -this->outside_unit_normal(s);
    hC[s] = (C - F[s]).dot(n_in);           // > 0: C on the side of the opposite node
  }

  for (unsigned int e = 0; e < 6; ++e)
  {
    const unsigned int na = edge_nodes_map[e][0], nb = edge_nodes_map[e][1];
    const Point M = 0.5 * (p[na] + p[nb]);
    const Point t = (p[nb] - p[na]).unit();
    Real de = 0.0;
    for (unsigned int k = 0; k < 2; ++k)
    {
      const unsigned int s = edge_sides_map[e][k];
      // third node of side s (not on edge e)
      unsigned int third = side_nodes_map[s][0] + side_nodes_map[s][1] + side_nodes_map[s][2] - na - nb;
      // in-side direction perpendicular to e, towards the third node
      Point u = (p[third] - M) - t * ((p[third] - M).dot(t));
      const Real us = u.size();
      if (us > 0) u /= us;
      const Real mf = (F[s] - M).dot(u);    // signed |MF|
      de += 0.5 * mf * hC[s];
    }
    d[e] = de;
  }

  for (unsigned int e = 0; e < 6; ++e)
  {
    const Real ve = d[e] * l[e] / 6.0;
    v[edge_nodes_map[e][0]] += ve;
    v[edge_nodes_map[e][1]] += ve;
  }

  // truncated: clip negative couplings at zero. Since sum_e d_e l_e / 3 == vol, clipping
  // always leaves the positive part vsum >= vol (30x-165x vol on cap/sliver tets), so the
  // clipped couplings are scaled by vol / vsum: then sum_e dt_e l_e / 3 == vol, node
  // volumes rebuilt from them are >= 0 and sum to the tet. A node left without volume
  // (all three of its edges clipped) falls back to barycentric quarters.
  Real vsum = 0.0;
  for (unsigned int e = 0; e < 6; ++e)
  {
    dt[e] = d[e] > 0.0 ? d[e] : 0.0;
    vsum += dt[e] * l[e] / 3.0;
  }
  if (vsum > vol && vsum > 0.0)
  {
    const Real scale = vol / vsum;
    for (unsigned int e = 0; e < 6; ++e) dt[e] *= scale;
    vsum = vol;
  }
  for (unsigned int e = 0; e < 6; ++e)
  {
    const Real ve = dt[e] * l[e] / 6.0;
    vt[edge_nodes_map[e][0]] += ve;
    vt[edge_nodes_map[e][1]] += ve;
  }
  // round-off remainder (or the whole volume of a degenerate tet with no positive coupling)
  const Real rest = (vol - vsum) / 4.0;
  bool bad = false;
  for (unsigned int i = 0; i < 4; ++i)
  {
    vt[i] += rest;
    if (!(vt[i] > 1e-12 * vol)) bad = true;
  }
  if (bad)
    for (unsigned int i = 0; i < 4; ++i) vt[i] = 0.25 * vol;

  prepare_for_vector_reconstruct();
}

void Tet4_FVM::prepare_for_vector_reconstruct()
{
  // least-squares matrix inv(A^T A) A^T with the 6 unit edge vectors as the rows of A
  TNT::Array2D<Real> A(6, 3, 0.0);
  for (unsigned int e = 0; e < 6; ++e)
  {
    Point dir = (this->point(edge_nodes_map[e][1]) - this->point(edge_nodes_map[e][0])).unit(true);   // a zero-length edge: zero row
    A[e][0] = dir(0);
    A[e][1] = dir(1);
    A[e][2] = dir(2);
  }
  TNT::Array2D<Real> AtA(3, 3, 0.0);
  for (int i = 0; i < 3; ++i)
    for (int j = 0; j < 3; ++j)
      for (int k = 0; k < 6; ++k)
        AtA[i][j] += A[k][i] * A[k][j];

  TNT::Array2D<Real> I(3, 3, 0.0);
  I[0][0] = I[1][1] = I[2][2] = 1.0;
  JAMA::LU<Real> lu(AtA);
  if (!lu.isNonsingular())
  {
    // degenerate (flat) tet: no gradient reconstruction
    for (int i = 0; i < 3; ++i)
      for (int e = 0; e < 6; ++e)
        least_squares_vector_reconstruct_matrix[i][e] = 0.0;
    return;
  }
  TNT::Array2D<Real> invAtA = lu.solve(I);

  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 6; ++e)
    {
      Real sum = 0.0;
      for (int k = 0; k < 3; ++k)
        sum += invAtA[i][k] * A[e][k];
      least_squares_vector_reconstruct_matrix[i][e] = sum;
    }
}

VectorValue<PetscScalar> Tet4_FVM::reconstruct_vector(const std::vector<PetscScalar> & var) const
{
  VectorValue<PetscScalar> V(0.0, 0.0, 0.0);
  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 6; ++e)
      V(i) += least_squares_vector_reconstruct_matrix[i][e] * var[e];
  return V;
}

VectorValue<AutoDScalar> Tet4_FVM::reconstruct_vector(const std::vector<AutoDScalar> & var) const
{
  VectorValue<AutoDScalar> V(AutoDScalar(0.0), AutoDScalar(0.0), AutoDScalar(0.0));
  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 6; ++e)
      V(i) += least_squares_vector_reconstruct_matrix[i][e] * var[e];
  return V;
}

// gradient from the edge differences: (var[b] - var[a]) / l_e = grad . t_e; exact for a
// linear field (the six edges over-determine the three components consistently)
template <typename T>
static VectorValue<T> tet4_grad(const Tet4_FVM * elem, const std::vector<T> & var)
{
  std::vector<T> df(6);
  for (unsigned int e = 0; e < 6; ++e)
  {
    unsigned int a = Tet4::edge_nodes_map[e][0];
    unsigned int b = Tet4::edge_nodes_map[e][1];
    df[e] = (var[b] - var[a]) / elem->fvm_edge_length(e);
  }
  return elem->reconstruct_vector(df);
}

VectorValue<PetscScalar> Tet4_FVM::gradient(const std::vector<PetscScalar> & var) const
{
  return tet4_grad(this, var);
}

VectorValue<AutoDScalar> Tet4_FVM::gradient(const std::vector<AutoDScalar> & var) const
{
  return tet4_grad(this, var);
}

VectorValue<Complex> Tet4_FVM::gradient(const std::vector<Complex> & var) const
{
  VectorValue<Complex> V(Complex(0,0), Complex(0,0), Complex(0,0));
  for (int i = 0; i < 3; ++i)
    for (int e = 0; e < 6; ++e)
    {
      unsigned int a = Tet4::edge_nodes_map[e][0];
      unsigned int b = Tet4::edge_nodes_map[e][1];
      Complex df = (var[b] - var[a]) / l[e];
      V(i) += least_squares_vector_reconstruct_matrix[i][e] * df;
    }
  return V;
}
