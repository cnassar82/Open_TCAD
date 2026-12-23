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
/* Meyer (1971) Phys. Stat. Sol. (b) 44, 253 Table 1 reduced multiple-scattering half-angle. */
static double meyer_tilde_theta(double tau)
{
    static const double t_tab[] = {0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0};
    static const double v_tab[] = {0.015, 0.038, 0.095, 0.26, 0.52, 1.00, 2.18, 3.85, 6.70, 13.5};
    int k;
    if (tau <= 0.0) return 0.0;
    if (tau <= t_tab[0]) return v_tab[0] * pow(tau / t_tab[0], 1.3);
    for (k = 0; k < 9; k++) {
	if (tau <= t_tab[k + 1])
	    return v_tab[k] * pow(tau / t_tab[k], log(v_tab[k + 1] / v_tab[k]) / log(t_tab[k + 1] / t_tab[k]));
    }
    return v_tab[9] * pow(tau / t_tab[9], 0.68);
}

/* Amorphous screen-layer angular dechanneling survival fraction (Lindhard + Meyer 1971).
 * Returns 1.0 for bare Si (no overlying amorphous layer before Si along the beam), so bare-Si
 * dual-Pearson profiles remain bit-identical to the tabulated SIMS fits.  Through amorphous
 * screen films (SiO2, Si3N4, Poly, resist, ...), small-angle nuclear scattering broadens the
 * beam by psi_ms; the fraction surviving inside the Lindhard critical angle psi_crit retains
 * the crystalline dual-Pearson response while (1 - f_surv) enters with the amorphous single-
 * Pearson (sup4gs.imp) moments.  Off-axis tilts (e.g. 7 deg) transition smoothly from <100>
 * axial psi_c to planar critical angle (0.35 * psi_c). */
static double screen_dechannel_surv(int ion, double energy_keV, double tilt_deg, const struct surf_info *cur)
{
    double z1, e_eff_eV, d_si = 5.431, a_si, psi1, psi_ax, psi_pl, psi_crit, t_rad;
    double tau = 0.0, z_num = 0.0, a_num = 0.0, t_tot_A = 0.0;
    double z_eff, a_eff, psi_ms, sig;
    int rm, saw_si = 0;

    if (energy_keV <= 0.0) return 1.0;
    switch (ion) {
	case B:   z1 = 5.0;  e_eff_eV = energy_keV * 1e3; break;
	case BF2: z1 = 5.0;  e_eff_eV = energy_keV * 1e3 * (11.0 / 49.0); break;
	case P:   z1 = 15.0; e_eff_eV = energy_keV * 1e3; break;
	case As:  z1 = 33.0; e_eff_eV = energy_keV * 1e3; break;
	case Sb:  z1 = 51.0; e_eff_eV = energy_keV * 1e3; break;
	default:  return 1.0;
    }

    for (rm = 0; rm < cur->nmat; rm++) {
	int m = mat_reg(cur->mat[rm]);
	double t_A, zt, nt, atf, dtau;
	if (m == Si) { saw_si = 1; break; }
	t_A = (cur->bot[rm] - cur->top[rm]) * 1.0e8; /* cm -> Angstrom along beam */
	if (t_A <= 0.0) continue;
	switch (m) {
	    case SiO2: zt = 10.39; nt = 0.066; break;  /* SiO2: sqrt((14^2+2*8^2)/3), 6.6e22 /cm3 */
	    case SiNi:
	    case OxNi: zt = 10.61; nt = 0.098; break;  /* Si3N4: 9.8e22 atoms/cm3 */
	    case Poly: zt = 14.00; nt = 0.050; break;  /* Poly-Si: 5.0e22 /cm3 */
	    case PhRs: zt =  6.00; nt = 0.080; break;  /* Photoresist */
	    default:   zt = 10.39; nt = 0.066; break;
	}
	atf = 0.4685 / sqrt(pow(z1, 2.0 / 3.0) + pow(zt, 2.0 / 3.0));
	dtau = PI * atf * atf * nt * t_A;
	tau += dtau;
	z_num += dtau * zt;
	a_num += dtau * atf;
	t_tot_A += t_A;
    }
    if (!saw_si || tau <= 1e-12 || t_tot_A <= 0.0) return 1.0;

    z_eff = z_num / tau;
    a_eff = a_num / tau;
    a_si = 0.4685 / sqrt(pow(z1, 2.0 / 3.0) + pow(14.0, 2.0 / 3.0));
    psi1 = sqrt(2.0 * z1 * 14.0 * 14.3996 / (e_eff_eV * d_si));
    psi_ax = sqrt((sqrt(3.0) * a_si / (d_si * sqrt(2.0))) * psi1);
    psi_pl = 0.35 * psi_ax;
    t_rad = fabs(tilt_deg) * PI / 180.0;
    psi_crit = psi_pl + (psi_ax - psi_pl) * exp(-(t_rad * t_rad) / (psi_ax * psi_ax));

    psi_ms = (z1 * z_eff * 14.3996 / (e_eff_eV * a_eff)) * meyer_tilde_theta(tau);
    sig = psi_ms / sqrt(2.0 * log(2.0));
    if (sig <= 1e-12) return 1.0;
    return 1.0 - exp(-0.5 * (psi_crit * psi_crit) / (sig * sig));
}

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
    static struct imp_info  Idat2[3][MAXREG];	/*per component, per region (2: amorphous Si)*/
    struct imp_info  *Idat;		/*the component being applied*/
    double cdose[3];			/*nominal dose of each component*/
    double dual_ratio = 1.0;
    double beam_dose = dose;
    int ncomp = 1, c, dechannel_on = 0;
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

    /* dual Pearson: split the dose between the two components (+ amorphous fallback for screen layers) */
    cdose[0] = dose; cdose[1] = 0.0; cdose[2] = 0.0;
    if ( imp_dual ) {
	double ratio;
	struct dual_rec d;
	const char *de_env = getenv("SUPREM4_DECHANNEL");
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
	dual_ratio = ratio;
	dechannel_on = !override2 && !override && !(de_env && de_env[0] == '0');
	ncomp = dechannel_on ? 3 : 2;
	cdose[0] = ratio * dose;
	cdose[1] = (1.0 - ratio) * dose;
	cdose[2] = 0.0;
	printf("Dual Pearson: %.4g of the dose in the main component, %.4g in the channeling tail\n",
	       ratio, 1.0 - ratio);
    }

    /* for all used materials, get the implant data of every component */
    for(c = 0; c < ncomp; c++) {
    int saved_dual = imp_dual;
    if ( c == 2 ) imp_dual = 0;   /* amorphous single-Pearson (sup4gs.imp) for screen-dechanneled fraction */
    for(r = 0; r < nreg; r++) {
	mat = mat_reg(r);
	imp_comp = (c < 2) ? c : 0;
	Idat = Idat2[c];
	if (setprs(ion, mat, energy, &(Idat[r])) < 0) {
	    imp_dual = saved_dual;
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
	    if ( setdam(ion, energy, Idat[r].dam) ) {
		fprintf(stderr, "ERROR: implant: the damage parameter has data for boron, phosphorus, arsenic and\n"
				"       antimony only (ion=%d). Remove damage from this implant card.\n", ion);
		return -1;
	    }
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
    imp_dual = saved_dual;
    }

    /* Dose is counted per unit wafer area.  The columns integrate the flux across
     * the beam, and a beam tilted by angle in the plane covers a wafer width w over
     * a beam width w cos(angle): the flux per beam width is dose / cos(angle). */
    if ( mode == TWOD ) {
	beam_dose = dose / cos(angle);
	for(c = 0; c < ncomp; c++) cdose[c] /= cos(angle);
    }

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
    if ( !dechannel_on && !(cdose[c] > 0.0) ) continue;
    for( cur = surf; cur != NULL; cur = cur->next ) {
	double cbias[SURF_MAXL], ulo, uhi, flft[MAXDIM], frht[MAXDIM];
	double col_dose;
	int live[SURF_MAXL];

	/*work out the material by material offsets*/
	if ( cur->nmat <= 0 ) continue;
	if ( dechannel_on ) {
	    double f_surv = screen_dechannel_surv(ion, energy, imp_tilt_deg, cur);
	    double w = (c == 0) ? (f_surv * dual_ratio)
	             : (c == 1) ? (f_surv * (1.0 - dual_ratio))
	                        : (1.0 - f_surv);
	    col_dose = beam_dose * w;
	} else {
	    col_dose = cdose[c];
	}
	if ( !(col_dose > 0.0) ) continue;
	bias = cur->top[0];		/*location of material top*/
	dosofar = 0.0;

	/* the equivalent-depth chain: the offset of every layer of the column */
	for(rm = 0; rm < cur->nmat; rm++) {
	    data = &(Idat[cur->mat[rm]]);
	    live[rm] = ( dosofar <= col_dose );
	    if ( !live[rm] ) continue;
	    if ( dosofar != 0.0 ) {
		depth = (cur->bot[rm] - cur->top[rm]) * 1.0e4;
		bias = cur->top[rm] - zeqv(dosofar,col_dose,PRS_DX,depth,data)*1e-4;
	    }
	    cbias[rm] = bias;
	    tp = (cur->top[rm] - bias) * 1.0e4;
	    bt = (cur->bot[rm] - bias) * 1.0e4;
	    dosofar += qeqv(tp, bt, col_dose, PRS_DX, data );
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
		 * is exact for layers parallel to the surface.  On a steep sidewall
		 * (|dy| > |dx| in the wafer frame, e.g. a photoresist or gate wall),
		 * the underlying layers are not parallel to the wall and |m| can reach
		 * cot(angle) >> 1, which would shift nearby nodes by microns along the
		 * beam; fall back to the horizontal wafer slope -tan(angle) there. */
		if ( mode == TWOD && cur->rht[0] > cur->lft[0] ) {
		    double du = cur->rht[0] - cur->lft[0];
		    double dv = cur->rht[1] - cur->lft[1];
		    double ca = cos(angle), sa = sin(angle);
		    double dx_w = du * ca - dv * sa;
		    double dy_w = du * sa + dv * ca;
		    double m = (fabs(dy_w) > fabs(dx_w)) ? -tan(angle) : (dv / du);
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
		val = evaluate(l,flft,frht,data)*col_dose/data->area;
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

