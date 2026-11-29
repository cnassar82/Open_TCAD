/*************************************************************************
 *									 *
 *     Copyright c 1984 The board of trustees of the Leland Stanford 	 *
 *                      Junior University. All rights reserved.		 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of Stanford University. *
 *									 *
 *     Copyright c 1991 The board of regents of the University of 	 *
 *                      Florida.  All rights reserved.			 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of the University of 	 *
 *     Florida.								 *
 *									 *
 *									 *
 *************************************************************************/
/*   surf.c                Version 2.1     */
/*   Last Modification : 2/3/93 15:10:37 */

#include <stdio.h>
#include <stdlib.h>
#include <math.h>

#include "sysdep.h"
#include "constant.h"
#include "global.h"
#include "geom.h"
#include "material.h"
#include "implant.h"
#include "refine.h"

double tr[MAXDIM][MAXDIM];

#define XTRAN(x, y) (mode==ONED)?(x / tr[1][1]):(x*tr[0][0] + y*tr[0][1])
#define YTRAN(x, y) (mode==ONED)?(0.0):(x*tr[1][0] + y*tr[1][1])

/************************************************************************
 *									*
 *	make_surf() - This routine finds and orders a surface list	*
 *  for use in implantation.						*
 *									*
 *  Original:	MEL	12/86						*
 *									*
 ************************************************************************/
static int cmp_double( const void *a, const void *b )
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x < y) ? -1 : (x > y);
}

make_surf( v, ang, lat, reach )
struct surf_info **v;
double ang;
double lat;	/* largest lateral straggle, um */
double reach;	/* largest ion reach along the beam, um */
{
    register int i,j,k,in;   /*every routine needs these for indexing*/
    struct line *s;		/*surface list*/
    int ns;			/*and number thereof */
    struct surf_info *cur, *prev, *tmp, lft, rht;
    float x, px =0.0;
    int dbl, doed;
    float mval[2*MAXMAT];
    int mat[2*MAXMAT];
    int mnuml, mnumr;
    float atop;
    int id;

    /*build the translation matrix*/
    tr[0][0] = cos(ang);	tr[0][1] = sin(ang);	tr[0][2] = 0.0;
    tr[1][0] = -sin(ang);	tr[1][1] = cos(ang);	tr[1][2] = 0.0;
    tr[2][0] = 0.0;		tr[2][1] = 0.0;		tr[2][2] = 1.0;

    /* generate a surface description */
    ns = find_surf( &s );

    /*translate the mesh onto the new angle coordinates*/
    for(i = 0; i < np; i++) {
	for(j = 0; j < mode; j++) {
	    pt[i]->cordo[j] = pt[i]->cord[j];
	}
	pt[i]->cord[0] = XTRAN(pt[i]->cordo[0], pt[i]->cordo[1]);
	pt[i]->cord[1] = YTRAN(pt[i]->cordo[0], pt[i]->cordo[1]);
    }

    if ( mode == ONED ) {
	cur = scalloc( struct surf_info, 1 );
	*v = cur;
	cur->next = NULL;
	get_mat( cur, FALSE );
	return;
    }

    /* 2D (2026-11-29).  The structure is extended beyond both sides of the domain by
     * pads: the edge column's layer stack, continued horizontally to infinity.  A
     * flat wafer then receives the same dose everywhere, also next to the sides.
     *  - the exposed surface is extended over each pad far enough that every beam
     *    column that can reach the domain starts on it: the ion reach along the beam
     *    times |sin(ang)|, plus 8 lateral straggles;
     *  - each column's layer stack is traced through the padded structure, so a
     *    column that crosses a side wall continues in the pad and a column that
     *    starts on a pad enters the domain through the side wall.
     * Lengths: mesh coordinates are cm; lat (straggle) and reach are um. */
    {
	double c = tr[0][0], sn = tr[0][1];
	double x0 = pt[ s[0].p ]->cordo[0], x1 = pt[ s[ns-1].p ]->cordo[0];
	double W = (reach * fabs(sn) + 8.0 * lat) * 1e-4;   /* pad width, cm */
	double seg0 = pdist( s[0].p, s[1].p ), seg1 = pdist( s[ns-2].p, s[ns-1].p );
	double h, P[2][2], Q[2];
	int npl, npr, side;

	/* pad stacks in the original frame (vertical columns, no beam transform) */
	for(i = 0; i < np; i++) for(j = 0; j < mode; j++) pt[i]->cord[j] = pt[i]->cordo[j];
	lft.rht[0] = lft.lft[0] = x0 + 1e-3 * seg0;  get_mat( &lft, FALSE );
	rht.rht[0] = rht.lft[0] = x1 - 1e-3 * seg1;  get_mat( &rht, FALSE );
	for(i = 0; i < np; i++) {
	    pt[i]->cord[0] = XTRAN(pt[i]->cordo[0], pt[i]->cordo[1]);
	    pt[i]->cord[1] = YTRAN(pt[i]->cordo[0], pt[i]->cordo[1]);
	}

	/* pad pieces no longer than the end segments or 2 straggles, and at most
	 * about 100 per pad */
	h = fmax( 2.0 * lat * 1e-4, W / 100.0 );
	npl = (int)ceil(W / fmin(h, seg0)); if (npl < 1) npl = 1; if (npl > 400) npl = 400;
	npr = (int)ceil(W / fmin(h, seg1)); if (npr < 1) npr = 1; if (npr > 400) npr = 400;

	/* the surface polyline (left pad, mesh surface, right pad) in the rotated frame,
	 * keeping the segments that face the beam */
	{
	    int nseg = 0, nbrk = 0, maxseg = npl + npr + ns;
	    double (*sg)[4] = malloc( sizeof(double[4]) * maxseg );
	    double *brk = malloc( sizeof(double) * 2 * maxseg );
	    for(side = 0; side < 3; side++) {
		int n = (side == 0) ? npl : (side == 1) ? ns - 1 : npr;
		for(k = 0; k < n; k++) {
		    if (side == 1) {
			for(j = 0; j < 2; j++) {
			    P[0][j] = pt[ s[k].p ]->cord[j];
			    P[1][j] = pt[ s[k+1].p ]->cord[j];
			}
		    }
		    else {
			/* original-frame pad surface points, then rotated */
			double xa, xb, yt = (side == 0) ? lft.top[0] : rht.top[0];
			if (side == 0) { xa = x0 - W * (n - k) / n; xb = x0 - W * (n - k - 1) / n; }
			else           { xa = x1 + W * k / n;       xb = x1 + W * (k + 1) / n; }
			P[0][0] = XTRAN(xa, yt); P[0][1] = YTRAN(xa, yt);
			P[1][0] = XTRAN(xb, yt); P[1][1] = YTRAN(xb, yt);
		    }
		    if ( !(P[1][0] - P[0][0] > 1e-12) ) continue;          /* faces away */
		    sg[nseg][0] = P[0][0]; sg[nseg][1] = P[0][1];
		    sg[nseg][2] = P[1][0]; sg[nseg][3] = P[1][1];
		    brk[nbrk++] = P[0][0]; brk[nbrk++] = P[1][0];
		    nseg++;
		}
	    }
	    /* Occlusion: the columns partition the beam-normal axis once.  Over each
	     * interval between segment end points the source is the segment the beam meets
	     * first (smallest y').  A surface in a shadow (behind a gate, under an
	     * overhang) would otherwise be a second source whose column, traced along the
	     * whole beam line, passes through the shadowing material and counts its flux
	     * twice. */
	    qsort( brk, nbrk, sizeof(double), cmp_double );
	    *v = NULL; prev = NULL;
	    for(k = 0; k + 1 < nbrk; k++) {
		double u0 = brk[k], u1 = brk[k+1], um, best = 1e30, f0, f1;
		int bs = -1;
		if ( !(u1 - u0 > 1e-12) ) continue;
		um = 0.5 * (u0 + u1);
		for(j = 0; j < nseg; j++) {
		    double y;
		    if ( um < sg[j][0] || um > sg[j][2] ) continue;
		    y = sg[j][1] + (um - sg[j][0]) / (sg[j][2] - sg[j][0]) * (sg[j][3] - sg[j][1]);
		    if ( y < best ) { best = y; bs = j; }
		}
		if ( bs < 0 ) continue;
		f0 = (u0 - sg[bs][0]) / (sg[bs][2] - sg[bs][0]);
		f1 = (u1 - sg[bs][0]) / (sg[bs][2] - sg[bs][0]);
		cur = scalloc( struct surf_info, 1 );
		cur->lft[0] = u0; cur->lft[1] = sg[bs][1] + f0 * (sg[bs][3] - sg[bs][1]);
		cur->rht[0] = u1; cur->rht[1] = sg[bs][1] + f1 * (sg[bs][3] - sg[bs][1]);
		if (prev) prev->next = cur; else *v = cur;
		prev = cur;
	    }
	    free( sg ); free( brk );
	}

	/* each column's stack along the beam (y' in the rotated frame) */
	for(cur = *v; cur != NULL; cur = cur->next) {
	    double u, top[SURF_MAXL], bot[SURF_MAXL], t, b, lo, hi;
	    int rg[SURF_MAXL], n = 0, p;
	    if ( cur->lft[0] >= cur->rht[0] ) { cur->nmat = 0; continue; }  /* faces away */
	    u = 0.5 * (cur->lft[0] + cur->rht[0]);
	    get_mat( cur, FALSE );                                  /* inside the mesh */
	    for(j = 0; j < cur->nmat && n < SURF_MAXL; j++, n++) {
		top[n] = cur->top[j]; bot[n] = cur->bot[j]; rg[n] = cur->mat[j];
	    }
	    /* pads: original x = c u - sn y'; layer y in [t, b] <=> y' in [(t - sn u)/c, (b - sn u)/c] */
	    for(side = 0; side < 2; side++) {
		struct surf_info *ps = side ? &rht : &lft;
		double xe = side ? x1 : x0;
		if (fabs(sn) < 1e-12) {
		    if ( side ? (c * u <= xe) : (c * u >= xe) ) continue;
		    lo = -1e30; hi = 1e30;
		}
		else {
		    Q[0] = (c * u - xe) / sn;   /* y' where the column crosses the side */
		    /* left pad (x < x0): sn > 0 -> y' > Q; right pad (x > x1): sn > 0 -> y' < Q */
		    if ( (sn > 0) != (side == 1) ) { lo = Q[0]; hi = 1e30; }
		    else                           { lo = -1e30; hi = Q[0]; }
		}
		for(j = 0; j < ps->nmat && n < SURF_MAXL; j++) {
		    t = (ps->top[j] - sn * u) / c;  b = (ps->bot[j] - sn * u) / c;
		    if (t < lo) t = lo;
		    if (b > hi) b = hi;
		    if (b - t > ERR) { top[n] = t; bot[n] = b; rg[n] = ps->mat[j]; n++; }
		}
	    }
	    /* sort by depth along the beam, then join the pieces of one region that
	     * meet at a side wall */
	    for(j = 1; j < n; j++)
		for(p = j; p > 0 && top[p] < top[p-1]; p--) {
		    t = top[p]; top[p] = top[p-1]; top[p-1] = t;
		    t = bot[p]; bot[p] = bot[p-1]; bot[p-1] = t;
		    k = rg[p]; rg[p] = rg[p-1]; rg[p-1] = k;
		}
	    cur->nmat = 0;
	    for(j = 0; j < n; j++) {
		int m = cur->nmat;
		if (m > 0 && cur->mat[m-1] == rg[j] && top[j] - cur->bot[m-1] < 1e-8) {
		    if (bot[j] > cur->bot[m-1]) cur->bot[m-1] = bot[j];
		    continue;
		}
		if (m >= SURF_MAXL) break;
		cur->top[m] = top[j]; cur->bot[m] = bot[j]; cur->mat[m] = rg[j];
		cur->nmat++;
	    }
	}
    }
}



/************************************************************************
 *									*
 *	get_mat() - This routine finds the material indices for a given	*
 *  surface point.							*
 *									*
 *  Original:	MEL	12/86						*
 *									*
 ************************************************************************/
get_mat( cur, angle )
struct surf_info *cur;
int angle;
{
    int j, k;
    float mval[2*MAXMAT], tf;
    int mat[2*MAXMAT], ti;
    int mnum;
    float x[3];

    get_edge(mval,mat,&mnum,Y_SLICE, 0.5*(cur->lft[0] + cur->rht[0]) );

    /*order from top to bottom each material*/
    for(j = 0; j < mnum; j+=2) {
	if ( mval[j] > mval[j+1] ) {
	    /*swap them*/
	    ti = mat[j+1];  mat[j+1] = mat[j];   mat[j] = ti;
	    tf = mval[j+1]; mval[j+1] = mval[j]; mval[j] = tf;
	}
    }

    /*order the pairs of materials*/
    for(j = 0; j < mnum-2; j+=2) {
	for(k = j+2; k < mnum; k+=2) {
	    if ( mval[k] < mval[j] ) {
		/*swap them*/
		ti = mat[k];  mat[k] = mat[j];   mat[j] = ti;
		tf = mval[k];  mval[k] = mval[j];   mval[j] = tf;
		ti = mat[k+1];  mat[k+1] = mat[j+1];   mat[j+1] = ti;
		tf = mval[k+1];  mval[k+1] = mval[j+1];   mval[j+1] = tf;
	    }
	}
    }

    if ( angle ) {
	switch( mode ) {
	case ONED :
	    x[0] = mval[0] / tr[1][1];
	    break;
	default :
	    x[0] = cur->top[0] * tr[1][0] + mval[0] * tr[1][1];
	    break;
	}

	for( j = 1; j < mnum; j++ )
	    mval[j] = (mval[j] - mval[0]) / tr[0][0] + x[0];
	mval[0] = x[0];
    }

    /*load the material offsets*/
    for(cur->nmat = j = 0; j < mnum; j+= 2) {
	cur->top[cur->nmat] = mval[j];
	cur->bot[cur->nmat] = mval[j+1];
	cur->mat[cur->nmat] = mat[j];
	cur->nmat++;
    }

}



/************************************************************************
 *									*
 *	free_surf() - This routine finds and orders a surface list	*
 *  for use in implantation.						*
 *									*
 *  Original:	MEL	12/86						*
 *									*
 ************************************************************************/
free_surf( v )
struct surf_info **v;
{
    struct surf_info *cur, *next;

    cur = *v;

    while( cur != NULL ) {
	next = cur->next;
	free( cur );
	cur = next;
    }
}


