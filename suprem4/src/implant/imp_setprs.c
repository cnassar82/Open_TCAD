/* date: 26 jun 85 (mje)
 *
 * "setprs" : Get Pearson-IV implantation constants.
 *	We hash the previous several requests.
 *
 * notes:
 *	o  Fix it so that the data array is not copied to the destination,
 *	   but we simple return a pointer to the static data in the hash
 *	   table (jun 30, mje)
 *
 * written: Michael Eldredge (jun 85)
 *
 * imp_setprs.c	5.1	7/3/91	12:08:43
 */

#include <math.h>
#include "constant.h"
#include "global.h"
#include "impurity.h"
#include "material.h"

#include "implant.h"

/* MAP Suprem-IV numbers to those of Suprem-III (which is how they are
 * stored in the implant range data file.
 */
#define S3_BF2  6

/* straggle of a distribution with independent depth (sig) and lateral (lat) spreads,
 * seen along a direction at angle a from the beam */
static double proj_sig(double a, double sig, double lat)
{
    return sqrt( cos(a)*cos(a) * sig*sig + sin(a)*sin(a) * lat*lat );
}

/* "setprs" : get Pearson constants for given ion/matterial/energy */
int
setprs(ion, mat, energy, cvals)
	int	 ion ;			/* implanting ion */
	int	 mat ;			/* matterial type */
	double	 energy ;		/* implantation energy */
	struct imp_info	 *cvals ;	/* implant information */
	{

	double	 rang, sigp, gam1, kurt, later ;
	int	 from_dual_table = 0 ;
	int	 ierr ;
	int	 ion4 = ion, mat4 = mat ;	/* SUPREM-IV numbers, before the table mapping */

	/* ---- start of setprs ---- */
	/*map the ion number into the data table numbers*/
	switch( ion ) {
	case B:
	case P:
	case As:
	case Sb:
	case iBe:
	case iMg:
	case iSe:
	case iSi:
	case iSn:
	case iGe:
	case iZn:
	case iC:
	case iG:
		break;
	case BF2:
		ion = S3_BF2;
		break;
	case I:
	case Cs:
		ion = -1;
		break;
	case FLUORINE:
		if ( imp_damage_mode ) break;
		return -1 ;
	default:
		return -1 ;
	}

	/* implant damage (2026-12-09): the vacancy profile's moments, at the beam's tilt by the
	 * projection below (no tilt table, no dual Pearson) */
	if ( imp_damage_mode ) {
	    double vac;
	    if ( dam_lookup(ion4 == I ? iSi : ion4, mat4, energy, &vac, &rang, &sigp, &gam1, &kurt, &later) != 0 )
		return -1;
	    goto have_moments;
	}

	/* The shipped tables were converted to SUPREM-IV material IDs
	 * in 1992 (file modification #4); the older header still lists
	 * SUPREM-III oxide=5.  The actual oxide data use SiO2=1.
	 */
	switch(mat) {
	case Si:
	case SiO2:
	case SiNi:
	case Poly:
	case Al:
	case GaAs:
	case Mo:	/* SRIM-2013 moments (sup4gs.imp material 11) */
		break;
	case OxNi:
		mat = SiNi;
		break;
	case PhRs:
		mat = SiNi;
		break;
	default:
		return -1;
	}

	/* Try the file, if we haven't been overridden */
	if ( override ) {
	    /* the deck sets the vertical moments; the lateral straggle still
	     * comes from the table (it was left uninitialized here before),
	     * or equals the vertical straggle when the table has no entry */
	    double r_, s_, g_, k_;
	    if ( fgtmom(ion,mat,energy,&r_,&s_,&g_,&k_,&later) < 0 ) later = delRp;
	    rang = Rp;
	    sigp = delRp;
	    gam1 = Rgam;
	    kurt = Rkurt;
	}
	else {
	    if ((ierr=fgtmom(ion,mat,energy,&rang,&sigp,&gam1,&kurt,&later))<0)
		return(ierr) ;		/* Error from range file */
	}

	/* Dual Pearson: component imp_comp.  Only crystalline silicon has a
	 * channeling component; in every other material both components use
	 * the single-Pearson moments above (so the components' sum there is
	 * the ordinary profile).  The deck override sets both components
	 * everywhere, like the single override. */
	if ( imp_dual ) {
	    if ( override2 ) {
		if ( imp_comp == 1 ) {
		    rang = Rp2; sigp = delRp2; gam1 = Rgam2; kurt = Rkurt2;
		}
	    }
	    else if ( mat4 == Si && !override ) {
		struct dual_rec d;
		if ( dual_lookup(ion4, energy, imp_dose_now, imp_tilt_deg, imp_rot_deg, &d) != 0 )
		    return -1;
		rang = d.rp[imp_comp]; sigp = d.sig[imp_comp];
		gam1 = d.gam[imp_comp]; kurt = d.kurt[imp_comp];
		later = d.lat[imp_comp];
		from_dual_table = 1;
	    }
	}

	have_moments:
	/* Tilted beam (2026-11-29).  The implant (pearson.c) gives a node the profile of
	 * its own depth along the in-plane beam direction e below its entry point, times
	 * a lateral weight across e; the mesh is turned by the in-plane angle
	 * p = atan(tan t cos r) (tilt t, rotation r from the cut).  The moments along e
	 * are set so that a flat wafer gets the vertical profile V(t) of a beam at tilt t
	 * and a mask edge the lateral spread S_x along the cut:
	 *     Rp_e = Rp_v / cos p,  dRp_e = dRp_v / cos p,  lat_e = S_x cos p.
	 * V(t) and the lateral spreads at tilt come from the tilt table where it has the
	 * ion and material (imp_tilt.c, ratios to normal incidence); otherwise from the
	 * normal-incidence moments projected as for independent depth and lateral
	 * spreads: Rp_v = Rp cos t, dRp_v^2 = cos^2 t dRp^2 + sin^2 t lat^2, and along
	 * the tilt plane / normal to it  S_tp^2 = sin^2 t dRp^2 + cos^2 t lat^2,
	 * S_n = lat.  The dual-Pearson silicon table holds moments along the beam taken
	 * from SIMS at tilt (vertical / cos t), so there V = moments x cos t, unmixed. */
	if ( imp_tilt_deg != 0.0 ) {
	    double t = imp_tilt_deg * PI / 180.0, r = imp_rot_deg * PI / 180.0;
	    double p = atan( tan(t) * cos(r) );
	    double rv, sv, stp, sn, sx;
	    struct tilt_factors tf;
	    if ( from_dual_table ) {
		rv = rang * cos(t); sv = sigp * cos(t); stp = later; sn = later;
	    }
	    else if ( !imp_damage_mode && imp_tilt_factors(ion4, mat4, energy, imp_tilt_deg, &tf) == 0 ) {
		rv = rang * tf.rp; sv = sigp * tf.sig;
		gam1 += tf.dgam; kurt += tf.dbeta;
		stp = later * tf.lat_tp; sn = later * tf.lat_n;
		if ( tf.tilt_used < fabs(imp_tilt_deg) ) {
		    /* above the table: continue with the projection from its last tilt */
		    double u = tf.tilt_used * PI / 180.0;
		    rv *= cos(t) / cos(u);
		    sv *= proj_sig(t, sigp, later) / proj_sig(u, sigp, later);
		    stp *= proj_sig(PI/2 - t, sigp, later) / proj_sig(PI/2 - u, sigp, later);
		}
	    }
	    else {
		rv = rang * cos(t);
		sv = proj_sig(t, sigp, later);
		stp = proj_sig(PI/2 - t, sigp, later);
		sn = later;
	    }
	    sx = sqrt( cos(r)*cos(r) * stp*stp + sin(r)*sin(r) * sn*sn );
	    rang = rv / cos(p);
	    sigp = sv / cos(p);
	    later = sx * cos(p);
	}

	/*We found the data, but before we leave, we munge it up a bit */

	/*Now use the range statistics to calulate the appropriate constants*/
	if ( imp_model == PEARS ) {
	    gtprs(rang, sigp, gam1, kurt, cvals) ;
	    cvals->vert[PRS_RP] = rang ;
	    cvals->lat[LATSIG] = later ;
	    cvals->lat[LATAREA] = sqrt(2.0 * PI) * later;

	    /* And use the Pearson constants to get the Area and Max depth */
	    cvals->maxz = rang + 1e3 * sigp;    /*initialize to huge depth*/
	    qpprs( PRS_DX, cvals->maxz, cvals ) ;
	}
	else if ( imp_model == GAUSS ) {
	    cvals->vert[GUS_RP]    = rang ;
	    cvals->lat[LATSIG] = later ;
	    cvals->lat[LATAREA] = sqrt(2.0 * PI) * later;
	    cvals->vert[GUS_SIG]   = sigp;
	    cvals->maxz = rang + 1e5 * sigp;    /*initialize to huge depth*/

	    /*figure out the max depth and the area*/
	    qpgauss(PRS_DX, cvals);
	}


	return(0) ;
	}

