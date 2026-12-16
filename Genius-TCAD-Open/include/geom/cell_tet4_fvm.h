#ifndef __cell_tet4_fvm_h__
#define __cell_tet4_fvm_h__

#include "genius_common.h"
#include "cell_tet4.h"

// Finite-volume tetrahedron: the box (Voronoi dual) method.
//
// For edge e = (a, b) the dual face inside the tet is the planar polygon M-F1-C-F2 on the
// bisector plane of e, with M the edge midpoint, F1, F2 the circumcentres of the two sides
// sharing e and C the circumcentre of the tet. It splits into two right triangles
// (M, F_f, C): MF_f lies in side f perpendicular to e, CF_f is normal to side f, so
//   d_e = sum_f 1/2 * s(MF_f) * s(CF_f)
// with s(MF_f) the length of MF_f, negative when F_f is on the far side of e from the
// third node of side f (obtuse side angle), and s(CF_f) the distance of C to side f,
// negative when C is on the far side of side f from the opposite node. A non-Delaunay
// tet gives negative couplings (reported, never hidden). Node partial volume:
//   v_n = sum over the edges of n of d_e * l_e / 6   (pyramids on the dual faces)
// and sum_n v_n equals the tet volume exactly.
// Truncated variant: couplings clipped at zero and scaled by vol / sum(dt l / 3) so they
// again integrate to the tet volume; node volumes rebuilt from them (barycentric quarters
// if a node would get none), so volumes stay positive and sum to the tet.
class Tet4_FVM : public Tet4
{
public:
  Tet4_FVM(Elem* p = NULL) : Tet4(p) { clear_fvm(); }

  Tet4_FVM(const unsigned int nn, const unsigned int ns, Elem* p) : Tet4(nn, ns, p) { clear_fvm(); }

  virtual ElemType type() const { return TET4_FVM; }

  virtual FVM_Node * get_fvm_node(const unsigned int i) const { return _fvm_node[i]; }
  virtual FVM_Node * get_side_fvm_node(const unsigned int s, const unsigned int i) const
  { return _fvm_node[side_nodes_map[s][i]]; }
  virtual void hold_fvm_node(const unsigned int i, FVM_Node *pn) { _fvm_node[i] = pn; }
  virtual bool is_fvm_elem() const { return true; }

  virtual AutoPtr<Elem> build_fvm_side(const unsigned int i, bool proxy = true) const;

  virtual VectorValue<PetscScalar> gradient(const std::vector<PetscScalar> & var) const;
  virtual VectorValue<Complex> gradient(const std::vector<Complex> & var) const;
  virtual VectorValue<AutoDScalar> gradient(const std::vector<AutoDScalar> & var) const;

  virtual VectorValue<PetscScalar> reconstruct_vector(const std::vector<PetscScalar> & var) const;
  virtual VectorValue<AutoDScalar> reconstruct_vector(const std::vector<AutoDScalar> & var) const;

  virtual Real volume() const { return vol; }
  virtual Real partial_volume(unsigned int i) const { return v[i]; }
  virtual Real partial_volume_truncated(unsigned int i) const { return vt[i]; }
  virtual Real partial_area_with_edge(unsigned int e) const { return d[e]; }
  virtual Real partial_volume_with_edge(unsigned int e) const { return d[e] * l[e] / 3.0; }
  virtual Real partial_area_with_edge_truncated(unsigned int e) const { return dt[e]; }
  virtual Real partial_volume_with_edge_truncated(unsigned int e) const { return dt[e] * l[e] / 3.0; }

  virtual void prepare_for_fvm();

  // edge length cached by prepare_for_fvm()
  Real fvm_edge_length(unsigned int e) const { return l[e]; }

private:
  FVM_Node * _fvm_node[4];
  Real d[6];
  Real dt[6];
  Real l[6];
  Real v[4];
  Real vt[4];
  Real vol;
  Real least_squares_vector_reconstruct_matrix[3][6];

  void prepare_for_vector_reconstruct();

  void clear_fvm()
  {
    for (unsigned int i = 0; i < 4; ++i) { _fvm_node[i] = NULL; v[i] = 0.0; vt[i] = 0.0; }
    for (unsigned int e = 0; e < 6; ++e) { d[e] = 0.0; dt[e] = 0.0; l[e] = 0.0; }
    vol = 0.0;
    for (unsigned int i = 0; i < 3; ++i)
      for (unsigned int e = 0; e < 6; ++e) least_squares_vector_reconstruct_matrix[i][e] = 0.0;
  }
};

#endif
