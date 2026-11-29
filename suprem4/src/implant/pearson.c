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
/*   pearson.c                Version 5.1     */
/*   Last Modification : 7/3/91 12:08:51 */

#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "material.h"
#include "implant.h"

/************************************************************************
 *									*
 *	pearson( ion, back, dose, energy) - pearson calculates a 	*
 *  a pearson four model of a implantation of dose with energy of 	*
 *  impurity ion.							*
 *									*
 *  Original:	MEL	1/85						*
 *  Mod #  1:   Michael Eldredge 4/86,  Convert to use Pearson routines *
 *									*
 ************************************************************************/
do_implant( ion, angle, dose, energy, damage, sol, is, vs )
int ion;	/*the impurity number*/
double angle;	/*the implant angle*/
double dose;	/*the dose of the implant*/
double energy;	/*the energy of the implant*/
int damage;	/*calculate the damage profile*/
int sol;	/*storage location of implant*/
int is;		/*storage location of I defects*/
int vs;		/*storage location of V defects*/
{
    register int i, j, k, r;		/* every routine needs indices */
    static struct imp_info  Idat2[2][MAXREG];	/*per component, per region*/
    struct imp_info  *Idat;		/*the component being applied*/
    double cdose[2];			/*dose of each component*/
    int ncomp = 1, c;
    struct imp_info  *data ;		/* pointer to constants */
    struct surf_info *surf, *cur;
    double bias, dosofar;
    double	val;
    int rx, rm, mat, id, il;
    int *node_done;
    double q, evaluate();
    double depth, tp, bt;
    double l[MAXDIM];
    double maxlat = 0;
    double maxreach = 0;

    extern double prof_now(void);
    const int prof = getenv("SUPREM4_PROFILE") != NULL;
    double pt0 = prof ? prof_now() : 0, pt1 = 0, pt2 = 0;

    imp_cum_reset();

    /* dual Pearson: split the dose between the two components */
    cdose[0] = dose; cdose[1] = 0.0;
    if ( imp_dual ) {
	double ratio;
	struct dual_rec d;
	if ( override2 ) ratio = Rratio;
	else if ( dual_lookup(ion, energy, dose, imp_tilt_deg, imp_rot_deg, &d) == 0 ) {
	    ratio = d.ratio;
	    printf("Dual Pearson table: tilt %g deg, rotation %g deg (tabulated rotation %g deg)\n",
		   imp_tilt_deg, imp_rot_deg, d.rot_used);
	}
	else {
	    fprintf(stderr, "ERROR: implant aborted -- dualpearson: no table data for "
			    "ion=%d at %g keV, dose %g, tilt %g deg in %s\n",
			    ion, energy, dose, imp_tilt_deg, dual_table_name());
	    fprintf(stdout, "ERROR: implant aborted -- no dual-Pearson data "
			    "(ion=%d, %g keV). See stderr.\n", ion, energy);
	    return -1;
	}
	ncomp = 2;
	cdose[0] = ratio * dose;
	cdose[1] = (1.0 - ratio) * dose;
	printf("Dual Pearson: %.4g of the dose in the main component, %.4g in the channeling tail\n",
	       ratio, 1.0 - ratio);
    }

    /* for all used materials, get the implant data of every component */
    for(c = 0; c < ncomp; c++)
    for(r = 0; r < nreg; r++) {
	mat = mat_reg(r);
	imp_comp = c;
	Idat = Idat2[c];
	if (setprs(ion, mat, energy, &(Idat[r])) < 0) {
	    fprintf(stderr, "ERROR: implant aborted -- no Pearson moments for "
			    "ion=%d in material=%d at energy=%g keV.\n"
			    "       Check sup4gs.imp (or $IMPFILE / $SUP4IMPDATA "
			    "override) for the missing ion/material entry.\n"
			    "       The shipped tables use SUPREM-IV material codes.\n",
			    ion, mat, energy);
	    fprintf(stdout, "ERROR: implant aborted -- no Pearson moments for "
			    "ion=%d material=%d at %g keV. See stderr.\n",
			    ion, mat, energy);
	    return -1;
	}

	/* implant damage set up */
	if ( ((mat == Si) || (mat == Poly) || (mat == GaAs) ) && (damage) ) {
	    setdam(ion, energy, Idat[r].dam);
	}

	if ( Idat[r].lat[LATSIG] > maxlat ) maxlat = Idat[r].lat[LATSIG];
	{   /* reach: depth along the beam holding all but 1e-6 of this profile */
	    double z, q = 0, v0 = imp_vert(0.0, &Idat[r]), v1, need = (1.0 - 1e-6) * Idat[r].area * 1e4;
	    for (z = PRS_DX; z < Idat[r].maxz; z += PRS_DX) {
		v1 = imp_vert(z, &Idat[r]);
		q += 0.5 * (v0 + v1) * PRS_DX;
		v0 = v1;
		if (q >= need) break;
	    }
	    if ( z > maxreach ) maxreach = z;
	}

    }

    /* Dose is counted per unit wafer area.  The columns integrate the flux across
     * the beam, and a beam tilted by angle in the plane covers a wafer width w over
     * a beam width w cos(angle): the flux per beam width is dose / cos(angle). */
    if ( mode == TWOD )
	for(c = 0; c < ncomp; c++) cdose[c] /= cos(angle);

    /*compute a node to region mapping*/
    node_done = salloc(int, nn);

    /*initialize the surface structure information*/
    if ( prof ) pt1 = prof_now();
    make_surf( &surf, angle, maxlat, maxreach );
    if ( prof ) pt2 = prof_now();

    /*using the mode information, figure out the depth dimension*/
    if ( mode == ONED ) {
	id = 0;
	il = 1;
    }
    else {
	id = 1;
	il = 0;
    }

    /* For each component and vertical slice, compute the contribution.
     * Each component has its own equivalent-depth chain through a stack. */
    for(c = 0; c < ncomp; c++) {
    Idat = Idat2[c];
    if ( !(cdose[c] > 0.0) ) continue;
    for( cur = surf; cur != NULL; cur = cur->next ) {
	double cbias[SURF_MAXL], ulo, uhi, flft[MAXDIM], frht[MAXDIM];
	int live[SURF_MAXL];

	/*work out the material by material offsets*/
	if ( cur->nmat <= 0 ) continue;
	bias = cur->top[0];		/*location of material top*/
	dosofar = 0.0;

	/* the equivalent-depth chain: the offset of every layer of the column */
	for(rm = 0; rm < cur->nmat; rm++) {
	    data = &(Idat[cur->mat[rm]]);
	    live[rm] = ( dosofar <= cdose[c] );
	    if ( !live[rm] ) continue;
	    if ( dosofar != 0.0 ) {
		depth = (cur->bot[rm] - cur->top[rm]) * 1.0e4;
		bias = cur->top[rm] - zeqv(dosofar,cdose[c],PRS_DX,depth,data)*1e-4;
	    }
	    cbias[rm] = bias;
	    tp = (cur->top[rm] - bias) * 1.0e4;
	    bt = (cur->bot[rm] - bias) * 1.0e4;
	    dosofar += qeqv(tp, bt, cdose[c], PRS_DX, data );
	}

	/* Every node takes the profile of its own material, with the offset of the
	 * column's layer of that material that is nearest along the beam (2026-11-29),
 * after moving the stack along the surface to the node (below).
	 * Before, a node was served only when its depth along the beam fell inside the
	 * column's layer; with a tilted beam the interfaces are sloped across a column,
	 * and silicon beside a column just under a screen oxide lay above the column's
	 * own interface depth and got nothing from it: 30 deg through 10 nm oxide kept
	 * 50 % of the dose.  Nodes beyond 8 lateral straggles are skipped. */
	flft[0] = cur->lft[0]; frht[0] = cur->rht[0];
	flft[1] = frht[1] = 0.5 * (cur->lft[1] + cur->rht[1]);
	flft[2] = frht[2] = 0.0;
	ulo = (mode == TWOD) ? fmin(cur->lft[0], cur->rht[0]) - 8.0 * maxlat * 1e-4 : -1e30;
	uhi = (mode == TWOD) ? fmax(cur->lft[0], cur->rht[0]) + 8.0 * maxlat * 1e-4 :  1e30;
	for(rx = 0; rx < nreg; rx++) {
	    mat = mat_reg(rx);
	    for(rm = 0; rm < cur->nmat; rm++)
		if ( live[rm] && mat_reg(cur->mat[rm]) == mat ) break;
	    if ( rm == cur->nmat ) continue;            /* material not in this column */
	    for(j = 0; j < num_nd_reg(rx); j++) {
		double y, ysel, dist, best = 1e30;
		int bm = -1;
		i = nd_reg(rx, j);
		if ( mode == TWOD ) {
		    double u = pt[ nd[i]->pt ]->cord[il];
		    if ( u < ulo || u > uhi ) continue;
		}
		y = pt[ nd[i]->pt ]->cord[id];
		/* the column's stack belongs to its entry point; beside the column it
		 * is moved along the column's surface (slope m in the beam frame), which
		 * is exact for layers parallel to the surface */
		if ( mode == TWOD && cur->rht[0] > cur->lft[0] ) {
		    double m = (cur->rht[1] - cur->lft[1]) / (cur->rht[0] - cur->lft[0]);
		    ysel = y - m * (pt[ nd[i]->pt ]->cord[il] - 0.5 * (cur->lft[0] + cur->rht[0]));
		}
		else ysel = y;
		for(rm = 0; rm < cur->nmat; rm++) {
		    if ( !live[rm] || mat_reg(cur->mat[rm]) != mat ) continue;
		    dist = (ysel < cur->top[rm]) ? cur->top[rm] - ysel :
			   (ysel > cur->bot[rm]) ? ysel - cur->bot[rm] : 0.0;
		    if ( dist < best ) { best = dist; bm = rm; }
		}
		if ( bm < 0 ) continue;
		data = &(Idat[cur->mat[bm]]);
		/* depth along the beam below the moved entry point; the lateral weight is
		 * the column's beam-normal width.  For layers parallel to the surface
		 * every column then gives the node the same depth, and the weights sum
		 * to one: the dose is conserved at any tilt. */
		l[0] = ysel - cbias[bm];
		l[1] = pt[ nd[i]->pt ]->cord[il];
		l[2] = pt[ nd[i]->pt ]->cord[2];
		val = evaluate(l,flft,frht,data)*cdose[c]/data->area;
		nd[i]->sol[sol] += val;
	    }
	}
    }/*of foreach vertical slice */
    }/*of foreach component */

    if ( prof ) {
	int ncol = 0;
	for( cur = surf; cur != NULL; cur = cur->next ) ncol++;
	fprintf(stderr, "[implant-profile] setup %.3f s, columns %.3f s, nodes %.3f s: %d columns, %d nodes, %d components, reach %.3g um, lateral %.3g um\n",
		pt1 - pt0, pt2 - pt1, prof_now() - pt2, ncol, nn, ncomp, maxreach, maxlat);
    }
    free_surf( &surf );
    free(node_done);

    return 0;	/* all ok */
}

