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
/*   implant.c                Version 5.1     */
/*   Last Modification : 7/3/91 12:08:47 */

#include <stdio.h>
#include <math.h>
#include <sys/times.h>

#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "material.h"
#include "implant.h"
#include "matrix.h"
#include "defect.h"
#include "expr.h"

/************************************************************************
 *									*
 *	implant( par, param ) - Implant calculates a simple gaussian 	*
 *  or a pearson model of an implant.					*
 *									*
 *  Original:	MEL	1/85						*
 *									*
 ************************************************************************/
/* total of solution sol over the mesh (concentration x node area, per cm width) */
static double implant_total(int sol)
{
    int ie, j;
    double t = 0;
    if (sol < 0) return 0;
    for (ie = 0; ie < ne; ie++)
	for (j = 0; j < num_vert(ie); j++) t += nd[tri[ie]->nd[j]]->sol[sol] * tri[ie]->earea[j];   /* 2 in one.dim */
    return t;
}

int implant( char * par, struct par_str *param )
{
    register int i, j;
    int imp, impa, ion, sol;
    int isol, vsol;
    int damage;
    double dose, energy;
    struct tms before, after;
    double ang;

    if( InvalidMeshCheck()) return -1;

    /*get the impurity number of the place to put the implant*/
    if (imp_select( param, &imp, &ion ) == -1) return(-1);
    sol = imptosol[imp];

    /*get the main descriptive values for the implant*/
    dose     = get_float( param, "dose" );
    energy    = get_float( param, "energy" );

    /*get the model type for this implant*/
    imp_dual = FALSE;
    if ( get_bool( param, "pearson" ) )
        imp_model = PEARS;
    else if ( get_bool( param, "gauss" ) )
	imp_model = GAUSS;
    else if ( get_bool( param, "dualpearson" ) ) {
	imp_model = PEARS;		/* two Pearson-IV components */
	imp_dual = TRUE;
    }
    imp_dose_now = dose;

    /*check for override of the model values*/
    if ( is_specified( param, "range" ) && is_specified( param, "std.dev" ) ) {
	override = TRUE;
	Rp     = get_float( param, "range" );
	delRp  = get_float( param, "std.dev" );
	Rgam   = get_float( param, "gamma" );
	Rkurt  = get_float( param, "kurtosis" );
    }
    else override = FALSE;

    /*dual Pearson: the deck may give the second component and the ratio*/
    override2 = FALSE;
    if ( imp_dual && override && is_specified( param, "ch.range" ) &&
	 is_specified( param, "ch.std.dev" ) && is_specified( param, "ratio" ) ) {
	override2 = TRUE;
	Rp2    = get_float( param, "ch.range" );
	delRp2 = get_float( param, "ch.std.dev" );
	Rgam2  = get_float( param, "ch.gamma" );
	Rkurt2 = get_float( param, "ch.kurtosis" );
	Rratio = get_float( param, "ratio" );
	if ( !(Rratio > 0.0) || Rratio > 1.0 ) {
	    fprintf(stderr, "ERROR: implant ratio must be in (0, 1]\n");
	    return -1;
	}
    }
    else if ( imp_dual && (is_specified( param, "ch.range" ) || is_specified( param, "ratio" )) ) {
	fprintf(stderr, "ERROR: dualpearson override needs range, std.dev, ch.range, ch.std.dev and ratio\n");
	return -1;
    }

    /*do a damage calculation??*/
    if ( is_specified( param, "damage" ) && get_bool( param, "damage" ) )
	damage = TRUE;
    else
	damage = FALSE;

    /*check out the angle of the implant*/
    double ang_in = 0.0;
    double base_rot = 0.0;
    int mult_rot = 1;
    if ( is_specified( param, "angle" ) )
	ang_in = get_float( param, "angle" ) * PI / 180.0;
    imp_tilt_deg = fabs(ang_in * 180.0 / PI);
    base_rot = is_specified( param, "rotation" ) ? get_float( param, "rotation" ) : 0.0;
    imp_rot_deg = base_rot;
    if ( is_specified( param, "mult.rot" ) )
	mult_rot = get_int( param, "mult.rot" );
    if ( mult_rot < 1 ) mult_rot = 1;
    /* rotation: azimuth of the beam from the simulation x axis (the device cut,
     * conventionally along <110>, so the same angle is the twist from the flat used by
     * the channeling tables).  The mesh is turned by the beam's in-plane angle. */
    ang = (base_rot != 0.0) ? atan( tan(ang_in) * cos(base_rot * PI / 180.0) ) : ang_in;

    /*get defects created*/
    if ( damage ) {

	if ( last_temp != 0.0 )
	    init_pseudo( last_temp );
	else
	    init_pseudo( 1173.0 );
	get_defaults( NULL );

	isol = imptosol[I];
	vsol = imptosol[V];
	damage_read = TRUE;
    }

    times(&before);
    {   /* dose check (2026-11-28): the gain of the implanted species must be close to
	 * dose x domain width; a mesh whose surface was coded as a reflecting wall took
	 * none of a 2e16 implant without any message */
	double before_dose = implant_total(sol);
	/* '+n' interstitials (plus.n, 2026-12-01): n excess interstitials per implanted ion at the
	 * implanted profile.  Above i311.thr (default 5e12 cm-2, Stolk et al. 1997: no {311} defects
	 * below) they are stored in {311} defects (I311, released in diffuse/Interst.c); below it they
	 * are free interstitials.  Si and poly only. */
	double plus_n = is_specified( param, "plus.n" ) ? get_float( param, "plus.n" ) : 0.0;
	double thr311 = is_specified( param, "i311.thr" ) ? get_float( param, "i311.thr" ) : 5e12;
	int nn0 = nn;
	double *snap = NULL;
	if ( plus_n > 0.0 ) {
	    int k;
	    snap = salloc( double, nn );
	    for ( k = 0; k < nn; k++ ) snap[k] = nd[k]->sol[sol];
	}
	{
	    int r;
	    double sub_dose = dose / (double)mult_rot;
	    for ( r = 0; r < mult_rot; r++ ) {
		double rot_r = base_rot + r * (360.0 / (double)mult_rot);
		double ang_r = (rot_r != 0.0) ? atan( tan(ang_in) * cos(rot_r * PI / 180.0) ) : ang_in;
		int ii, jj;
		ang = ang_r;
		imp_rot_deg = base_rot;
		if (do_implant( ion, ang_r, sub_dose, energy, damage, sol, isol, vsol ) < 0)
		    return -1;
		for ( ii = 0; ii < np; ii++ )
		    for ( jj = 0; jj < mode; jj++ )
			pt[ii]->cord[jj] = pt[ii]->cordo[jj];
	    }
	}
	if ( snap ) {
	    int k, ts;
	    if ( nn != nn0 ) {
		fprintf(stderr, "WARNING: plus.n: the mesh changed during the implant; no '+n' interstitials added\n");
	    } else {
		if ( dose >= thr311 ) {
		    if ( imptosol[I311] == -1 ) add_impurity( I311, 0.0, -1 );
		    ts = imptosol[I311];
		} else {
		    if ( last_temp != 0.0 ) init_pseudo( last_temp ); else init_pseudo( 1173.0 );
		    get_defaults( NULL );
		    damage_read = TRUE;
		    ts = imptosol[I];
		}
		for ( k = 0; k < nn; k++ ) {
		    double d = nd[k]->sol[sol] - snap[k];
		    if ( d > 0.0 && (nd[k]->mater == Si || nd[k]->mater == Poly) )
			nd[k]->sol[ts] += plus_n * d;
		}
	    }
	    free( snap );
	}
	if (mode == TWOD && dose > 0) {
	    /* expected: dose x the horizontal extent of the exposed surface that is not
	     * photoresist (SUPREM keeps no dopant in resist: a masked implant lands only in
	     * the windows) */
	    double got, want, open = 0;
	    int ie2, k;
	    for (ie2 = 0; ie2 < ne; ie2++) {
		if (mat_reg(reg_tri(ie2)) == PhRs) continue;
		for (k = 0; k < 3; k++)
		    if (tri[ie2]->nb[k] == EXPOSED) {
			int a = pt_nd(vert_tri(ie2, (k + 1) % 3)), b = pt_nd(vert_tri(ie2, (k + 2) % 3));
			open += fabs(pt[a]->cordo[0] - pt[b]->cordo[0]);
		    }
	    }
	    got = implant_total(sol) - before_dose;
	    want = dose * open;
	    if (want > 0 && got < 0.1 * want)
		fprintf(stderr, "ERROR: implant retained %.3g of the requested dose (%.3e of %.3e per cm width of open surface): no exposed surface?\n",
			got / want, got, want);
	    else if (want > 0 && got < 0.7 * want)
		fprintf(stderr, "WARNING: implant retained %.3g of the requested dose (%.3e of %.3e per cm width of open surface; thick masking oxide/field regions may under-sample shallow peaks)\n",
			got / want, got, want);
	}
    }
    times(&after);
    print_time("Implantation calculation", &before, &after);

    /*untranslate the mesh onto the new angle coordinates*/
    for(i = 0; i < np; i++) {
	for(j = 0; j < mode; j++) pt[i]->cord[j] = pt[i]->cordo[j];
    }

    /*initialize the active concentration*/
    switch(imp) {
    case As  :  impa = Asa;  break;
    case Sb  :  impa = Sba;  break;
    case B   :  impa = Ba;   break;
    case P   :  impa = Pa;   break;
    case iBe :  impa = iBea; break;
    case iMg :  impa = iMga; break;
    case iSe :  impa = iSea; break;
    case iSi :  impa = iSia; break;
    case iSn :  impa = iSna; break;
    case iGe :  impa = iGea; break;
    case iZn :  impa = iZna; break;
    case iG  :  impa = iGa;  break;
    default  :  impa = 0;    break;
    }

    /* mark the impurity as implanted */
    SET_FLAGS(imp, IMPLANTED_IMP);
    if (impa) {
	add_impurity( impa, 1.0, -1 );
	SET_FLAGS(impa, ACTIVE|IMPLANTED_IMP);
    }

    /*clean up the malloc space*/
    return(0);
}





/************************************************************************
 *									*
 *	imp_select( param ) - select sorts the solution position for the*
 *  implant card given.							*
 *									*
 *  Original:	MEL	12/85						*
 *  Mod 1:	SEH	02/92  Add GaAs elements			*
 *									*
 ************************************************************************/
int imp_select( struct par_str *param, int *imp, int *ion )
{
    int	 i, gaas, si;

    if ( get_bool( param, "silicon" ) ) {
	*ion = *imp = I;
    }
    else if ( get_bool( param, "arsenic" ) ) {
	*ion = *imp = As;
    }
    else if ( get_bool( param, "phosphorus" ) ) {
	*ion = *imp = P;
    }
    else if ( get_bool( param, "antimony" ) ) {
	*ion = *imp = Sb;
    }
    else if ( get_bool( param, "boron" ) ) {
	*ion = *imp = B;
    }
    else if ( get_bool( param, "bf2" ) ) {
	*imp = B;
	*ion = BF2;
    }
    else if ( get_bool( param, "cesium" ) ) {
	*ion = *imp = Cs;
    }
    else if ( get_bool( param, "beryllium" ) ) {
	*ion = *imp = iBe;
    }
    else if ( get_bool( param, "magnesium" ) ) {
	*ion = *imp = iMg;
    }
    else if ( get_bool( param, "selenium" ) ) {
	*ion = *imp = iSe;
    }
    else if ( get_bool( param, "isilicon" ) ) {
	*ion = *imp = iSi;
    }
    else if ( get_bool( param, "tin" ) ) {
	*ion = *imp = iSn;
    }
    else if ( get_bool( param, "germanium" ) ) {
	*ion = *imp = iGe;
    }
    else if ( get_bool( param, "zinc" ) ) {
	*ion = *imp = iZn;
    }
    else if ( get_bool( param, "carbon" ) ) {
	*ion = *imp = iC;
    }
    else if ( get_bool( param, "generic" ) ) {
	*ion = *imp = iG;
    }

    /*then add a new one*/
    add_impurity( *imp, 1.0e+5, -1 );

    return(0);
}
