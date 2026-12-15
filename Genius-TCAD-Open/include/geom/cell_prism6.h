#ifndef __cell_prism6_h__
#define __cell_prism6_h__

#include "genius_common.h"
#include "elem.h"

class Prism6 : public Elem
{
public:
  Prism6(Elem* p = NULL) : Elem(6, 5, p) {}
  Prism6(const unsigned int nn, const unsigned int ns, Elem* p) : Elem(nn, ns, p) {}

  virtual ElemType type() const { return PRISM6; }
  virtual unsigned int dim() const { return 3; }
  virtual unsigned int n_nodes() const { return 6; }
  virtual unsigned int n_sides() const { return 5; }
  virtual unsigned int n_vertices() const { return 6; }
  virtual unsigned int n_edges() const { return 9; }
  virtual unsigned int n_faces() const { return 5; }
  virtual unsigned int n_children() const { return 8; }
  virtual unsigned int n_sub_elem() const { return 1; }
  virtual bool infinite() const { return false; }
  virtual bool has_affine_map() const { return true; }
  virtual Order default_order() const { return FIRST; }

  virtual bool is_vertex(const unsigned int i) const { return i < 6; }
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
  { return node_connect_graph[i][j]; }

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

  static const unsigned int side_nodes_map[5][4];
  static const unsigned int side_n_nodes[5];
  static const unsigned int edge_nodes_map[9][2];
  static const unsigned int node_connect_graph[6][6];

protected:
#ifdef ENABLE_AMR
  virtual float embedding_matrix(const unsigned int, const unsigned int, const unsigned int) const { return 0.0f; }
#endif
};

#endif
