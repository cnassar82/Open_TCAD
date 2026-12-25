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
#include "thin_film.h"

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

/************************************************************************
 *									*
 *	implant_damage() - amorphization by the implant (2026-12-09).	*
 *									*
 *  Adds f x Kinchin-Pease vacancies (sup4gs.dam, imp_damage.c) to the	*
 *  damage field DAM in silicon: the vacancy profile is implanted like	*
 *  a dopant, with the damage moments of every material and the dose	*
 *  x vacancies per ion (in silicon) x the room-temperature survival f	*
 *  of the ion.  Silicon at or above amorph.thr (material card) is	*
 *  amorphous: its dopant is inactive (stored active fields 0) until	*
 *  solid-phase epitaxial regrowth (diffuse/sper.c).  Off with		*
 *  amorph.thr = 0, for an ion the table lacks, or with dam.factor=0 on	*
 *  the implant card (dam.factor scales f).  				*
 *									*
 ************************************************************************/
/* amorphous silicon (DAM >= amorph.thr) holds its dopant inactive: stored active fields 0 */
static void amorphous_inactive( void )
{
    extern double amorph_thr;
    int i, q, ds = imptosol[DAM], imps[4];
    imps[0] = Asa; imps[1] = Pa; imps[2] = Sba; imps[3] = Ba;
    if ( ds < 0 || !(amorph_thr > 0.0) ) return;
    for ( i = 0; i < nn; i++ )
	if ( nd[i]->mater == Si && nd[i]->sol[ds] >= amorph_thr )
	    for ( q = 0; q < 4; q++ ) if ( imptosol[imps[q]] != -1 ) nd[i]->sol[imptosol[imps[q]]] = 0.0;
}

static int implant_damage( struct par_str *param, int ion, double dose, double energy, double ang_in,
			   double base_rot, int mult_rot, int required )
{
    extern double amorph_thr;
    double vac, rp, sig, gam, beta, lat, eff, ddose, n_am = 0.0;
    int r, i, k, ds, saved_dual = imp_dual, saved_over = override, saved_over2 = override2, rc = 0;
    int saved_model = imp_model;
    int lion = (ion == I) ? iSi : ion;

    if ( !(dose > 0.0) ) return 0;
    eff = dam_eff( lion );
    if ( is_specified( param, "dam.factor" ) ) eff *= get_float( param, "dam.factor" );
    if ( !(amorph_thr > 0.0) || !(eff > 0.0) ) {
	if ( required ) fprintf(stderr, "WARNING: implant: damage-only implant with the amorphization model off: nothing done\n");
	return 0;
    }
    if ( dam_lookup( lion, Si, energy, &vac, &rp, &sig, &gam, &beta, &lat ) != 0 ) {
	if ( required ) {
	    fprintf(stderr, "ERROR: implant: no damage data for this ion in %s\n", dam_table_name());
	    return -1;
	}
	return 0;
    }
    if ( mult_rot < 1 ) mult_rot = 1;
    if ( imptosol[DAM] == -1 ) add_impurity( DAM, 0.0, -1 );
    ds = imptosol[DAM];
    ddose = dose * vac * eff;
    /* the damage profile is a Pearson of the table's moments; imp_model is otherwise set only by the
     * implant's own path, which a damage-only implant (fluorine) skips: as the first implant of a run
     * it left imp_vert() returning an unset value (NaN damage) */
    imp_damage_mode = 1; imp_dual = 0; override = 0; override2 = 0; imp_model = PEARS;
    for ( r = 0; r < mult_rot && rc == 0; r++ ) {
	double rot_r = base_rot + r * (360.0 / (double)mult_rot);
	double ang_r = (rot_r != 0.0) ? atan( tan(ang_in) * cos(rot_r * PI / 180.0) ) : ang_in;
	imp_rot_deg = base_rot;
	if ( do_implant( ion, ang_r, ddose / (double)mult_rot, energy, FALSE, ds, -1, -1 ) < 0 ) rc = -1;
	for ( i = 0; i < np; i++ )
	    for ( k = 0; k < mode; k++ ) pt[i]->cord[k] = pt[i]->cordo[k];
    }
    imp_damage_mode = 0; imp_dual = saved_dual; override = saved_over; override2 = saved_over2; imp_model = saved_model;
    if ( rc < 0 ) {
	fprintf(stderr, "ERROR: implant: damage profile failed (%s)\n", dam_table_name());
	return -1;
    }
    /* damage is kept in silicon only */
    for ( i = 0; i < nn; i++ ) {
	if ( nd[i]->mater != Si ) nd[i]->sol[ds] = 0.0;
	else if ( nd[i]->sol[ds] >= amorph_thr ) n_am += 1.0;
    }
    printf("Implant damage: %.4g vacancies/ion x survival %.3g (%s); %d silicon nodes amorphous (amorph.thr %.3g cm-3)\n",
	   vac, eff, dam_table_name(), (int) n_am, amorph_thr);
    return 0;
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
    if ( ion == FLUORINE ) {   /* damage only */
	double ang_f = is_specified( param, "angle" ) ? get_float( param, "angle" ) : 0.0;
	imp_tilt_deg = fabs(ang_f);
	imp_rot_deg = is_specified( param, "rotation" ) ? get_float( param, "rotation" ) : 0.0;
	if ( get_bool( param, "montecarlo" ) ) {
	    struct mc_opts mco;
	    mco.n_ions     = is_specified( param, "n.ions" ) ? get_int( param, "n.ions" ) : 20000;
	    mco.amorphous  = is_specified( param, "amorphous" ) && get_bool( param, "amorphous" );
	    mco.seed       = is_specified( param, "mc.seed" ) ? get_int( param, "mc.seed" ) : 1;
	    mco.dyn_damage = !is_specified( param, "mc.damage" ) || get_bool( param, "mc.damage" );
	    mco.split      = !is_specified( param, "mc.split" ) || get_bool( param, "mc.split" );
	    mco.mult_rot   = is_specified( param, "mult.rot" ) ? get_int( param, "mult.rot" ) : 1;
	    mco.calc_iv    = 0;
	    mco.temp_K     = is_specified( param, "mc.temp" ) ? get_float( param, "mc.temp" ) : 300.0;
	    mco.tilt_deg   = ang_f;
	    mco.rot_deg    = imp_rot_deg;
	    mco.dam_factor = is_specified( param, "dam.factor" ) ? get_float( param, "dam.factor" ) : 1.0;
	    if ( do_mc_implant( ion, get_float( param, "dose" ), get_float( param, "energy" ),
				&mco, -1, -1, -1 ) < 0 )
		return -1;
	    amorphous_inactive();
	    return 0;
	}
	return implant_damage( param, ion, get_float( param, "dose" ), get_float( param, "energy" ),
			       ang_f * PI / 180.0, imp_rot_deg,
			       is_specified( param, "mult.rot" ) ? get_int( param, "mult.rot" ) : 1, 1 );
    }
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
    else if ( get_bool( param, "montecarlo" ) ) {
	imp_model = MONTE;
    }
    imp_dechannel = !is_specified( param, "dechannel" ) || get_bool( param, "dechannel" );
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
    /* Layer any thick exposed dielectric (e.g. a grown masking oxide left 1 element
     * thick under keep.grid) before the implant lands in it so dopant stopping in
     * the upper oxide cannot bridge directly to the silicon interface. */
    if ( mode == TWOD ) {
	const char *ol = getenv("SUPREM4_OXIDE_LAYERING");
	if ( !ol || (strcmp(ol, "0") != 0 && strcmp(ol, "off") != 0) ) {
	    double ox_dz = (oxide_grid > 0.0) ? (double)oxide_grid : 0.08e-4;
	    if ( ox_dz > 0.08e-4 ) ox_dz = 0.08e-4;
	    if ( ox_dz < 0.02e-4 ) ox_dz = 0.02e-4;
	    if ( dielectric_layer_conform( ox_dz ) > 0 ) {
		extern void geometry_core_reset(void);
		geom("after implant dielectric layering");
		geometry_core_reset();
		UpdateSymbolic++;
	    }
	}
    }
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
	    int r, ii, jj;
	    double sub_dose = dose / (double)mult_rot;
	    imp_cell_start();
	    if ( imp_model == MONTE ) {
		struct mc_opts mco;
		/* keep cordo synchronized with cord for downstream dose checks & untranslate */
		for ( ii = 0; ii < np; ii++ )
		    for ( jj = 0; jj < mode; jj++ )
			pt[ii]->cordo[jj] = pt[ii]->cord[jj];
		mco.n_ions     = is_specified( param, "n.ions" ) ? get_int( param, "n.ions" ) : 20000;
		mco.amorphous  = is_specified( param, "amorphous" ) && get_bool( param, "amorphous" );
		mco.seed       = is_specified( param, "mc.seed" ) ? get_int( param, "mc.seed" ) : 1;
		mco.dyn_damage = !is_specified( param, "mc.damage" ) || get_bool( param, "mc.damage" );
		mco.split      = !is_specified( param, "mc.split" ) || get_bool( param, "mc.split" );
		mco.mult_rot   = mult_rot;
		mco.calc_iv    = damage;
		mco.temp_K     = is_specified( param, "mc.temp" ) ? get_float( param, "mc.temp" ) : 300.0;
		mco.tilt_deg   = ang_in * 180.0 / PI;
		mco.rot_deg    = base_rot;
		mco.dam_factor = is_specified( param, "dam.factor" ) ? get_float( param, "dam.factor" ) : 1.0;
		if ( do_mc_implant( ion, dose, energy, &mco, sol, damage ? isol : -1, damage ? vsol : -1 ) < 0 ) {
		    if ( snap ) free( snap );
		    return -1;
		}
	    } else {
		for ( r = 0; r < mult_rot; r++ ) {
		    double rot_r = base_rot + r * (360.0 / (double)mult_rot);
		    double ang_r = (rot_r != 0.0) ? atan( tan(ang_in) * cos(rot_r * PI / 180.0) ) : ang_in;
		    ang = ang_r;
		    imp_rot_deg = base_rot;
		    if (do_implant( ion, ang_r, sub_dose, energy, damage, sol, isol, vsol ) < 0)
			return -1;
		    for ( ii = 0; ii < np; ii++ )
			for ( jj = 0; jj < mode; jj++ )
			    pt[ii]->cord[jj] = pt[ii]->cordo[jj];
		}
	    }
	}
	{   /* the averages keep the dose on any mesh, but elements much taller than the straggle spread the
	     * profile downwards: junctions 10 - 20 % too deep at 2 straggles, twice too deep at 6 */
	    double h, sig;
	    if ( imp_cell_resolution(&h, &sig) > 2.0 )
		fprintf(stderr, "WARNING: implant: the silicon elements are about %.3g nm tall where this implant stops, its straggle is %.3g nm. The dose is right, but the profile is spread too deep: put `regrid` before the implant (docs/meshing.md)\n",
			h * 1e3, sig * 1e3);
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
		    if ( d > 0.0 && nd[k]->mater == Si )
			nd[k]->sol[ts] += plus_n * d;
		}
	    }
	    free( snap );
	}
	if (mode == TWOD && dose > 0) {
	    /* expected: dose x the wafer width under the exposed surface, photoresist included (the
	     * total counts the dopant it stops).  Undersides of overhangs count against their tops:
	     * the extents are added with the direction of the edge around its triangle. */
	    double got, want, open = 0;
	    int ie2, k;
	    for (ie2 = 0; ie2 < ne; ie2++) {
		float *c[3];
		double turn;
		for (k = 0; k < 3; k++) c[k] = pt[pt_nd(vert_tri(ie2, k))]->cordo;
		turn = ((double)c[1][0] - c[0][0]) * ((double)c[2][1] - c[0][1]) -
		       ((double)c[1][1] - c[0][1]) * ((double)c[2][0] - c[0][0]);
		for (k = 0; k < 3; k++)
		    if (tri[ie2]->nb[k] == EXPOSED) {
			double dx = (double)c[(k + 2) % 3][0] - c[(k + 1) % 3][0];
			open += (turn > 0) ? dx : -dx;
		    }
	    }
	    open = fabs(open);
	    got = implant_total(sol) - before_dose;
	    want = dose * open;
	    if (want > 0 && got < 0.1 * want)
		fprintf(stderr, "ERROR: implant retained %.3g of the requested dose (%.3e of %.3e atoms per cm of depth): no exposed surface?\n",
			got / want, got, want);
	    /* every node takes the average over its volume (imp_cell.c), so the grid loses no dose */
	    else if (want > 0 && (got < 0.9 * want || got > 1.1 * want))
		fprintf(stderr, "WARNING: implant retained %.3g of the requested dose (%.3e of %.3e atoms per cm of depth): part of the ions passes the bottom or an open side of the structure\n",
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

    /* implant damage: amorphization (2026-12-09).  Monte Carlo deposits DAM directly. */
    if ( imp_model != MONTE ) {
	if ( implant_damage( param, ion, dose, energy, ang_in, base_rot, mult_rot, 0 ) < 0 ) return -1;
    }
    amorphous_inactive();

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
    else if ( get_bool( param, "fluorine" ) ) {
	/* damage only (pre-amorphization implant): fluorine is not kept as a species */
	*ion = FLUORINE;
	*imp = -1;
	return(0);
    }

    /*then add a new one*/
    add_impurity( *imp, 1.0e+5, -1 );

    return(0);
}
