#ifndef __cell_tet4_h__
#define __cell_tet4_h__

#include "genius_common.h"
#include "elem.h"

// 4-node tetrahedron (libMesh numbering):
//   sides  0:(0,2,1)  1:(0,1,3)  2:(1,2,3)  3:(2,0,3)
//   edges  0:(0,1) 1:(1,2) 2:(0,2) 3:(0,3) 4:(1,3) 5:(2,3)
class Tet4 : public Elem
{
public:
  Tet4(Elem* p = NULL) : Elem(4, 4, p) {}
  Tet4(const unsigned int nn, const unsigned int ns, Elem* p) : Elem(nn, ns, p) {}

  virtual ElemType type() const { return TET4; }
  virtual unsigned int dim() const { return 3; }
  virtual unsigned int n_nodes() const { return 4; }
  virtual unsigned int n_sides() const { return 4; }
  virtual unsigned int n_vertices() const { return 4; }
  virtual unsigned int n_edges() const { return 6; }
  virtual unsigned int n_faces() const { return 4; }
  virtual unsigned int n_children() const { return 8; }
  virtual unsigned int n_sub_elem() const { return 1; }
  virtual bool infinite() const { return false; }
  virtual bool has_affine_map() const { return true; }
  virtual Order default_order() const { return FIRST; }

  virtual bool is_vertex(const unsigned int i) const { return i < 4; }
  virtual bool is_edge(const unsigned int) const { return false; }
  virtual bool is_face(const unsigned int) const { return false; }

  virtual bool is_node_on_side(const unsigned int n, const unsigned int s) const;
  virtual bool is_node_on_edge(const unsigned int n, const unsigned int e) const;
  virtual bool is_child_on_side(const unsigned int, const unsigned int) const { return false; }

  virtual void nodes_on_edge(const unsigned int e, std::vector<unsigned int> & nodes) const;
  virtual void nodes_on_edge(const unsigned int e, std::pair<unsigned int, unsigned int> & nodes) const;
  virtual void nodes_on_side(const unsigned int s, std::vector<unsigned int> & nodes) const;
  virtual Real edge_length(const unsigned int e) const;

  virtual unsigned int side_node(unsigned int s, unsigned int i) const { return side_nodes_map[s][i]; }
  virtual unsigned int key(const unsigned int s) const;

  virtual AutoPtr<DofObject> side(const unsigned int i) const;
  virtual AutoPtr<Elem> build_side(const unsigned int i, bool proxy = true) const;
  virtual AutoPtr<Elem> build_edge(const unsigned int i) const;

  virtual bool fvm_compatible_test() const { return true; }
  virtual void connectivity(const unsigned int sf, const IOPackage iop, std::vector<unsigned int>& conn) const;
  virtual void side_order(const IOPackage iop, std::vector<unsigned int>& order) const;

  virtual bool node_node_connect(const unsigned int i, const unsigned int j) const
  { return i < 4 && j < 4; }

  virtual bool contains_point(const Point& p) const;
  virtual Point nearest_point(const Point &p, Real * dist = 0) const;
  virtual Point outside_unit_normal(unsigned short int side_id) const;
  virtual Real volume() const;
  virtual bool is_edge_on_side(const unsigned int e, const unsigned int s) const
  {
    return this->is_node_on_side(edge_nodes_map[e][0], s) &&
           this->is_node_on_side(edge_nodes_map[e][1], s);
  }

  virtual unsigned int n_second_order_adjacent_vertices(const unsigned int) const { return 0; }
  virtual unsigned short int second_order_adjacent_vertex(const unsigned int, const unsigned int) const { return 0; }

  static const unsigned int side_nodes_map[4][3];
  static const unsigned int edge_nodes_map[6][2];
  // the two sides that share edge e, and for each the node of that side not on e
  static const unsigned int edge_sides_map[6][2];

protected:
#ifdef ENABLE_AMR
  virtual float embedding_matrix(const unsigned int, const unsigned int, const unsigned int) const { return 0.0f; }
#endif
};

#endif
