/*
 * film_exchange.c - exchange of a dopant between silicon (or poly, gas) and a dielectric film.
 *
 * Every mesh node holds the average of its control volume. The segregation flux used that average as
 * the concentration at the interface, so a film cell came to equilibrium with the silicon through its
 * whole half thickness L at once. A dopant reaches only about sqrt(D t) into the film (boron in oxide
 * 0.2 nm in 30 min at 900 C): an extension under a 7.5 nm oxide row lost 42 % of its boron instead of 6 %,
 * and an implanted oxide gave the silicon too much.
 *
 * Here the concentration in the film at the interface, Cs, and the cell's average C differ. The cell is a
 * layer of thickness L that takes up dopant through one face: after a step of Cs it has gone the fraction
 *       f(tau) = 2 sqrt(tau / pi), later 1 - 8 / pi^2 exp(-pi^2 tau / 4),   tau = theta / L^2,
 * of the way to it, with theta the integral of D over time (the exact series within 0.1 %).
 *
 * - Next to silicon or poly, a film at rest keeps the history of Cs per interface node, for the anneal
 *   and its `continue` steps. Cd is the concentration the cell had without this exchange. After changes
 *   d_i of Cs - Cd at theta_i the cell holds
 *       C = Cd + sum d_i f(tau - tau_i),
 *   which lets the dopant come back out when Cs falls; Cd follows what the cell exchanges with the rest
 *   of the film. In a step from tau to tau + s, Cs - Cd changes at the start, to what the flux
 *   h (C0 - Cs / m) asks for at the end. With e = 1 - f this gives for the uptake U, C at the end:
 *       U = L (1 / e(s) - 1) (Cs - C) - L sum d_i (e(tau + s - tau_i) / e(s) - e(tau - tau_i)).
 *   Once the dopant has crossed the cell, 1 / e(s) grows without limit and the sum vanishes: C = Cs, the
 *   usual segregation flux. The part of the sum that a step could not take from a cell is made
 *   proportional to its concentration: the equations stay linear and the concentrations positive.
 * - Next to a gas Cs is constant, and during an oxidation the mesh moves and new oxide is born with the
 *   concentration Cs. The exchange K (Cs - C) fills the rest of the cell as a constant Cs would:
 *       K dt = L ln((1 - f1) / (1 - f2)).
 *
 * Growing oxide (oxide_growth): the mesh point of the interface moves into the silicon, the oxide away
 * from it. Half of each new layer of oxide enters the cell of the interface node and pushes as much
 * older oxide out of it, into the next cells. That oxide carries its dopant along; without this flux the
 * grown oxide held half of it.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "matrix.h"
#include "material.h"
#include "diffuse.h"

#define UNLIMITED (-1.0)
#define NHASH 4096

static double theta[MAXIMP][MAXMAT];	/* integral of D dt in the film since the anneal began (cm2) */
static double dtheta[MAXIMP][MAXMAT];	/* its increase in the step being solved */
static double step_dt = 0.0;		/* length of that step (s); 0 outside a step: no limit */
static unsigned step_id = 0;
static const int dopants[] = { As, P, Sb, B };
static const int films[] = { SiO2, SiNi, OxNi };
#define NDOPANTS ((int)(sizeof dopants / sizeof *dopants))
#define NFILMS ((int)(sizeof films / sizeof *films))

/* the times of the changes of Cs, common to all nodes of one dopant and film */
static struct { double *at; int n, room; } times_of[MAXIMP][MAXMAT];

struct film_node {
    struct nd_str *film, *other;	/* the two nodes of the interface */
    int imp, mat, sol;
    float x, y;				/* where it was, */
    double thick;			/* and its cell: not the same node if they change */
    double *change;			/* d_i, at times_of[imp][mat].at[i] */
    int room;
    unsigned used;			/* step for which the following hold */
    double k;				/* U / dt = k (Cs - C) - lag */
    double lag;
    double base;			/* Cs without a change in this step */
    double held[2];			/* the two concentrations at the start of the step, film first */
    double tr, eq;			/* and U / dt = tr (eq C_other - Cs) */
    struct film_node *next;
};
static struct film_node *table[NHASH];

static double film_diffusivity(int imp, int mat, double temp)
{
    /* the intrinsic terms of the dopant's own model: carrier and defect factors are 1 in a dielectric */
    double diff = 0.0;
    int i, last = (imp == P) ? 11 : 3;
    for (i = 1; i <= last; i += 2)
	diff += impur[imp].constant[mat][i][IS_IMPLANTED(imp)] *
		exp(-impur[imp].constant[mat][i + 1][IS_IMPLANTED(imp)] / (kb * temp));
    return diff;
}

static int is_film(int mat)
{
    return mat == SiO2 || mat == SiNi || mat == OxNi;
}

static void *grow(void *mem, int n, int *room)
{
    if (n > *room) {
	int more = 2 * n + 32;
	mem = realloc(mem, more * sizeof(double));
	if (!mem) panic("film exchange: out of memory");
	memset((double *)mem + *room, 0, (more - *room) * sizeof(double));
	*room = more;
    }
    return mem;
}

/* Forget the nodes the last step did not use (all of them with every = 1). */
static void forget(int every)
{
    int i;
    for (i = 0; i < NHASH; i++) {
	struct film_node **at = &table[i], *f;
	while ((f = *at) != NULL)
	    if (every || f->used != step_id) {
		*at = f->next;
		free(f->change);
		free(f);
	    }
	    else at = &f->next;
    }
}

/* A new anneal (`diffuse` without `continue`). */
void film_exchange_reset(void)
{
    int i, j;
    forget(1);
    for (i = 0; i < MAXIMP; i++)
	for (j = 0; j < MAXMAT; j++) {
	    theta[i][j] = dtheta[i][j] = 0.0;
	    times_of[i][j].n = 0;
	}
    step_dt = 0.0;
}

/* Before a time step is tried, whatever its integrator and stages. */
void film_exchange_step(double temp, double dt)
{
    int i, j;
    for (i = 0; i < NDOPANTS; i++)
	for (j = 0; j < NFILMS; j++)
	    dtheta[dopants[i]][films[j]] = dt * film_diffusivity(dopants[i], films[j], temp);
    step_dt = dt;
    step_id++;
}

/* Two changes close together compared with their age act as one: keeps the history short. */
static void shorten(int imp, int mat)
{
    double *at = times_of[imp][mat].at, now = theta[imp][mat];
    int n = times_of[imp][mat].n, i, k, *into;
    struct film_node *f;

    if (n < 64) return;
    into = salloc(int, n);
    for (i = 0, k = -1; i < n; i++) {
	if (k >= 0 && i > 0 && into[i - 1] == k && (i < 2 || into[i - 2] != k) &&
	    at[i] - at[i - 1] < 0.05 * (now - at[i])) into[i] = k;
	else into[i] = ++k;
    }
    for (i = 0; i < NHASH; i++)
	for (f = table[i]; f; f = f->next) {
	    int j;
	    if (f->imp != imp || f->mat != mat) continue;
	    f->change = grow(f->change, n, &f->room);
	    for (j = 0; j < n; j++) {
		double c = f->change[j];
		f->change[j] = 0.0;
		f->change[into[j]] += c;
	    }
	}
    for (i = 0; i < n; i++)
	at[into[i]] = (i > 0 && into[i - 1] == into[i]) ? 0.5 * (at[i - 1] + at[i]) : at[i];
    times_of[imp][mat].n = k + 1;
    free(into);
}

/* After the step: accepted, or to be tried again shorter. */
void film_exchange_done(int accepted)
{
    int i, j, n;
    struct film_node *f;

    if (accepted) {
	forget(0);
	for (i = 0; i < NHASH; i++)
	    for (f = table[i]; f; f = f->next) {
		double cs = (f->tr * f->eq * f->other->sol[f->sol] + f->k * f->film->sol[f->sol] + f->lag) /
			    (f->tr + f->k);
		n = times_of[f->imp][f->mat].n;
		f->change = grow(f->change, n + 1, &f->room);
		f->change[n] = cs - f->base;
	    }
	for (i = 0; i < NDOPANTS; i++)
	    for (j = 0; j < NFILMS; j++) {
		int imp = dopants[i], mat = films[j];
		n = times_of[imp][mat].n;
		times_of[imp][mat].at = grow(times_of[imp][mat].at, n + 1, &times_of[imp][mat].room);
		times_of[imp][mat].at[n] = theta[imp][mat];
		times_of[imp][mat].n = n + 1;
		theta[imp][mat] += dtheta[imp][mat];
		shorten(imp, mat);
	    }
    }
    step_dt = 0.0;
}

/* -ln(1 - f(tau)) */
static double fill_log(double tau)
{
    if (tau <= 0.0) return 0.0;
    return (tau < 0.2) ? -log(1.0 - 2.0 * sqrt(tau / PI)) : PI * PI / 4.0 * tau - log(8.0 / (PI * PI));
}

/* Is this side a film whose cell limits the exchange (and a time step under way)? */
static int limits(int mat, double thick)
{
    return step_dt > 0.0 && thick > 0.0 && is_film(mat);
}

/* K of the head comment (cm/s), UNLIMITED without a film */
static double film_exchange(int imp, int mat, double thick)
{
    double t1, t2;
    if (!limits(mat, thick)) return UNLIMITED;
    t1 = theta[imp][mat] / (thick * thick);
    t2 = (theta[imp][mat] + dtheta[imp][mat]) / (thick * thick);
    return thick / step_dt * (fill_log(t2) - fill_log(t1));
}

/* The history of the film node on side s of bval, ready for this step; tr and eq as in film_node. */
static struct film_node *film_history(int imp, int sol, struct bound_str *bval, int s, double tr, double eq)
{
    struct nd_str *film = nd[bval->nx[s]], *other = nd[bval->nx[1 - s]];
    int mat = bval->mat[s], i, n = times_of[imp][mat].n;
    unsigned key = (unsigned)((((size_t)film >> 4) * 31u + ((size_t)other >> 4) * 17u + sol) % NHASH);
    float x = pt[film->pt]->cord[0], y = (mode == TWOD) ? pt[film->pt]->cord[1] : 0.0;
    struct film_node *f;
    double area = bval->thick[s] * bval->thick[s], step = fill_log(dtheta[imp][mat] / area);

    for (f = table[key]; f; f = f->next)
	if (f->film == film && f->other == other && f->sol == sol) break;
    if (f && f->used == step_id) return f;
    if (!f) {
	f = (struct film_node *)calloc(1, sizeof *f);
	if (!f) panic("film exchange: out of memory");
	f->film = film; f->other = other; f->sol = sol;
	f->next = table[key];
	table[key] = f;
	f->mat = -1;
    }
    if (f->mat != mat || f->imp != imp || f->x != x || f->y != y || f->thick != bval->thick[s]) {
	/* a new node: the film is uniform */
	f->mat = mat; f->imp = imp; f->x = x; f->y = y; f->thick = bval->thick[s];
	if (f->change) memset(f->change, 0, f->room * sizeof(double));
    }
    f->used = step_id;
    f->tr = tr;
    f->eq = eq;
    f->k = f->thick / step_dt * (exp(step < 50.0 ? step : 50.0) - 1.0);
    f->lag = 0.0;
    f->base = f->held[0] = film->sol[sol];
    f->held[1] = other->sol[sol];
    f->change = grow(f->change, n, &f->room);
    for (i = 0; i < n; i++) {
	double age = theta[imp][mat] - times_of[imp][mat].at[i];
	double now = exp(-fill_log(age / area));
	f->lag += f->change[i] * (exp(step - fill_log((age + dtheta[imp][mat]) / area)) - now);
	f->base += f->change[i] * now;
    }
    f->lag *= f->thick / step_dt;
    return f;
}

/*
 * The flux of dopant imp (solution sol) between the two nodes of bval, with the segregation
 * coefficient m = C0 / C1 at equilibrium and the transport h (cm/s) of the pair: h (C0 - C1 / m)
 * from side 0 to side 1, plus the dopant of the silicon an oxidation consumes.
 */
void dopant_interface(int imp, int sol, struct bound_str *bval, double m, double h)
{
    int row0 = bval->loc[0][0], row1 = bval->loc[1][1];
    int cp0 = bval->loc[0][1], cp1 = bval->loc[1][0];
    int mat0 = bval->mat[0], mat1 = bval->mat[1];
    double tr = h * bval->cpl;				/* cm2/s per cm of depth, like the areas */
    double swept0 = (mat1 == SiO2) ? -bval->dela[0] : 0.0;	/* silicon consumed on side 0, on side 1 */
    double swept1 = (mat0 == SiO2) ? -bval->dela[1] : 0.0;
    double al, be, fixed = 0.0, flux;			/* flux 0 -> 1 = al C0 - be C1 + fixed */
    int part0 = limits(mat0, bval->thick[0]), part1 = limits(mat1, bval->thick[1]);

    if (!(h > 0.0) && swept0 == 0.0 && swept1 == 0.0) return;

    if (part0 != part1 && mat0 != GAS && mat1 != GAS && imptosol[XVEL] == -1 && h > 0.0) {
	/* a film at rest: tr (eq C_other - Cs) = k (Cs - C) - lag gives Cs */
	int s = part1;					/* the film's side */
	struct film_node *f = film_history(imp, sol, bval, s, s ? h / m : h, s ? m : 1.0 / m);
	double k = f->tr * f->k / (f->tr + f->k) * bval->cpl;
	double lag = f->tr * f->lag / (f->tr + f->k) * bval->cpl;	/* film to other, below 0 the reverse */
	int from = (lag > 0.0) ? s : 1 - s;
	double held = f->held[from != s];
	double sure = 0.25 * held * bval->thick[from] * bval->cpl / step_dt;
	double rate = 0.0;				/* |lag| = sure + rate C_from */
	if (!(held > 0.0)) sure = 0.0;
	else if (fabs(lag) > sure) rate = (fabs(lag) - sure) / held;
	else sure = fabs(lag);
	al = (s ? k * f->eq : k) + (from == 0 ? rate : 0.0);
	be = (s ? k : k * f->eq) + (from == 1 ? rate : 0.0);
	fixed = (from == 0) ? sure : -sure;
    }
    else {
	double ex0 = film_exchange(imp, mat0, bval->thick[0]);
	double ex1 = film_exchange(imp, mat1, bval->thick[1]);
	if (ex0 > 0.0) ex0 *= bval->cpl;
	if (ex1 > 0.0) ex1 *= bval->cpl;
	if (swept0 > 0.0 && ex1 >= 0.0) {
	    double born = alpha[SiO2][Si] * swept0;	/* new oxide */
	    double sum = tr / m + born + ex1;
	    al = (born + ex1) * (tr + swept0) / sum;
	    be = ex1 * (tr / m) / sum;
	}
	else if (swept1 > 0.0 && ex0 >= 0.0) {
	    double born = alpha[SiO2][Si] * swept1;
	    double sum = tr + born + ex0;
	    be = (born + ex0) * (tr / m + swept1) / sum;
	    al = ex0 * tr / sum;
	}
	else {
	    /* the transport and the film cells in series */
	    if (ex0 >= 0.0) tr = (tr + ex0 > 0.0) ? tr * ex0 / (tr + ex0) : 0.0;
	    if (ex1 >= 0.0) tr = (tr + m * ex1 > 0.0) ? tr * m * ex1 / (tr + m * ex1) : 0.0;
	    /* an interface that moves back a little (a thick oxide, a mask edge): the silicon that
	     * appears is at equilibrium with the oxide */
	    if (ex1 >= 0.0 && tr < -swept0) tr = -swept0;
	    if (ex0 >= 0.0 && tr < -swept1 * m) tr = -swept1 * m;
	    al = tr + swept0;
	    be = tr / m + swept1;
	}
    }

    left_side(row0, sol, al);
    a[sol][sol][cp1] -= al;
    left_side(row1, sol, be);
    a[sol][sol][cp0] -= be;
    flux = al * bval->conc[0] - be * bval->conc[1] + fixed;
    right_side(row0, sol, bval->rhs, -flux);
    right_side(row1, sol, bval->rhs, flux);

    /* a gas keeps its concentration */
    if (mat0 == GAS) {
	clear_row(row0, sol);
	left_side(row0, sol, 1.0);
    }
    if (mat1 == GAS) {
	clear_row(row1, sol);
	left_side(row1, sol, 1.0);
    }
}

/* The velocity of the mesh relative to the oxide at node i: zero but at a growing interface. */
static void oxide_slip(int i, double **chem, double slip[2])
{
    int k, j, v[2];

    v[0] = imptosol[XVEL];
    v[1] = imptosol[YVEL];
    slip[0] = slip[1] = 0.0;
    if (v[0] == -1 || v[1] == -1 || nd[i]->mater != SiO2) return;
    j = node_mat(i, Si);			/* the point moves with this node (point_vel) */
    if (j == -1) j = node_mat(i, Poly);
    if (j == -1) return;
    if (chem[v[0]][i] * chem[v[0]][j] + chem[v[1]][i] * chem[v[1]][j] >= 0.0) return;	/* as moving_bound */
    for (k = 0; k < 2; k++) slip[k] = chem[v[k]][j] - chem[v[k]][i];
}

/* The dopant that the growing oxide carries from the interface nodes to their neighbours: across the
 * face between two cells the oxide moves against the mesh with the mean slip of the two nodes. */
void oxide_growth(int imp, int sol, double **chem)
{
    int e, k;

    if (imptosol[XVEL] == -1 || (imp != As && imp != P && imp != Sb && imp != B)) return;
    for (e = 0; e < ned; e++) {
	int n0 = edg[e]->nd[0], n1 = edg[e]->nd[1];
	double s0[2], s1[2], q = 0.0, flux;		/* q: volume of oxide from n0 to n1 per second */

	if (nd[n0]->mater != SiO2 || nd[n1]->mater != SiO2) continue;
	oxide_slip(n0, chem, s0);
	oxide_slip(n1, chem, s1);
	for (k = 0; k < mode; k++)
	    q -= 0.5 * (s0[k] + s1[k]) * ((double)pt[nd[n1]->pt]->cord[k] - pt[nd[n0]->pt]->cord[k]);
	q *= edg[e]->cpl;
	if (q == 0.0) continue;
	flux = q * chem[sol][q > 0.0 ? n0 : n1];
	newb[sol][n0] -= flux;
	newb[sol][n1] += flux;
	if (q > 0.0) {
	    a[sol][sol][n0] += q;
	    a[sol][sol][edg[e]->l] -= q;		/* row n1, column n0 */
	}
	else {
	    a[sol][sol][n1] -= q;
	    a[sol][sol][edg[e]->u] += q;		/* row n0, column n1 */
	}
    }
}
