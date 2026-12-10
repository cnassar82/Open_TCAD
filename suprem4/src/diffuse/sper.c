/************************************************************************
 *									*
 *	sper.c - solid-phase epitaxial regrowth of amorphous silicon	*
 *	(2026-12-09).							*
 *									*
 *  Silicon whose implant damage DAM (implant/implant.c) is at or	*
 *  above amorph.thr is amorphous.  At the start of every anneal	*
 *  (diffuse, any temperature) the amorphous silicon regrows from the	*
 *  crystalline silicon it touches (the seed) by			*
 *	L = integral of v(T(t)) dt,  v = sper.v0 exp(-sper.E / kT)	*
 *  (Olson & Roth 1988, intrinsic Si(100): 3.07e8 cm/s, 2.68 eV; about	*
 *  1 nm/s at 600 C).  The amorphous/crystalline interface is where	*
 *  the damage crosses amorph.thr inside the silicon elements (linear	*
 *  interpolation); every amorphous node within L of the interface of	*
 *  its own connected amorphous region (straight-line distance, lateral	*
 *  distances divided by sper.lat: slower lateral regrowth) regrows.	*
 *  Regrown silicon is crystalline	*
 *  (DAM 0) and its dopant is active up to spe.max (the metastable	*
 *  substitutional concentration SPER leaves, above solid		*
 *  solubility); the activation kinetics (act.tau, diffuse/active.c)	*
 *  relax it in later anneals.  Amorphous silicon without a seed (a	*
 *  fully amorphized film on an insulator) is left amorphous with a	*
 *  warning: it would recrystallize as polysilicon by random		*
 *  nucleation, which is not modelled.					*
 *									*
 *  Not modelled: the dopant dependence of the velocity (B, P, As	*
 *  raise it several times at ~1e20 cm-3; F and O lower it), dopant	*
 *  segregation or snow-plough at the moving front, end-of-range	*
 *  defects; obstacles inside a non-convex amorphous region (the	*
 *  distance is a straight line).  Regrowth is resolved to the mesh	*
 *  nodes: the part of L beyond the last regrown node is lost at the	*
 *  end of each anneal (less than one node spacing per anneal).		*
 *									*
 ************************************************************************/
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "material.h"
#include "dbaccess.h"

double amorph_thr = 1.15e22;	/* cm-3; 25 % of the lattice density */
double sper_v0 = 3.07e8;	/* cm/s */
double sper_E = 2.68;		/* eV */
double sper_lat = 0.5;
double spe_max[MAXIMP];		/* cm-3; 0 = all of the dopant */

static const double kB_eV = 8.617333e-5;

/* regrowth distance (cm) of an anneal from t0 to t1 (C) over time (s), linear ramp */
static double sper_distance( double t0, double t1, double time )
{
    int k, n = 400;
    double s = 0.0;
    if ( !(time > 0.0) ) return 0.0;
    for ( k = 0; k < n; k++ ) {
	double tc = t0 + (t1 - t0) * (k + 0.5) / n;
	s += sper_v0 * exp( -sper_E / (kB_eV * (tc + 273.15)) );
	}
    return s * time / n;
}

static int is_am( int i, int ds )
{
    return nd[i]->mater == Si && nd[i]->sol[ds] >= amorph_thr;
}

/* node position in the regrowth metric: the lateral coordinate divided by sper.lat (cm) */
static void node_xy( int i, double *x, double *y )
{
    if ( mode == ONED ) { *x = pt[nd[i]->pt]->cord[0]; *y = 0.0; return; }
    *x = pt[nd[i]->pt]->cord[0] / (sper_lat > 0.0 ? sper_lat : 1e-6);
    *y = pt[nd[i]->pt]->cord[1];
}

/* squared distance from (x, y) to the segment (ax, ay)-(bx, by) */
static double seg_d2( double x, double y, double ax, double ay, double bx, double by )
{
    double ux = bx - ax, uy = by - ay, l2 = ux * ux + uy * uy, t = 0.0, dx, dy;
    if ( l2 > 0.0 ) {
	t = ((x - ax) * ux + (y - ay) * uy) / l2;
	if ( t < 0.0 ) t = 0.0; else if ( t > 1.0 ) t = 1.0;
    }
    dx = ax + t * ux - x; dy = ay + t * uy - y;
    return dx * dx + dy * dy;
}

/* regrow over an anneal from t0_c to t1_c (C) lasting time (s) */
void sper_step( double t0_c, double t1_c, double time )
{
    int ds = imptosol[DAM], i, j, k, ie, n_am = 0, n_re = 0, n_unseeded = 0, ne_adj, nedge = 0, nseg = 0, ncomp = 0;
    int *head, *next, *to, *comp, *segc, *stack;
    double L, *seg;
    char *seeded;
    int dopant[4], active[4];

    if ( ds < 0 || !(amorph_thr > 0.0) ) return;
    for ( i = 0; i < nn; i++ ) if ( is_am( i, ds ) ) n_am++;
    if ( n_am == 0 ) return;
    L = sper_distance( t0_c, t1_c, time );

    /* node adjacency through silicon elements */
    ne_adj = 0;
    for ( ie = 0; ie < ne; ie++ ) if ( mat_tri(ie) == Si ) ne_adj += num_vert(ie) * (num_vert(ie) - 1);
    head = salloc( int, nn ); next = salloc( int, ne_adj + 1 ); to = salloc( int, ne_adj + 1 );
    for ( i = 0; i < nn; i++ ) head[i] = -1;
    for ( ie = 0; ie < ne; ie++ ) {
	if ( mat_tri(ie) != Si ) continue;
	for ( j = 0; j < num_vert(ie); j++ )
	    for ( k = 0; k < num_vert(ie); k++ ) {
		if ( j == k ) continue;
		to[nedge] = vert_tri(ie, k); next[nedge] = head[vert_tri(ie, j)]; head[vert_tri(ie, j)] = nedge++;
	    }
    }

    /* connected amorphous regions */
    comp = salloc( int, nn ); stack = salloc( int, nn );
    for ( i = 0; i < nn; i++ ) comp[i] = -1;
    for ( i = 0; i < nn; i++ ) {
	int ns = 0;
	if ( comp[i] >= 0 || !is_am( i, ds ) ) continue;
	stack[ns++] = i; comp[i] = ncomp;
	while ( ns > 0 ) {
	    int a = stack[--ns];
	    for ( k = head[a]; k >= 0; k = next[k] )
		if ( comp[to[k]] < 0 && is_am( to[k], ds ) ) { comp[to[k]] = ncomp; stack[ns++] = to[k]; }
	}
	ncomp++;
    }

    /* the amorphous/crystalline interface: in every silicon element with amorphous and crystalline
     * nodes, the damage crosses amorph.thr on its mixed edges (linear interpolation); 2D elements give a
     * segment, 1D elements a point.  Coordinates in the regrowth metric (cm, lateral / sper.lat). */
    seg = salloc( double, 4 * ne + 4 ); segc = salloc( int, ne + 1 );
    seeded = salloc( char, ncomp + 1 );
    for ( k = 0; k < ncomp; k++ ) seeded[k] = 0;
    for ( ie = 0; ie < ne; ie++ ) {
	int nv = num_vert(ie), np_ = 0, c = -1;
	double px[3], py[3];
	if ( mat_tri(ie) != Si ) continue;
	for ( j = 0; j < nv; j++ )
	    for ( k = j + 1; k < nv; k++ ) {
		int a = vert_tri(ie, j), b = vert_tri(ie, k), am, cr;
		double ax, ay, bx, by, da, dc, f;
		if ( is_am( a, ds ) == is_am( b, ds ) ) continue;
		am = is_am( a, ds ) ? a : b; cr = (am == a) ? b : a;
		da = nd[am]->sol[ds]; dc = nd[cr]->sol[ds]; if ( dc < 0.0 ) dc = 0.0;
		f = (da > dc) ? (amorph_thr - dc) / (da - dc) : 1.0;
		if ( f < 0.0 ) f = 0.0; else if ( f > 1.0 ) f = 1.0;
		node_xy( cr, &ax, &ay ); node_xy( am, &bx, &by );
		if ( np_ < 3 ) { px[np_] = ax + f * (bx - ax); py[np_] = ay + f * (by - ay); np_++; }
		c = comp[am];
	    }
	if ( np_ == 0 || c < 0 ) continue;
	if ( np_ == 1 ) { px[1] = px[0]; py[1] = py[0]; }
	seg[4 * nseg] = px[0]; seg[4 * nseg + 1] = py[0]; seg[4 * nseg + 2] = px[1]; seg[4 * nseg + 3] = py[1];
	segc[nseg++] = c;
	seeded[c] = 1;
    }

    /* regrown nodes (within L of their region's interface): crystalline, dopant active up to spe.max */
    dopant[0] = As; dopant[1] = P; dopant[2] = Sb; dopant[3] = B;
    active[0] = Asa; active[1] = Pa; active[2] = Sba; active[3] = Ba;
    {
	char *grow = salloc( char, nn );
	for ( i = 0; i < nn; i++ ) {
	    double x, y, d2 = HUGE_VAL;
	    grow[i] = 0;
	    if ( !is_am( i, ds ) ) continue;
	    if ( !seeded[comp[i]] ) { n_unseeded++; continue; }
	    node_xy( i, &x, &y );
	    for ( k = 0; k < nseg; k++ ) {
		double e;
		if ( segc[k] != comp[i] ) continue;
		e = seg_d2( x, y, seg[4 * k], seg[4 * k + 1], seg[4 * k + 2], seg[4 * k + 3] );
		if ( e < d2 ) d2 = e;
	    }
	    grow[i] = ( d2 <= L * L );
	}
	for ( i = 0; i < nn; i++ ) {
	    if ( !grow[i] ) continue;
	    nd[i]->sol[ds] = 0.0;
	    for ( k = 0; k < 4; k++ ) {
		int cs = imptosol[dopant[k]], as = imptosol[active[k]];
		double c;
		if ( cs < 0 ) continue;
		if ( as < 0 ) { add_impurity( active[k], 1.0, -1 ); as = imptosol[active[k]]; SET_FLAGS(active[k], ACTIVE|IMPLANTED_IMP); }
		c = nd[i]->sol[cs];
		nd[i]->sol[as] = (spe_max[dopant[k]] > 0.0 && c > spe_max[dopant[k]]) ? spe_max[dopant[k]] : c;
	    }
	    n_re++;
	}
	free( grow );
    }

    printf("SPER: %.4g nm regrowth (%.0f -> %.0f C, %.4g min); %d of %d amorphous silicon nodes regrown, %d left amorphous\n",
	   L * 1e7, t0_c, t1_c, time / 60.0, n_re, n_am, n_am - n_re);
    if ( n_unseeded > 0 )
	fprintf(stderr, "WARNING: SPER: %d amorphous silicon nodes have no crystalline seed (fully amorphized film?): left amorphous "
			"(random nucleation into polysilicon is not modelled)\n", n_unseeded);
    free( head ); free( next ); free( to ); free( comp ); free( stack ); free( seg ); free( segc ); free( seeded );
}

/* below the diffusion temperature (step skipped, diffuse.c): with the activation kinetics on, crystalline
 * silicon still activates below act.thresh at once (the model's instant part, diffuse/active.c) */
void low_temp_activation( void )
{
    extern double act_tau0[], act_thresh[];
    int i, k, ds = imptosol[DAM];
    int dopant[4], active[4];
    dopant[0] = As; dopant[1] = P; dopant[2] = Sb; dopant[3] = B;
    active[0] = Asa; active[1] = Pa; active[2] = Sba; active[3] = Ba;
    for ( k = 0; k < 4; k++ ) {
	int cs = imptosol[dopant[k]], as = imptosol[active[k]];
	if ( cs < 0 || as < 0 || !(act_tau0[dopant[k]] > 0.0) ) continue;
	for ( i = 0; i < nn; i++ ) {
	    double c, a;
	    if ( nd[i]->mater != Si || (ds >= 0 && is_am( i, ds )) ) continue;
	    c = nd[i]->sol[cs];
	    a = c < act_thresh[dopant[k]] ? c : act_thresh[dopant[k]];
	    if ( nd[i]->sol[as] < a ) nd[i]->sol[as] = a;
	}
    }
}
