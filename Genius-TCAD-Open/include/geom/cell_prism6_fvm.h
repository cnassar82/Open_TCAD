#ifndef __cell_prism6_fvm_h__
#define __cell_prism6_fvm_h__

#include "genius_common.h"
#include "cell_prism6.h"

class Prism6_FVM : public Prism6
{
public:
  Prism6_FVM(Elem* p = NULL) : Prism6(p)
  {
    for (unsigned int i = 0; i < 6; ++i) _fvm_node[i] = NULL;
  }

  Prism6_FVM(const unsigned int nn, const unsigned int ns, Elem* p) : Prism6(nn, ns, p)
  {
    for (unsigned int i = 0; i < 6; ++i) _fvm_node[i] = NULL;
  }

  virtual ElemType type() const { return PRISM6_FVM; }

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
  // d*l/3 over the 9 edges is the prism's volume, and half of it per end node is that node's volume (d*l/2, the 2D
  // weight, summed to 1.5 volumes)
  virtual Real partial_volume_with_edge(unsigned int e) const { return d[e] * l[e] / 3.0; }
  virtual Real partial_area_with_edge_truncated(unsigned int e) const { return dt[e]; }
  virtual Real partial_volume_with_edge_truncated(unsigned int e) const { return dt[e] * l[e] / 3.0; }

  virtual void prepare_for_fvm();

private:
  FVM_Node * _fvm_node[6];
  Real d[9];
  Real dt[9];
  Real l[9];
  Real v[6];
  Real vt[6];
  Real vol;
  Real least_squares_vector_reconstruct_matrix[3][9];

  void prepare_for_vector_reconstruct();
};

#endif
