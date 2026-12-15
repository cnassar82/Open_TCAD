#include "cell_prism6.h"
#include "face_tri3.h"
#include "face_quad4.h"
#include "edge_edge2.h"
#include "side.h"
#include <cmath>

const unsigned int Prism6::side_nodes_map[5][4] =
{
  {0, 2, 1, 99}, // Side 0: front triangle (-z)
  {0, 1, 4, 3},  // Side 1: quad along tri edge 0 (0-1)
  {1, 2, 5, 4},  // Side 2: quad along tri edge 1 (1-2)
  {2, 0, 3, 5},  // Side 3: quad along tri edge 2 (2-0)
  {3, 4, 5, 99}  // Side 4: back triangle (+z)
};

const unsigned int Prism6::side_n_nodes[5] = { 3, 4, 4, 4, 3 };

const unsigned int Prism6::edge_nodes_map[9][2] =
{
  {0, 1}, {1, 2}, {2, 0},
  {0, 3}, {1, 4}, {2, 5},
  {3, 4}, {4, 5}, {5, 3}
};

const unsigned int Prism6::node_connect_graph[6][6] =
{
  {1, 1, 1, 1, 0, 0},
  {1, 1, 1, 0, 1, 0},
  {1, 1, 1, 0, 0, 1},
  {1, 0, 0, 1, 1, 1},
  {0, 1, 0, 1, 1, 1},
  {0, 0, 1, 1, 1, 1}
};

bool Prism6::is_node_on_side(const unsigned int n, const unsigned int s) const
{
  assert(s < 5);
  for (unsigned int i = 0; i < side_n_nodes[s]; ++i)
    if (side_nodes_map[s][i] == n) return true;
  return false;
}

bool Prism6::is_node_on_edge(const unsigned int n, const unsigned int e) const
{
  assert(e < 9);
  return (edge_nodes_map[e][0] == n || edge_nodes_map[e][1] == n);
}

void Prism6::nodes_on_edge(const unsigned int e, std::vector<unsigned int> & nodes) const
{
  assert(e < 9);
  nodes.resize(2);
  nodes[0] = edge_nodes_map[e][0];
  nodes[1] = edge_nodes_map[e][1];
}

void Prism6::nodes_on_edge(const unsigned int e, std::pair<unsigned int, unsigned int> & nodes) const
{
  assert(e < 9);
  nodes.first  = edge_nodes_map[e][0];
  nodes.second = edge_nodes_map[e][1];
}

void Prism6::nodes_on_side(const unsigned int s, std::vector<unsigned int> & nodes) const
{
  assert(s < 5);
  nodes.resize(side_n_nodes[s]);
  for (unsigned int i = 0; i < side_n_nodes[s]; ++i)
    nodes[i] = side_nodes_map[s][i];
}

Real Prism6::edge_length(const unsigned int e) const
{
  assert(e < 9);
  return (this->point(edge_nodes_map[e][0]) - this->point(edge_nodes_map[e][1])).size();
}

unsigned int Prism6::key(const unsigned int s) const
{
  assert(s < 5);
  if (side_n_nodes[s] == 3)
    return this->compute_key(this->node(side_nodes_map[s][0]),
                             this->node(side_nodes_map[s][1]),
                             this->node(side_nodes_map[s][2]));
  return this->compute_key(this->node(side_nodes_map[s][0]),
                           this->node(side_nodes_map[s][1]),
                           this->node(side_nodes_map[s][2]),
                           this->node(side_nodes_map[s][3]));
}

AutoPtr<DofObject> Prism6::side(const unsigned int i) const
{
  assert(i < 5);
  if (side_n_nodes[i] == 3)
  {
    Elem* face = new Tri3;
    for (unsigned int n = 0; n < 3; ++n)
      face->set_node(n) = this->get_node(side_nodes_map[i][n]);
    return AutoPtr<DofObject>(face);
  }
  Elem* face = new Quad4;
  for (unsigned int n = 0; n < 4; ++n)
    face->set_node(n) = this->get_node(side_nodes_map[i][n]);
  return AutoPtr<DofObject>(face);
}

AutoPtr<Elem> Prism6::build_side(const unsigned int i, bool proxy) const
{
  assert(i < 5);
  if (proxy)
  {
    if (side_n_nodes[i] == 3)
      return AutoPtr<Elem>(new Side<Tri3, Prism6>(this, i));
    return AutoPtr<Elem>(new Side<Quad4, Prism6>(this, i));
  }
  if (side_n_nodes[i] == 3)
  {
    Tri3* face = new Tri3;
    for (unsigned int n = 0; n < 3; ++n)
      face->set_node(n) = this->get_node(side_nodes_map[i][n]);
    face->subdomain_id() = this->subdomain_id();
    return AutoPtr<Elem>(face);
  }
  Quad4* face = new Quad4;
  for (unsigned int n = 0; n < 4; ++n)
    face->set_node(n) = this->get_node(side_nodes_map[i][n]);
  face->subdomain_id() = this->subdomain_id();
  return AutoPtr<Elem>(face);
}

AutoPtr<Elem> Prism6::build_edge(const unsigned int i) const
{
  assert(i < 9);
  return AutoPtr<Elem>(new SideEdge<Edge2, Prism6>(this, i));
}

void Prism6::connectivity(const unsigned int sf, const IOPackage iop, std::vector<unsigned int>& conn) const
{
  assert(sf < this->n_sub_elem());
  conn.resize(6);
  for (unsigned int i = 0; i < 6; ++i)
    conn[i] = this->node(i);
  if (iop == VTK)
  {
    // VTK_WEDGE uses opposite winding on bottom/top triangles relative to libMesh PRISM6
    conn[0] = this->node(0);
    conn[1] = this->node(2);
    conn[2] = this->node(1);
    conn[3] = this->node(3);
    conn[4] = this->node(5);
    conn[5] = this->node(4);
  }
}

void Prism6::side_order(const IOPackage, std::vector<unsigned int>& order) const
{
  order.resize(5);
  for (unsigned int i = 0; i < 5; ++i) order[i] = i;
}

Point Prism6::outside_unit_normal(unsigned short int side_id) const
{
  assert(side_id < 5);
  Point p0 = this->point(side_nodes_map[side_id][0]);
  Point p1 = this->point(side_nodes_map[side_id][1]);
  Point p2 = this->point(side_nodes_map[side_id][2]);
  Point n = (p1 - p0).cross(p2 - p0);
  Real sz = n.size();
  if (sz > 0) n /= sz;
  Point c = this->centroid();
  Point fc = (side_n_nodes[side_id] == 3)
             ? (p0 + p1 + p2) / 3.0
             : (p0 + p1 + p2 + this->point(side_nodes_map[side_id][3])) / 4.0;
  if (n.dot(fc - c) < 0) n = -n;
  return n;
}

Real Prism6::volume() const
{
  // Exact volume as sum of 3 tetrahedra: (0,1,2,3), (1,2,3,4), (2,3,4,5)
  auto tet_vol = [](const Point& a, const Point& b, const Point& c, const Point& d) -> Real {
    return std::fabs((b - a).cross(c - a).dot(d - a)) / 6.0;
  };
  const Point& p0 = this->point(0);
  const Point& p1 = this->point(1);
  const Point& p2 = this->point(2);
  const Point& p3 = this->point(3);
  const Point& p4 = this->point(4);
  const Point& p5 = this->point(5);
  return tet_vol(p0, p1, p2, p3) + tet_vol(p1, p2, p3, p4) + tet_vol(p2, p3, p4, p5);
}

bool Prism6::contains_point(const Point& p) const
{
  const Real eps = 1e-10;
  for (unsigned short int s = 0; s < 5; ++s)
  {
    Point n = this->outside_unit_normal(s);
    Point p0 = this->point(side_nodes_map[s][0]);
    if (n.dot(p - p0) > eps) return false;
  }
  return true;
}

Point Prism6::nearest_point(const Point &p, Real * dist) const
{
  if (this->contains_point(p))
  {
    if (dist) *dist = 0.0;
    return p;
  }
  Real best_d = 1e300;
  Point best_p = this->point(0);
  for (unsigned int s = 0; s < 5; ++s)
  {
    AutoPtr<Elem> face = this->build_side(s, false);
    Real d = 0.0;
    Point q = face->nearest_point(p, &d);
    if (d < best_d) { best_d = d; best_p = q; }
  }
  if (dist) *dist = best_d;
  return best_p;
}
