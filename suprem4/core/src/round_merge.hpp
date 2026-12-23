// Points the mesher added that do not survive the rounding to SUPREM's float cm grid.
//
// Next to a locked edge Mmg uses that edge's own length, whatever hmin says: at a 0.005 A edge
// (one float step at x = 6.5 um, left by an etch) it adds points 0.005 A apart, which rounding
// puts on one spot or in line.  Three such triangles made run_mmg() drop the whole refined mesh.
// The points are redundant: each is merged into the nearest neighbour that spoils no triangle
// around it.  Points of the boundaries and interfaces (pid >= 0) never move.
//
// tests/round_merge.cpp checks it without Mmg.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <iterator>
#include <vector>

namespace suprem_core {

// P points, pid (< 0: added by the mesher, inside a region), T counter-clockwise triangles, R their
// regions, req locked triangles.  positive(a, b, c): the triangle is counter-clockwise on the float
// grid.  merged: number of points removed.  Returns the number of triangles that stay non-positive.
template <class Pt, class Positive>
int merge_rounded_points(std::vector<Pt> &P, std::vector<int> &pid, std::vector<std::array<int, 3>> &T, std::vector<int> &R,
                         std::vector<char> &req, Positive positive, int &merged)
{
    merged = 0;
    auto bad = [&](int t) { return !positive(P[T[t][0]], P[T[t][1]], P[T[t][2]]); };
    std::vector<int> todo;
    for (int t = 0; t < (int)T.size(); ++t)
        if (bad(t)) todo.push_back(t);
    if (todo.empty()) return 0;
    std::vector<std::vector<int>> star(P.size());
    for (int t = 0; t < (int)T.size(); ++t)
        for (int v : T[t]) star[v].push_back(t);
    std::vector<char> gone(T.size(), 0);
    auto has = [&](int t, int v) { return T[t][0] == v || T[t][1] == v || T[t][2] == v; };
    auto dist = [&](int a, int b) { return std::hypot(P[a].x - P[b].x, P[a].y - P[b].y); };
    auto ring_of = [&](int p) {   // the points around p, sorted
        std::vector<int> ring;
        for (int t : star[p])
            for (int v : T[t])
                if (v != p) ring.push_back(v);
        std::sort(ring.begin(), ring.end());
        ring.erase(std::unique(ring.begin(), ring.end()), ring.end());
        return ring;
    };
    auto merge = [&](int p) {
        for (int t : star[p])
            if (req[t] || R[t] != R[star[p][0]]) return false;
        const std::vector<int> around = ring_of(p);
        std::vector<int> ring = around;
        std::sort(ring.begin(), ring.end(), [&](int a, int b) { return dist(p, a) < dist(p, b); });
        for (int q : ring) {
            // the two points share two triangles and no other neighbour: the merge keeps the topology
            const std::vector<int> other = ring_of(q);
            std::vector<int> common;
            std::set_intersection(around.begin(), around.end(), other.begin(), other.end(), std::back_inserter(common));
            if (common.size() != 2) continue;
            // no good triangle turns bad; one that is bad already may wait for the next merge
            // (points on one spot block each other otherwise)
            bool ok = true;
            for (int t : star[p]) {
                if (has(t, q) || bad(t)) continue;
                auto v = T[t];
                for (int &x : v)
                    if (x == p) x = q;
                if (!positive(P[v[0]], P[v[1]], P[v[2]])) { ok = false; break; }
            }
            if (!ok) continue;
            for (int t : star[p]) {
                if (has(t, q)) {
                    gone[t] = 1;
                    for (int v : T[t])
                        if (v != p) star[v].erase(std::find(star[v].begin(), star[v].end(), t));
                } else {
                    for (int &x : T[t])
                        if (x == p) x = q;
                    star[q].push_back(t);
                }
            }
            star[p].clear();
            return true;
        }
        return false;
    };
    for (bool again = true; again;) {   // a merge may free a neighbour that was stuck before it
        again = false;
        for (int t : todo) {
            if (gone[t] || !bad(t)) continue;
            const auto tri = T[t];
            for (int v : tri)
                if (pid[v] < 0 && merge(v)) { ++merged; again = true; break; }
        }
    }
    int left = 0;
    for (int t : todo) left += !gone[t] && bad(t);
    if (!merged) return left;
    // drop the merged points and their triangles
    std::vector<int> id(P.size(), -1);
    size_t nt = 0, np = 0;
    for (size_t t = 0; t < T.size(); ++t) {
        if (gone[t]) continue;
        T[nt] = T[t]; R[nt] = R[t]; req[nt] = req[t];
        for (int v : T[nt]) id[v] = 0;
        ++nt;
    }
    T.resize(nt); R.resize(nt); req.resize(nt);
    for (size_t p = 0; p < P.size(); ++p) {
        if (id[p] < 0) continue;
        P[np] = P[p]; pid[np] = pid[p];
        id[p] = (int)np++;
    }
    P.resize(np); pid.resize(np);
    for (auto &v : T)
        for (int &x : v) x = id[x];
    return left;
}

}  // namespace suprem_core
