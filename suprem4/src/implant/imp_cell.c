/* imp_cell.c - the implant averaged over the control volume of every node (2026-12-23).
 *
 * The as-implanted profile is analytic.  Setting every node to the profile's value at the node keeps
 * the dose only on a mesh that resolves the profile: on elements taller than the straggle it was
 * wrong by 0.4 - 6 times (shallow implants after the automatic regrid of a wafer with widely spaced
 * lines).  A node now takes the mean of the profile over its control volume,
 *
 *     c_i = (1 / V_i) int_{V_i} f dA ,   V_i = sum of the triangles' earea[] at the node,
 *
 * so that sum c_i V_i, the dose as the diffusion solver counts it, is the integral of the profile
 * over the material on every mesh.
 *
 * In the beam frame (y along the beam, u across it) the profile is a sum over the beam columns
 *
 *     f(u, y) = sum_k  D_k / A  P(y - m_k u - K_k)  L_k(u) ,
 *
 * P the depth profile with area A, K_k the column's equivalent-depth offset in the layer (pearson.c),
 * m_k the slope of its surface and L_k the lateral error functions of its two edges.  Along the beam
 * the integral over a control volume is exact: differences of the cumulative profile (imp_qeqv.c) at
 * the ends of the chord.  Across the beam it is a two-point Gauss rule on panels between the
 * vertices of the control volume, no wider than a lateral straggle and no further along the profile
 * than a vertical one.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "material.h"
#include "implant.h"

/* the depth profile of one component in one material, with what the integration needs of it */
struct depth_profile {
    struct imp_info *d;
    struct cum *c;		/* its integral from the surface to maxz */
    double *neg;		/* its integral from -k PRS_DX to 0: material beside a column and
				 * above the column's entry point */
    int nneg;
    double sig;			/* half the depth between 16 % and 84 % of the dose, um */
    double deep;		/* depth below which 1e-5 of the dose is left, um */
};

struct strip_layer {
    double lo, hi;		/* the part of the beam line served by this layer: s = y - m u, cm */
    double k;			/* depth in the profile = s - k */
    struct depth_profile *p;
};

/* neighbouring columns that give the same profile are one strip */
struct strip {
    double u0, u1, m, dose;
    int n;
    struct strip_layer l[SURF_MAXL];
};

#define MAXPROF (3 * MAXMAT)
#define TAIL 8.0		/* lateral reach of a column, straggles */

/************************************************************************
 *	control volumes							*
 ************************************************************************/

/* The three control volumes of a triangle as convex polygons with the areas of tri_geom / chp_fix
 * (dbase/geometry.c): Voronoi quadrilaterals around the circumcentre; in an obtuse triangle the two
 * acute corners cut off from the midpoint of the side they share with the obtuse one, with the
 * stored area; thirds around the centroid with p1 mass lumping. */
static void cell_polygons(double p[3][2], float *area, double poly[3][5][2], int n[3])
{
    int i, j, k, q, obtuse = -1;
    double s, dot[3], mid[3][2], ctr[2];		/* mid[i]: of the side opposite to i */

    s = 0.5 * fabs((p[1][0]-p[0][0])*(p[2][1]-p[0][1]) - (p[1][1]-p[0][1])*(p[2][0]-p[0][0]));
    for (i = 0; i < 3; i++) {
	j = (i+1)%3; k = (i+2)%3;
	dot[i] = (p[j][0]-p[i][0])*(p[k][0]-p[i][0]) + (p[j][1]-p[i][1])*(p[k][1]-p[i][1]);
	if (dot[i] < 0) obtuse = i;
	for (q = 0; q < 2; q++) mid[i][q] = 0.5 * (p[j][q] + p[k][q]);
    }
    for (q = 0; q < 2; q++) ctr[q] = (p[0][q] + p[1][q] + p[2][q]) / 3.0;

    if (fabs(area[0] - s/3) < 1e-5*s && fabs(area[1] - s/3) < 1e-5*s && fabs(area[2] - s/3) < 1e-5*s)
	obtuse = -1;					/* thirds (an equilateral triangle: the same) */
    else if (obtuse < 0) {				/* circumcentre: weights sin 2A */
	double w[3], t = 0;
	for (i = 0; i < 3; i++) {
	    j = (i+1)%3; k = (i+2)%3;
	    w[i] = dot[i] * ((p[j][0]-p[k][0])*(p[j][0]-p[k][0]) + (p[j][1]-p[k][1])*(p[j][1]-p[k][1]));
	    t += w[i];
	}
	if (t > 0.0)
	    for (q = 0; q < 2; q++) ctr[q] = (w[0]*p[0][q] + w[1]*p[1][q] + w[2]*p[2][q]) / t;
    }

    if (obtuse < 0) {
	for (i = 0; i < 3; i++) {
	    j = (i+1)%3; k = (i+2)%3;
	    for (q = 0; q < 2; q++) {
		poly[i][0][q] = p[i][q];
		poly[i][1][q] = mid[k][q];
		poly[i][2][q] = ctr[q];
		poly[i][3][q] = mid[j][q];
	    }
	    n[i] = 4;
	}
	return;
    }
    i = obtuse; j = (i+1)%3; k = (i+2)%3;
    {
	/* corner at j: j, the middle of i-j, the point at the fraction t of j-k; area s t / 2 */
	double tj = fmin(1.0, fmax(0.0, 2.0 * area[j] / s)), tk = fmin(1.0, fmax(0.0, 2.0 * area[k] / s));
	double fj, fk;
	if (tj + tk > 1.0) { double t = tj + tk; tj /= t; tk /= t; }
	for (q = 0; q < 2; q++) {
	    fj = p[j][q] + tj * (p[k][q] - p[j][q]);
	    fk = p[k][q] + tk * (p[j][q] - p[k][q]);
	    poly[j][0][q] = p[j][q]; poly[j][1][q] = fj;        poly[j][2][q] = mid[k][q];
	    poly[k][0][q] = p[k][q]; poly[k][1][q] = mid[j][q]; poly[k][2][q] = fk;
	    poly[i][0][q] = p[i][q]; poly[i][1][q] = mid[k][q]; poly[i][2][q] = fj;
	    poly[i][3][q] = fk;      poly[i][4][q] = mid[j][q];
	}
	n[j] = n[k] = 3; n[i] = 5;
    }
}

/* the part of the line u = const inside a convex polygon */
static int chord(double poly[5][2], int n, double u, double *lo, double *hi)
{
    int i, found = 0;
    *lo = 1e30; *hi = -1e30;
    for (i = 0; i < n; i++) {
	double *a = poly[i], *b = poly[(i+1)%n], y;
	if (a[0] == b[0] || u < fmin(a[0], b[0]) || u > fmax(a[0], b[0])) continue;
	y = a[1] + (u - a[0]) / (b[0] - a[0]) * (b[1] - a[1]);
	if (y < *lo) *lo = y;
	if (y > *hi) *hi = y;
	found = 1;
    }
    return found && *hi > *lo;
}

/************************************************************************
 *	depth profiles							*
 ************************************************************************/

/* resolution in silicon, over the components of one implant (imp_cell_resolution) */
static double res_dose, res_h2, res_h, res_sig;

static struct depth_profile Prof[MAXPROF];
static int nprof;

static double quantile(struct cum *c, double maxz, double f)
{
    double want = f * c->q[c->n];
    int lo = 0, hi = c->n;
    while (hi - lo > 1) { int k = (lo + hi) / 2; if (c->q[k] <= want) lo = k; else hi = k; }
    return (hi == c->n) ? maxz : hi * PRS_DX;
}

static struct depth_profile *profile_of(struct imp_info *d)
{
    struct depth_profile *p;
    double v, v0;
    int i, all = 0;

    for (i = 0; i < nprof; i++)
	if (!memcmp(Prof[i].d->vert, d->vert, sizeof d->vert) && Prof[i].d->maxz == d->maxz &&
	    Prof[i].d->lat[LATSIG] == d->lat[LATSIG]) return &Prof[i];
    if (nprof == MAXPROF) panic("implant: too many depth profiles");
    p = &Prof[nprof++];
    p->d = d;
    p->c = imp_cum(d, PRS_DX);
    p->sig = fmax(PRS_DX, 0.5 * (quantile(p->c, d->maxz, 0.8413) - quantile(p->c, d->maxz, 0.1587)));
    p->deep = quantile(p->c, d->maxz, 1.0 - 1e-5);
    p->neg = NULL; p->nneg = 0;
    /* above the entry point the profile falls off upwards; stop where it is gone, or rises again
     * (a Pearson shape beyond its valid range) */
    v0 = imp_vert(0.0, d);
    for (i = 0; ; i++) {
	if (i >= all) {
	    p->neg = realloc(p->neg, sizeof(double) * (all = 2 * all + 64));
	    if (!p->neg) panic("implant: out of memory");
	}
	if (i == 0) { p->neg[0] = 0; p->nneg = 1; continue; }
	v = imp_vert(-i * PRS_DX, d);
	if (!(v < 1e-14 ? v > 0 : v <= v0 * (1 + 1e-9)) || i * PRS_DX > d->maxz) break;
	p->neg[i] = p->neg[i-1] + 0.5 * (v + v0) * PRS_DX;
	p->nneg = i + 1;
	v0 = v;
	if (v < 1e-14) break;
    }
    return p;
}

/* integral of the profile from 0 to depth x (um), negative above the entry point */
static double depth_integral(struct depth_profile *p, double x)
{
    int k;
    if (x >= 0) return imp_cum_at(p->c, x, PRS_DX, p->d->maxz);
    x = -x / PRS_DX;
    if (x >= p->nneg - 1) return -p->neg[p->nneg - 1];
    k = (int) x;
    return -(p->neg[k] + (x - k) * (p->neg[k+1] - p->neg[k]));
}

/************************************************************************
 *	strips								*
 ************************************************************************/

/* The columns as strips of one material.  A flat surface gives hundreds of columns (one per mesh
 * segment) with the same profile; joined, only the ends of the strip cost error functions. */
static int make_strips(struct beam_col *col, int ncol, int mat, struct imp_info *Idat, double reach, struct strip *st)
{
    int c, r, n = 0;

    for (c = 0; c < ncol; c++) {
	struct strip *s = &st[n], *o;
	struct surf_info *sf = col[c].s;
	double shift = col[c].m * col[c].uc;
	s->n = 0;
	for (r = 0; r < sf->nmat; r++) {
	    struct strip_layer *l = &s->l[s->n];
	    if (!col[c].live[r] || mat_reg(sf->mat[r]) != mat) continue;
	    /* a node takes the layer of its own material that is nearest along the beam */
	    l->lo = -1e30; l->hi = 1e30;
	    if (s->n > 0) {
		double cut = 0.5 * (l[-1].hi + sf->top[r]) - shift;	/* l[-1].hi: that layer's bottom */
		l[-1].hi = cut; l->lo = cut;
	    }
	    l->hi = sf->bot[r];
	    l->k = col[c].bias[r] - shift;
	    l->p = profile_of(&Idat[sf->mat[r]]);
	    s->n++;
	}
	if (s->n == 0) continue;		/* the material is not in this column */
	s->l[s->n - 1].hi = 1e30;
	s->u0 = col[c].u0; s->u1 = col[c].u1; s->m = col[c].m; s->dose = col[c].dose;

	if (n > 0) {				/* the same as the strip before? */
	    double a, b, tol = 2e-10;		/* cm: 0.02 A, the rounding of the coordinates */
	    o = &st[n-1];
	    a = o->u0 - reach; b = s->u1 + reach;
	    if (o->n == s->n && fabs(o->u1 - s->u0) < 1e-12 && fabs(s->dose - o->dose) < 1e-4 * o->dose) {
		for (r = 0; r < s->n; r++) {
		    if (o->l[r].p != s->l[r].p) break;
		    if (fabs(o->l[r].k + o->m * a - s->l[r].k - s->m * a) > tol ||
			fabs(o->l[r].k + o->m * b - s->l[r].k - s->m * b) > tol) break;
		    if (r > 0 && (fabs(o->l[r].lo + o->m * a - s->l[r].lo - s->m * a) > tol ||
				  fabs(o->l[r].lo + o->m * b - s->l[r].lo - s->m * b) > tol)) break;
		}
		if (r == s->n) {
		    o->dose += (s->dose - o->dose) * (s->u1 - s->u0) / (s->u1 - o->u0);
		    o->u1 = s->u1;
		    continue;
		}
	    }
	}
	n++;
    }
    return n;
}

/* Share of a line source between two edges that arrives at a place, Gaussian lateral spread: a > b
 * the distances from the left and the right edge in sqrt(2) straggles, ea = erfc|a|, eb = erfc|b|. */
static double lateral(double a, double b, double ea, double eb)
{
    if (b >= 0) return 0.5 * (eb - ea);
    if (a <= 0) return 0.5 * (ea - eb);
    return 1.0 - 0.5 * (ea + eb);
}

/************************************************************************
 *	integration							*
 ************************************************************************/

/* the profile of one strip over the beam-line piece y0..y1 at u, without the lateral factor; the
 * value is concentration x length */
static double along_beam(struct strip *s, double u, double y0, double y1)
{
    int r;
    double v = 0;
    for (r = 0; r < s->n; r++) {
	struct strip_layer *l = &s->l[r];
	double a = fmax(y0 - s->m * u, l->lo), b = fmin(y1 - s->m * u, l->hi), q;
	if (b <= a) continue;
	q = depth_integral(l->p, (b - l->k) * 1e4) - depth_integral(l->p, (a - l->k) * 1e4);
	if (q > 0) v += s->dose / l->p->d->area * q * 1e-4;
    }
    return v;
}

static int cmp_double(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x < y) ? -1 : (x > y);
}

/* Integral of the strips' profile over the three control volumes of a triangle; reach: the largest
 * lateral reach of a strip, cm. */
static void cell_integral(double poly[3][5][2], int n[3], struct strip *st, int nst, double reach, double *gain)
{
    static const double gp[2] = { 0.21132486540518712, 0.78867513459481288 };
    double cut[13], umin = 1e30, umax = -1e30, ymin = 1e30;
    int i, j, k, g, r, nc = 0, first, last, across;

    for (i = 0; i < 3; i++)
	for (j = 0; j < n[i]; j++) {
	    double u = poly[i][j][0], y = poly[i][j][1];
	    umin = fmin(umin, u); umax = fmax(umax, u);
	    ymin = fmin(ymin, y);
	    for (k = 0; k < nc && cut[k] != u; k++) ;
	    if (k == nc) cut[nc++] = u;
	}
    qsort(cut, nc, sizeof(double), cmp_double);

    /* the strips within reach (they are ordered in u) */
    { int lo = 0, hi = nst; while (lo < hi) { int m = (lo+hi)/2; if (st[m].u1 < umin - reach) lo = m+1; else hi = m; } first = lo; }
    for (last = first; last < nst && st[last].u0 <= umax + reach; last++) ;
    if (first == last) return;

    /* inside one wide strip nothing changes across the beam */
    across = !(last == first + 1 && st[first].u0 <= umin - reach && st[first].u1 >= umax + reach);

    for (k = 0; k + 1 < nc; k++) {
	double u0 = cut[k], u1 = cut[k+1], w = u1 - u0, need = 0, c0[3][2], c1[3][2];
	int in[3], npan, q;
	if (!(w > 0)) continue;
	for (i = 0; i < 3; i++)
	    in[i] = chord(poly[i], n[i], u0 + 1e-9 * w, &c0[i][0], &c0[i][1]) |
		    chord(poly[i], n[i], u1 - 1e-9 * w, &c1[i][0], &c1[i][1]);
	if (!in[0] && !in[1] && !in[2]) continue;

	/* panels: how far do the chord ends move along the profile, how wide is the segment */
	for (g = first; g < last; g++)
	    for (r = 0; r < st[g].n; r++) {
		struct depth_profile *p = st[g].l[r].p;
		double off = st[g].l[r].k, m = st[g].m, d = 1e30;
		d = fmin(ymin - m * u0, ymin - m * u1) - off;		/* shallowest depth, cm */
		if (d * 1e4 > p->deep || (d * 1e4 > p->d->maxz)) continue;
		if (across) need = fmax(need, w * 1e4 / p->d->lat[LATSIG]);
		for (i = 0; i < 3; i++) {
		    if (!in[i] || c0[i][1] < c0[i][0] || c1[i][1] < c1[i][0]) continue;
		    for (j = 0; j < 2; j++)
			need = fmax(need, fabs(c1[i][j] - c0[i][j] - m * w) * 1e4 / p->sig);
		}
	    }
	npan = need > 1 ? (int) ceil(fmin(need, 4000.0)) : 1;

	for (q = 0; q < npan; q++)
	    for (j = 0; j < 2; j++) {
		double u = u0 + w * (q + gp[j]) / npan, wt = 0.5 * w / npan, y[3][2];
		int hit[3];
		double edge = 1e300, esig = 0, eerf = 0;	/* the last error function: neighbours share edges */
		for (i = 0; i < 3; i++) hit[i] = in[i] && chord(poly[i], n[i], u, &y[i][0], &y[i][1]);
		for (g = first; g < last; g++) {
		    double lat = 1.0;
		    if (across) {
			/* one material: its layers share the lateral straggle */
			double lsig = st[g].l[0].p->d->lat[LATSIG] * 1e-4;
			double a, b, ea, eb;
			if (u < st[g].u0 - TAIL * lsig || u > st[g].u1 + TAIL * lsig) continue;
			a = (u - st[g].u0) / (sqrt(2.0) * lsig);
			b = (u - st[g].u1) / (sqrt(2.0) * lsig);
			ea = (edge == st[g].u0 && esig == lsig) ? eerf : erfc(fabs(a));
			eb = erfc(fabs(b));
			edge = st[g].u1; esig = lsig; eerf = eb;
			lat = lateral(a, b, ea, eb);
			if (!(lat > 1e-17)) continue;
		    }
		    for (i = 0; i < 3; i++)
			if (hit[i]) gain[i] += wt * lat * along_beam(&st[g], u, y[i][0], y[i][1]);
		}
	    }
    }
}

static void resolution(double dose, double h, double sig)
{
    h *= 1e4;				/* um */
    res_dose += dose;
    res_h2 += dose * (h / sig) * (h / sig);
    res_h += dose * h;
    res_sig += dose * sig;
}

/* How well the silicon mesh resolves the implant: the dose-weighted rms height of the
 * elements along the beam in straggles; *h and *sig the mean height and straggle (um). */
double imp_cell_resolution(double *h, double *sig)
{
    *h = *sig = 0;
    if (!(res_dose > 0)) return 0;
    *h = res_h / res_dose; *sig = res_sig / res_dose;
    return sqrt(res_h2 / res_dose);
}

/* Add the integral of one component over every control volume to gain[node] (atoms per cm). */
void imp_cell_component(struct beam_col *col, int ncol, struct imp_info *Idat, double maxlat, double *gain)
{
    extern double tr[MAXDIM][MAXDIM];
    struct strip *st;
    double reach = TAIL * maxlat * 1e-4;
    int mat, nst = 0, t, i, q;

    nprof = 0;
    st = malloc(sizeof(struct strip) * (ncol + 1));
    if (!st) panic("implant: out of memory");
    for (mat = 0; mat < MAXMAT; mat++) {
	for (i = 0; i < nreg; i++) if (mat_reg(i) == mat) break;
	if (i == nreg) continue;
	nst = make_strips(col, ncol, mat, Idat, reach, st);
	if (nst > 0)
	    for (t = 0; t < ne; t++) {
		double g[3] = { 0, 0, 0 };
		if (mat_reg(reg_tri(t)) != mat) continue;
		if (mode == ONED) {
		    /* a segment: each node owns the half beside it */
		    double a = pt[pt_nd(tri[t]->nd[0])]->cord[0], b = pt[pt_nd(tri[t]->nd[1])]->cord[0];
		    double m = 0.5 * (a + b), sc = tr[1][1];	/* lengths along the beam -> along the wafer */
		    g[0] = sc * along_beam(&st[0], 0.0, fmin(a, m), fmax(a, m));
		    g[1] = sc * along_beam(&st[0], 0.0, fmin(b, m), fmax(b, m));
		    for (i = 0; i < 2; i++) gain[tri[t]->nd[i]] += g[i];
		    if (mat == Si) resolution(g[0] + g[1], fabs(a - b), st[0].l[0].p->sig);
		    continue;
		}
		{
		    double p[3][2], poly[3][5][2];
		    int n[3];
		    for (i = 0; i < 3; i++) {	/* rotated in double: cord[] holds the rounded values */
			float *c = pt[pt_nd(tri[t]->nd[i])]->cordo;
			for (q = 0; q < 2; q++) p[i][q] = c[0] * tr[q][0] + c[1] * tr[q][1];
		    }
		    cell_polygons(p, tri[t]->earea, poly, n);
		    cell_integral(poly, n, st, nst, reach, g);
		    for (i = 0; i < 3; i++) gain[tri[t]->nd[i]] += g[i];
		    if (mat == Si) resolution(g[0] + g[1] + g[2], fmax(p[0][1], fmax(p[1][1], p[2][1])) -
					      fmin(p[0][1], fmin(p[1][1], p[2][1])), st[0].l[0].p->sig);
		}
	    }
    }
    free(st);
    for (i = 0; i < nprof; i++) free(Prof[i].neg);
    nprof = 0;
}

/* a new implant: its resolution is counted over all its components and rotations */
void imp_cell_start(void) { res_dose = res_h2 = res_h = res_sig = 0; }

/* the mean over each node's volume */
void imp_cell_store(double *gain, int sol)
{
    double *v = calloc(nn + 1, sizeof(double));
    if (!v) panic("implant: out of memory");
    int t, i;
    for (t = 0; t < ne; t++)
	for (i = 0; i < num_vert(t); i++) v[tri[t]->nd[i]] += tri[t]->earea[i];
    for (i = 0; i < nn; i++)
	if (v[i] > 0) nd[i]->sol[sol] += gain[i] / v[i];
    free(v);
}
