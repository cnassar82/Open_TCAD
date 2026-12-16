#include "cell_tet4.h"
#include "face_tri3.h"
#include "edge_edge2.h"
#include "side.h"
#include <cmath>

const unsigned int Tet4::side_nodes_map[4][3] =
{
  {0, 2, 1},  // Side 0
  {0, 1, 3},  // Side 1
  {1, 2, 3},  // Side 2
  {2, 0, 3}   // Side 3
};

const unsigned int Tet4::edge_nodes_map[6][2] =
{
  {0, 1}, {1, 2}, {0, 2}, {0, 3}, {1, 3}, {2, 3}
};

// sides containing both nodes of each edge
const unsigned int Tet4::edge_sides_map[6][2] =
{
  {0, 1},  // edge (0,1)
  {0, 2},  // edge (1,2)
  {0, 3},  // edge (0,2)
  {1, 3},  // edge (0,3)
  {1, 2},  // edge (1,3)
  {2, 3}   // edge (2,3)
};

bool Tet4::is_node_on_side(const unsigned int n, const unsigned int s) const
{
  assert(s < 4);
  for (unsigned int i = 0; i < 3; ++i)
    if (side_nodes_map[s][i] == n) return true;
  return false;
}

bool Tet4::is_node_on_edge(const unsigned int n, const unsigned int e) const
{
  assert(e < 6);
  return (edge_nodes_map[e][0] == n || edge_nodes_map[e][1] == n);
}

void Tet4::nodes_on_edge(const unsigned int e, std::vector<unsigned int> & nodes) const
{
  assert(e < 6);
  nodes.resize(2);
  nodes[0] = edge_nodes_map[e][0];
  nodes[1] = edge_nodes_map[e][1];
}

void Tet4::nodes_on_edge(const unsigned int e, std::pair<unsigned int, unsigned int> & nodes) const
{
  assert(e < 6);
  nodes.first  = edge_nodes_map[e][0];
  nodes.second = edge_nodes_map[e][1];
}

void Tet4::nodes_on_side(const unsigned int s, std::vector<unsigned int> & nodes) const
{
  assert(s < 4);
  nodes.resize(3);
  for (unsigned int i = 0; i < 3; ++i)
    nodes[i] = side_nodes_map[s][i];
}

Real Tet4::edge_length(const unsigned int e) const
{
  assert(e < 6);
  return (this->point(edge_nodes_map[e][0]) - this->point(edge_nodes_map[e][1])).size();
}

unsigned int Tet4::key(const unsigned int s) const
{
  assert(s < 4);
  return this->compute_key(this->node(side_nodes_map[s][0]),
                           this->node(side_nodes_map[s][1]),
                           this->node(side_nodes_map[s][2]));
}

AutoPtr<DofObject> Tet4::side(const unsigned int i) const
{
  assert(i < 4);
  Elem* face = new Tri3;
  for (unsigned int n = 0; n < 3; ++n)
    face->set_node(n) = this->get_node(side_nodes_map[i][n]);
  return AutoPtr<DofObject>(face);
}

AutoPtr<Elem> Tet4::build_side(const unsigned int i, bool proxy) const
{
  assert(i < 4);
  if (proxy)
    return AutoPtr<Elem>(new Side<Tri3, Tet4>(this, i));
  Tri3* face = new Tri3;
  for (unsigned int n = 0; n < 3; ++n)
    face->set_node(n) = this->get_node(side_nodes_map[i][n]);
  face->subdomain_id() = this->subdomain_id();
  return AutoPtr<Elem>(face);
}

AutoPtr<Elem> Tet4::build_edge(const unsigned int i) const
{
  assert(i < 6);
  return AutoPtr<Elem>(new SideEdge<Edge2, Tet4>(this, i));
}

void Tet4::connectivity(const unsigned int sf, const IOPackage iop, std::vector<unsigned int>& conn) const
{
  assert(sf < this->n_sub_elem());
  if (iop == TECPLOT)
  {
    // 1-based degenerate FEBRICK: 0 1 2 2 3 3 3 3
    conn.resize(8);
    conn[0] = this->node(0) + 1;
    conn[1] = this->node(1) + 1;
    conn[2] = conn[3] = this->node(2) + 1;
    conn[4] = conn[5] = conn[6] = conn[7] = this->node(3) + 1;
    return;
  }
  // VTK_TETRA, CGNS TETRA_4 and TIF3D use the same node order as libMesh TET4
  conn.resize(4);
  for (unsigned int i = 0; i < 4; ++i)
    conn[i] = this->node(i);
}

void Tet4::side_order(const IOPackage, std::vector<unsigned int>& order) const
{
  order.resize(4);
  for (unsigned int i = 0; i < 4; ++i) order[i] = i;
}

Point Tet4::outside_unit_normal(unsigned short int side_id) const
{
  assert(side_id < 4);
  const Point& p0 = this->point(side_nodes_map[side_id][0]);
  const Point& p1 = this->point(side_nodes_map[side_id][1]);
  const Point& p2 = this->point(side_nodes_map[side_id][2]);
  Point n = (p1 - p0).cross(p2 - p0);
  Real sz = n.size();
  if (sz > 0) n /= sz;
  // orient away from the opposite vertex
  unsigned int opp = 6 - side_nodes_map[side_id][0] - side_nodes_map[side_id][1] - side_nodes_map[side_id][2];
  if (n.dot(this->point(opp) - p0) > 0) n = -n;
  return n;
}

Real Tet4::volume() const
{
  const Point& a = this->point(0);
  const Point& b = this->point(1);
  const Point& c = this->point(2);
  const Point& d = this->point(3);
  return std::fabs((b - a).cross(c - a).dot(d - a)) / 6.0;
}

bool Tet4::contains_point(const Point& p) const
{
  const Real eps = 1e-10 * this->hmax();
  for (unsigned short int s = 0; s < 4; ++s)
  {
    Point n = this->outside_unit_normal(s);
    if (n.dot(p - this->point(side_nodes_map[s][0])) > eps) return false;
  }
  return true;
}

Point Tet4::nearest_point(const Point &p, Real * dist) const
{
  if (this->contains_point(p))
  {
    if (dist) *dist = 0.0;
    return p;
  }
  Real best_d = 1e300;
  Point best_p = this->point(0);
  for (unsigned int s = 0; s < 4; ++s)
  {
    AutoPtr<Elem> face = this->build_side(s, false);
    Real d = 0.0;
    Point q = face->nearest_point(p, &d);
    if (d < best_d) { best_d = d; best_p = q; }
  }
  if (dist) *dist = best_d;
  return best_p;
}
