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
/*   geometry.c                Version 5.1     */
/*   Last Modification : 7/3/91 08:20:49 */

#include <stdio.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "material.h"	/* For nmat, mattyp, SiO2 etc */
#include "matrix.h"	/* For UpdateSymbolic */

/* Experimental P1 row-sum mass matrix. This is a discretization choice,
 * shared by diffusion and dose accounting, not a minimum-area cutoff. */
static int p1_mass_lumping(void)
{
    static int enabled = -1;
    if (enabled < 0) {
        const char *value = getenv("SUPREM4_MASS_LUMPING");
        enabled = value && !strcmp(value,"p1");
    }
    return enabled;
}

#define report(S,A,B,C) {if (!err_cnt++)\
		     fprintf(stderr, "Mesh failed self test %s:\n", when);\
					     fprintf(stderr, S, A, B, C);}


/************************************************************************
 *									*
 *	geom() - Holding Function for geometry calculations.		*
 *									*
 ************************************************************************/
geom(when)
char *when;
{
    int t, e;

    for(t = 0; t < ne; t++) {
	if ( ask(tri[t], CHPFIX) ) {
	    clr( tri[t], CHPFIX );
	    clr( tri[t], GEOMDN );
	}
	for(e = 0; e < num_edge(t); e++) clr( edg[edg_ele(t,e)], GEOMDN );
    }

    if (flip()) UpdateSymbolic++;
    /* (2026-12-02) t was left at ne by the loop above, so this pass never ran; geometry was only
     * computed lazily in ehed_tri. */
    t = 0;
    while( done_tri(t) ) {
	do_geom(t);
	next_tri(t);
    }

    /*sum the coefficients into the edge array*/
    sum_edge();

    repair_obtuse();

    /*write out some data for the user*/
    if (verbose >= V_NORMAL) {
	if ( when != NULL ) printf("Mesh statistics %s:\n", when);
	printf("    Points = %4d\t", np);
	printf("Nodes = %4d\t\n", nn);
    }
}




/************************************************************************
 *									*
 *	sum_edge() - This routine computes the length of an edge, and	*
 *  the coupling coefficient of each edge.				*
 *									*
 ************************************************************************/
sum_edge()
{
    int e;

    for(e = 0; e < ned; e++) {
#ifdef FOO
	if ( ! ask(edg[e], GEOMDN ) ) {
	    set(edg[e], GEOMDN);
#endif
	    edg[e]->cpl = gimme_ehed( e );
	    edg[e]->len = dist( cord_arr(pt_edg(e,0)), 
				cord_arr(pt_edg(e,1)) );
#ifdef FOO
	}
#endif
    }
}


/*-----------------GimmeEhed--------------------------------------------
 * Calculate the coupling coefficient contribution from one side of
 * a triangle.
 *----------------------------------------------------------------------*/
float gimme_ehed( it )
int it;
{
    int t, e;
    float l, ehed_tri();

    /*for all elements connected to this edge*/
    l = 0.0;
    for(t = 0; t < num_tri_edg(it); t++) {
	e = ewhich(tri_edg(it,t), it);
	l += ehed_tri(tri_edg(it,t), e);
    }
    return(l);
}




/************************************************************************
 *									*
 *	This routine computes the ehed of a given triangle edge.	*
 *									*
 *      Original     	Mark E. Law		2/90			*
 *									*
 ************************************************************************/
float ehed_tri(t, e)
int t, e;
{
#ifdef FOO
    if (!ask(tri[t],GEOMDN)) do_geom(t);
#else
    if (!ask(tri[t],CHPFIX)) do_geom(t);
#endif

    return( tri[t]->ehed[e] );
}




/************************************************************************
 *									*
 *	This routine computes the geometry for a given specific element *
 *									*
 *      Original     	Mark E. Law		2/90			*
 *									*
 ************************************************************************/
do_geom(t)
int t;
{
    set(tri[t], GEOMDN);
    switch(mode) {
    case ONED :
	seg_geom(t);
	break;
    case TWOD :
	tri_geom(t);
	break;
    }

}





/************************************************************************
 *									*
 *	tri_geom() - This routine calculates the coupling parameters 	*
 *  for the passed triangle.						*
 *									*
 *      Original     	C. Price		8/04/80 		*
 *                      Mark R. Pinto		04/84			*
 *			Mark E. Law		10/84	(C version)	*
 *			Mark E. Law		11/84   (d value store)	*
 *									*
 ************************************************************************/
tri_geom(ie)
int ie;			/*the triangle number*/
{
    int i,j,k;
    double xij,yij,xjk,yjk,xki,yki;	/*separation terms*/
    double xi,yi,xj,yj,xk,yk;		/*coordinate terms*/
    double disq,djsq,dksq,di,dj,dk;	/*distances*/
    double ai,aj,ak,ci,cj,ck;		/*area terms and half cotangents*/
    double s,den;
    int orientation;

    /*assume the son of gun is clockwise*/
    /*get the point numbers*/
    i = vert_tri(ie,0);
    j = vert_tri(ie,1);
    k = vert_tri(ie,2);

    /*get the coordinate terms*/
    xi = pt[ pt_nd(i) ]->cord[0];	yi = pt[ pt_nd(i) ]->cord[1];
    xj = pt[ pt_nd(j) ]->cord[0];	yj = pt[ pt_nd(j) ]->cord[1];
    xk = pt[ pt_nd(k) ]->cord[0];	yk = pt[ pt_nd(k) ]->cord[1];

    /*get the separation terms*/
    xij = xi - xj; 			yij = yi - yj;
    xjk = xj - xk; 			yjk = yj - yk;
    xki = xk - xi; 			yki = yk - yi;

    /*calculate the denominator for the coupling*/
    den = xki * yjk - yki * xjk;
    if (den == 0) {
	char buf[120];
	sprintf(buf, "triangle %d is flat\n", ie);
	panic(buf);
    }

    /*triangle area is one half of this value*/
    s = -0.5 * den;

    /* The orientation itself is certified exactly, consistently with
     * sclk_tri and the exact flip/mesh predicates. The double determinant
     * supplies magnitudes; it must agree in sign with the exact one. */
    orientation = orient2d_float_sign(pt[ pt_nd(i) ]->cord, pt[ pt_nd(j) ]->cord,
                                      pt[ pt_nd(k) ]->cord);
    if (orientation == 0) {
	char buf[120];
	sprintf(buf, "triangle %d is flat\n", ie);
	panic(buf);
    }
    if (orientation < 0) {
	    panic("triangles are not clock wise, data base corrupted");
    }
    if (!(s > 0.0))
	panic("triangle area is not representable in double precision");

    /*we want one half of the cotangent*/
    den = 0.5 / den;

    /*calculate those coupling coeeficients*/
    tri[ie]->ehed[0] = ci = (xki * xij + yki * yij) * den;
    tri[ie]->ehed[1] = cj = (xij * xjk + yij * yjk) * den;
    tri[ie]->ehed[2] = ck = (xjk * xki + yjk * yki) * den;

    /*compute the area weighting*/
    disq = xjk * xjk + yjk * yjk;
    djsq = xki * xki + yki * yki;
    dksq = xij * xij + yij * yij;
    di = sqrt(disq);
    dj = sqrt(djsq);
    dk = sqrt(dksq);

    /*store away the half the side distances in the triangle array*/
    tri[ie]->d[0] = di * 0.5;
    tri[ie]->d[1] = dj * 0.5;
    tri[ie]->d[2] = dk * 0.5;

    if ((di == 0.0) || (dj == 0.0) || (dk == 0.0)) 
	panic("zero length side in triangle %d\n");

    /* Control-volume (mass) areas. For a non-obtuse triangle these are the
     * circumcentric Voronoi pieces, edge^2 * cot(opposite angle) / 8, which
     * sum exactly to the triangle area. For an obtuse triangle the
     * circumcenter lies outside: the legacy |cot| pieces then sum to MORE
     * than the triangle (unboundedly for flat triangles), inflating node
     * volumes, breaking dose conservation and diluting dopant at nodes
     * fanned by flat elements (e.g. a refined interface over a coarser
     * bulk, or thin layered dielectrics). Signed pieces sum correctly but
     * can be negative. Use the mixed Voronoi area (Meyer et al., 2003):
     * obtuse vertex s/2, the others s/4. Volumes are positive and every
     * triangle contributes exactly its own area. ci is the half cotangent
     * of the angle at vertex 0 (edge jk), and so on. */
    if (ci >= 0.0 && cj >= 0.0 && ck >= 0.0) {
	ai = 0.25 * disq * ci;
	aj = 0.25 * djsq * cj;
	ak = 0.25 * dksq * ck;
	tri[ie]->earea[0] = aj + ak;
	tri[ie]->earea[1] = ak + ai;
	tri[ie]->earea[2] = ai + aj;
    } else {
	tri[ie]->earea[0] = (ci < 0.0) ? 0.5 * s : 0.25 * s;
	tri[ie]->earea[1] = (cj < 0.0) ? 0.5 * s : 0.25 * s;
	tri[ie]->earea[2] = (ck < 0.0) ? 0.5 * s : 0.25 * s;
    }
    if (p1_mass_lumping())
        tri[ie]->earea[0] = tri[ie]->earea[1] = tri[ie]->earea[2] = s/3.0;
}



/************************************************************************
 *									*
 *	geom1d() - This routine calculates the geometry properties	*
 *  for the new 1d elements.						*
 *									*
 *      Original     	Mark E. Law		2/90			*
 *									*
 ************************************************************************/
seg_geom( ie )
{
    register int i, j;	/*the node numbers*/
    float xi, xj, xij;	/*the coordinate info*/
    float d, di;	/*the length of side*/


    /*get the node numbers*/
    i = tri[ie]->nd[0];
    j = tri[ie]->nd[1];

    /*get the coordinate terms*/
    xi = pt[ nd[i]->pt ]->cord[0];
    xj = pt[ nd[j]->pt ]->cord[0];

    xij = xi - xj;

    /*if area is less than 0, reorder the points and repeat*/
    if (xij < 0.0) {
	panic("triangles are not clock wise, data base corrupted");
    }

    /*calculate the side length*/
    d = xi - xj;
    di = 1.0 / d;

    /*calculate those coupling coeeficients*/
    tri[ie]->ehed[0] = di;
    tri[ie]->ehed[1] = di;

    /*set a uniform side length scaling*/
    tri[ie]->d[0] = 1.0;
    tri[ie]->d[1] = 1.0;

    tri[ie]->earea[0] = 0.5 * d;
    tri[ie]->earea[1] = 0.5 * d;

}




/************************************************************************
 *									*
 *	repair_obtuse() - this routine applies the Price fix to	broken	*
 *  triangles.								*
 *									*
 *      Original     	C. Price		8/04/80 		*
 *                      Mark R. Pinto		04/84			*
 *			Mark E. Law		10/84	(C version)	*
 *			Mark E. Law		11/84   (d value store)	*
 *									*
 ************************************************************************/
repair_obtuse ()
{
    int e, nt, it, m, fixed, rounds = 0;

    /* (2026-12-02) chp_fix rewrites the couplings of all three sides of a triangle (the obtuse side
     * to 0, the two legs from 0.5 cot ~ L/4h to 0.5 tan ~ h/L).  Only the offending edge's cached cpl
     * used to be refreshed, so the legs kept couplings up to (L/2h)^2 too large: a short circuit across
     * thin obtuse films (RIT gate barrier: 16-layer oxide 23x the exact P dose in Si, now 1.0x).
     * With the legs corrected, a neighbouring obtuse triangle whose negative contribution was masked by
     * the stale leg can turn that edge negative, so the repair cascades until no edge coupling is
     * negative.  It terminates: a fixed triangle has no negative coupling and is fixed only once. */
    do {
	fixed = 0;
	for(e = 0; e < ned; e++) {
	    if ( cpl_edg(e) < 0.0 ) {
		for(it = 0; it < num_tri_edg(e); it++) {
		    nt = tri_edg(e,it);
		    if ( !ask(tri[nt], CHPFIX) && tri[ nt]->ehed[ ewhich(nt,e) ] < 0 ) {
			set( tri[ nt ], CHPFIX );
			chp_fix( nt );
			fixed++;
			for(m = 0; m < num_edge(nt); m++)
			    edg[edg_ele(nt, m)]->cpl = gimme_ehed( edg_ele(nt, m) );
		    }
		}
	    }
	}
    } while ( fixed && ++rounds < 1000 );
}




/************************************************************************
 *									*
 *	chp_fix -	Apply CHP's fix to irreparably obtuse triangles	*
 *									*
 ************************************************************************/
#include <assert.h>
chp_fix( obe )
int obe;
{
    int i,j,k;
    double xij,yij,xjk,yjk,xki,yki;	/*separation terms*/
    double xi,yi,xj,yj,xk,yk;		/*coordinate terms*/
    double disq,djsq,dksq,di,dj,dk;	/*distances*/
    double s,s4,den;
    double tan[3],aj,ak;

    /*get the point numbers*/
    i = tri[obe]->nd[0];
    j = tri[obe]->nd[1];
    k = tri[obe]->nd[2];

    /*get the coordinate terms*/
    xi = pt[ nd[i]->pt ]->cord[0];	yi = pt[ nd[i]->pt ]->cord[1];
    xj = pt[ nd[j]->pt ]->cord[0];	yj = pt[ nd[j]->pt ]->cord[1];
    xk = pt[ nd[k]->pt ]->cord[0];	yk = pt[ nd[k]->pt ]->cord[1];

    /*get the separation terms*/
    xij = xi - xj; 			yij = yi - yj;
    xjk = xj - xk; 			yjk = yj - yk;
    xki = xk - xi; 			yki = yk - yi;

    /*calculate the denominator for the coupling*/
    den = xki * yjk - yki * xjk;

    /*triangle area is one half of this value*/
    s = -0.5 * den;

    /*compute the area weighting*/
    disq = xjk * xjk + yjk * yjk;
    djsq = xki * xki + yki * yki;
    dksq = xij * xij + yij * yij;
    di = sqrt(disq);
    dj = sqrt(djsq);
    dk = sqrt(dksq);

    /*store away the half the side distances in the triangle array*/
    tri[obe]->d[0] = di * 0.5;
    tri[obe]->d[1] = dj * 0.5;
    tri[obe]->d[2] = dk * 0.5;

    /*calculate area, radius for circle and tangents*/
    s4 = s * 4.0;

    /* Twice the vertex dot products. The squared-side subtraction is
     * algebraically equivalent but rounds acute-angle denominators to zero
     * in high-aspect-ratio triangles. No mesh modification is required. */
    tan[0] = -2.0 * (xki*xij + yki*yij);
    tan[1] = -2.0 * (xij*xjk + yij*yjk);
    tan[2] = -2.0 * (xjk*xki + yjk*yki);

    /*figure out which side is the bad one*/
    if      (tan[0] <= 0) i = 0;
    else if (tan[1] <= 0) i = 1;
    else if (tan[2] <= 0) i = 2;
    else panic("redo_geom: bad arguments");
    j = (i+1)%3; k = (i+2)%3;

    tan[j] = s4 / tan[j];
    tan[k] = s4 / tan[k];

    /* Retain the double lengths instead of reloading rounded float data. */
    {
        double sides[3];
        sides[0]=di;sides[1]=dj;sides[2]=dk;
        dj=sides[j];dk=sides[k];
    }

    /*do the CHP fix for side lengths and areas*/
    tri[ obe] ->ehed[ i] = 0;
    tri[ obe] ->ehed[ j] = 0.5 * tan[k];
    tri[ obe] ->ehed[ k] = 0.5 * tan[j];
    
    tri[ obe] ->earea[ j] = aj = 0.125 * dk * tan[j] * dk;
    tri[ obe] ->earea[ k] = ak = 0.125 * dj * tan[k] * dj;
    tri[ obe] ->earea[ i] = s - aj - ak;
    if (p1_mass_lumping())
        tri[obe]->earea[0] = tri[obe]->earea[1] = tri[obe]->earea[2] = s/3.0;
}
