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
/*   active.c                Version 5.1     */
/*   Last Modification : 7/3/91 10:49:53 */

#include <stdio.h>
#ifndef CONVEX
#include <math.h>
#else
#include <fastmath.h>
#endif
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "defect.h"
#include "diffuse.h"
#include "material.h"
#include "plot.h"
#include "device.h"

/************************************************************************
 *									*
 *	poly_activation() - electrically active limit of a dopant in	*
 *  polysilicon (2026-11-30).						*
 *									*
 *  SUPREM-IV activates dopant in poly exactly as in silicon (the	*
 *  single-crystal solid solubility).  In poly a large part segregates	*
 *  to the grain boundaries and is electrically inactive: the CMOS161	*
 *  gate C-V (UCB/ERL M05/15 Fig. 10) and poly sheet resistance need	*
 *  ~2e19 cm-3 active in an n+ gate holding 1.2e20.  The limit L	*
 *  (<impurity> act.poly=, cm-3; 0 = off, the default) caps the active	*
 *  value in poly nodes with the solid-solubility form of the silicon	*
 *  models (b = 0.9): g(x) = x below L, L - p ln p + p ln(x - bL)	*
 *  above, p = (1 - b) L; g and g' are continuous at L.  Derivatives	*
 *  follow by the chain rule.						*
 *									*
 ************************************************************************/
double poly_act_limit[MAXIMP];

/************************************************************************
 *									*
 *	transient_activation() - activation kinetics (2026-11-30).	*
 *									*
 *  With <impurity> act.tau.0 > 0, the active concentration does not	*
 *  jump to its solid-solubility value: above act.thresh (cm-3; below	*
 *  it dopant becomes substitutional at once) it relaxes from the	*
 *  stored active field of the previous time step with		*
 *  tau = act.tau.0 exp(act.tau.E / kT):				*
 *	a = a_prev + (a_eq - a_prev) (1 - exp(-dt / tau)).		*
 *  Freshly implanted dopant is inactive (the implant does not raise	*
 *  the stored active field), so short anneals of high-dose implants	*
 *  activate partially, as the CMOS161 / CMOS180 S/D sheet		*
 *  resistances after the 5 s RTA show.  Deactivation follows the	*
 *  same kinetics (no instant deactivation in short low-T steps).	*
 *  act_dt is the time elapsed since the stored state at each		*
 *  evaluation (time.c: 0 for the old state, the stage length for	*
 *  the TR stage, the full step for BDF2 and the comparison solve),	*
 *  so every stage relaxes from the same stored state consistently.	*
 *  act_kinetic = 0 (outside time stepping) leaves the equilibrium.	*
 *  Off by default (act.tau.0 = 0).					*
 *									*
 ************************************************************************/
double act_tau0[MAXIMP], act_tauE[MAXIMP], act_thresh[MAXIMP];
double cl_ac = 0.0, cl_fac = 1.0, cl_n = 0.0;   /* boron TED clustering: capture radius (cm; 0 = off), C_enh / n_i,
						   interstitials bound per clustered B */
double cl_mmax = 0.0, cl_sh = 1.0e4, cl_kex = 0.0;   /* interstitials bound per clustered B: cl.mmax S / (S + cl.sh),
						   exchanged at rate cl.kex (1/s; 0 = local equilibrium) -- Mannino 2000 */
double act_dt = 0.0;
int act_kinetic = 0;
static double *aeq_old[MAXIMP];     /* equilibrium active at the stored state of the current step */
static int aeq_n[MAXIMP], aeq_nn[MAXIMP];

int active_sol_of( int imp )
{
    switch ( imp ) {
    case As: return imptosol[Asa];
    case P:  return imptosol[Pa];
    case B:  return imptosol[Ba];
    case Sb: return imptosol[Sba];
    default: return -1;
    }
}

static void transient_activation( int imp, int j, int simple, float temp, double **chem, double **active )
{
    double tau, g, th, a_eq, prev, a;
    int i, ja = active_sol_of( imp ), ks[3], k;

    if ( act_tau0[imp] <= 0.0 || !act_kinetic || ja < 0 ) return;
    tau = act_tau0[imp] * exp( act_tauE[imp] / (kb * temp) );
    g = act_dt > 0.0 ? 1.0 - exp( -act_dt / tau ) : 0.0;
    th = act_thresh[imp];
    ks[0] = j; ks[1] = imptosol[V]; ks[2] = imptosol[Psi];
    /* (2026-12-02, operator split) The relaxation is done once per time step, not inside Newton.  The
     * old-state evaluation of each step (act_dt = 0, time.c) stores the equilibrium active value a_old;
     * every later evaluation of that step uses the cap frozen from the stored state,
     *     cap = th + s_prev + (s_old - s_prev) g,   s = max(active - th, 0),
     * which no longer depends on the Newton iterate.  Activating nodes (s_prev <= s_old) take
     * a = smooth-min(a_eq(C), cap) (softplus, width 1 % of cap): smooth, slope 1 below the cap.
     * Deactivating nodes (s_prev > s_old) keep their inactive fraction: a = cap C / C_old.
     * The earlier in-Newton forms (sharp, then softplus split with a moving cap) stalled Newton in the
     * CMOS161 PMOS TEOS anneal (BF2 LDD boron ~1e19-5e19, m56 teos_test: 75 rejected steps / 4 min). */
    if ( act_dt == 0.0 ) {
	if ( aeq_n[imp] < nn ) { free( aeq_old[imp] ); aeq_n[imp] = nn + 1000; aeq_old[imp] = (double *) calloc( aeq_n[imp], sizeof(double) ); }
	for(i = 0; i < nn; i++) aeq_old[imp][i] = active[j][i];
	aeq_nn[imp] = nn;
    }
    for(i = 0; i < nn; i++) {
	double f, w, u, sp, cap, cold, s_prev, s_old, aold;
	if ( mat_nd(i) != Si ) continue;   /* poly: act.poly (poly_activation) */
	a_eq = active[j][i];
	prev = nd[i]->sol[ja];
	aold = (aeq_nn[imp] == nn && aeq_old[imp] != NULL) ? aeq_old[imp][i] : a_eq;
	s_prev = prev > th ? prev - th : 0.0;
	s_old = aold > th ? aold - th : 0.0;
	cap = th + s_prev + (s_old - s_prev) * g;
	if ( s_prev > s_old ) {                              /* deactivating: frozen inactive fraction */
	    cold = nd[i]->sol[j];
	    f = cold > 0.0 ? cap / cold : 0.0;
	    if ( f > 1.0 ) f = 1.0;
	    a = f * chem[j][i];
	    active[j][i] = a;
	    if ( !simple )
		for(k = 0; k < 3; k++)
		    if ( ks[k] >= 0 && dact[j][ks[k]] != NULL && (k == 0 || ks[k] != j) )
			dact[j][ks[k]][i] = (k == 0) ? f : 0.0;
	    continue;
	}
	w = 0.01 * cap + 1.0;   /* + 1 cm-3: a zero cap (act.thresh 0) gave 0/0 */
	u = (cap - a_eq) / w;
	sp = u > 40.0 ? cap - a_eq : (u < -40.0 ? 0.0 : w * log1p( exp(u) ));
	a = cap - sp;                                        /* smooth min(a_eq, cap) */
	f = u > 40.0 ? 1.0 : (u < -40.0 ? 0.0 : 1.0 / (1.0 + exp(-u)));
	if ( a > chem[j][i] ) a = chem[j][i];
	if ( a < 0.0 ) a = 0.0;
	active[j][i] = a;
	if ( !simple && f != 1.0 )
	    for(k = 0; k < 3; k++)
		if ( ks[k] >= 0 && dact[j][ks[k]] != NULL && (k == 0 || ks[k] != j) )
		    dact[j][ks[k]][i] *= f;
    }
}

/************************************************************************
 *									*
 *	boron_clusters() - TED clustering of boron (2026-12-01).	*
 *									*
 *  Clustered boron is its own immobile pseudo species BCL; the boron	*
 *  solution stays the total, and the active (flux-carrying) boron is	*
 *  capped at total - BCL, so clusters neither move nor re-activate.	*
 *  Under an interstitial supersaturation S = I/I* > 1 the unclustered	*
 *  boron u above C_enh = cl.fac x n_i clusters (Stolk et al. 1997 eq.	*
 *  6b; Cowern et al. 1990): du/dt = -4 pi a_c D_B (u^2 - C_enh^2),	*
 *  D_B = (Dix + Dip p/ni) Fi (S - 1) (interstitial-driven part, zero	*
 *  at equilibrium), integrated exactly over the			*
 *  time elapsed since the stored state (act_dt, as the activation	*
 *  kinetics); otherwise clusters dissolve with boron's act.tau.	*
 *  Interstitials bound in clusters (cl.n per B) are taken out of the	*
 *  interstitial balance in diffuse/Interst.c.				*
 *									*
 ************************************************************************/
double *bcl_dI = NULL;      /* d BCL / d I at each node (Jacobian of the interstitial binding, diffuse/Interst.c) */
static int bcl_dI_n = 0;

static void boron_clusters( int j, int simple, float temp, double **chem, double **active )
{
    int i, jc = imptosol[BCL], is_I = imptosol[I], k, ks[3];
    double c, Fi, Dix, Dip, tau;

    if ( cl_ac <= 0.0 || jc < 0 || is_I < 0 || !act_kinetic ) return;
    c = cl_fac * Ni(Si);
    Fi = impur[B].constant[Si][5][IS_IMPLANTED(B)];
    Dix = impur[B].constant[Si][1][IS_IMPLANTED(B)] * exp( -impur[B].constant[Si][2][IS_IMPLANTED(B)] / (kb * temp) );
    Dip = impur[B].constant[Si][3][IS_IMPLANTED(B)] * exp( -impur[B].constant[Si][4][IS_IMPLANTED(B)] / (kb * temp) );
    tau = act_tau0[B] > 0.0 ? act_tau0[B] * exp( act_tauE[B] / (kb * temp) ) : 1e30;
    if ( bcl_dI_n < nn ) { free( bcl_dI ); bcl_dI = (double *) calloc( nn + 1000, sizeof(double) ); bcl_dI_n = nn + 1000; }
    ks[0] = j; ks[1] = imptosol[V]; ks[2] = imptosol[Psi];
    for(i = 0; i < nn; i++) {
	double tot, stored, S, u0, u, cl, fdu = 1.0;
	bcl_dI[i] = 0.0;
	if ( mat_nd(i) != Si ) { chem[jc][i] = 0.0; continue; }
	tot = chem[j][i]; stored = nd[i]->sol[jc]; if ( stored < 0.0 ) stored = 0.0;
	if ( stored > tot ) stored = tot;
	S = chem[is_I][i] / equil[is_I][i];
	u0 = tot - stored;
	if ( S > 1.0 && u0 > c && act_dt > 0.0 ) {
	    /* the interstitial-driven part of D_B: continuous, zero at equilibrium (S = 1) */
	    double DB = (Dix + Dip / noni[i]) * Fi * (S - 1.0);
	    double E = exp( -2.0 * 4.0 * PI * cl_ac * DB * c * act_dt );
	    double q = (u0 - c) / (u0 + c) * E;
	    u = c * (1.0 + q) / (1.0 - q);
	    fdu = (2.0 * c / ((1.0 - q) * (1.0 - q))) * (2.0 * c * E / ((u0 + c) * (u0 + c)));
	    /* d BCL / d I through S in D_B (exact derivative of the closed form) */
	    bcl_dI[i] = (2.0 * c / ((1.0 - q) * (1.0 - q))) * q * (2.0 * c * 4.0 * PI * cl_ac * act_dt)
			* (Dix + Dip / noni[i]) * Fi / equil[is_I][i];
	    cl = tot - u;
	} else {
	    cl = stored * exp( -act_dt / tau );
	    u = tot - cl;
	}
	chem[jc][i] = cl;
	if ( active[j][i] > u ) {
	    active[j][i] = u;
	    if ( !simple )
		for(k = 0; k < 3; k++)
		    if ( ks[k] >= 0 && dact[j][ks[k]] != NULL )
			dact[j][ks[k]][i] = (k == 0) ? fdu : 0.0;
	}
    }
}

static void poly_activation( int imp, int j, int simple, double **active )
{
    const double b = 0.90, L = poly_act_limit[imp];
    double p, a, x, g;
    int i, k, ks[3];

    if ( L <= 0.0 ) return;
    p = (1.0 - b) * L;
    a = L - p * log( p );
    ks[0] = j; ks[1] = imptosol[V]; ks[2] = imptosol[Psi];
    for(i = 0; i < nn; i++) {
	if ( nd[i]->mater != Poly ) continue;
	x = active[j][i];
	if ( x <= L ) continue;
	active[j][i] = a + p * log( x - b * L );
	if ( !simple ) {
	    g = p / ( x - b * L );
	    for(k = 0; k < 3; k++)
		if ( ks[k] >= 0 && dact[j][ks[k]] != NULL && (k == 0 || ks[k] != j) )
		    dact[j][ks[k]][i] *= g;
	}
    }
}


/************************************************************************
 *									*
 *	active() - This routine computes the active concentration and	*
 * the electron concentration at the passed node.			*
 *									*
 * Original:	7/87							*
 *									*
 ************************************************************************/
get_active( simple, temp, chem, net, dnet, active, equil, dequ )
int simple;
float temp;
double **chem;		/*the solution values to use in calculation*/
double *net;		/*the net active concentration*/
double **dnet;		/*partial of the active concentration*/
double **active;	/*the active substitutional concentrations*/
double **equil;		/*the equilibrium concentration*/
double **dequ;		/*the equilibrium concentration*/
{
    register int i, j, r, imp, mat;
    double Vt = kb * temp;
    int vsol = imptosol[V];
    int isol = imptosol[I];
    int psol = imptosol[Psi];

    /*zero the net doping and calculate the n/ni*/
    if ( IS_PSEUDO( Psi ) ) {
	for(i = 0; i < nn; i++) {
	    net[i] = 0.0;
	    noni[i] = exp( chem[psol][i] / Vt );
	}
    }
    else {
	for(i = 0; i < nn; i++) {
	    if ( IS_SEMI( mat_nd(i) ) ) {
		noni[i] = exp( chem[psol][i] / Vt );
		net[i] = - Ni(nd[i]->mater) * (noni[i] - 1 / noni[i]);
		dnet[psol][i] = - Ni(nd[i]->mater) * (noni[i] + 1 / noni[i]) / Vt ;
	    }
	    else {
		net[i] = 0.0;
		dnet[psol][i] = 0.0;
		noni[i] = 1.0;
	    }
	}
    }

    /*compute equilibrium values*/
    get_Cstar( I, nn, temp, noni, equil[isol], dequ[isol] );
    get_Cstar( V, nn, temp, noni, equil[vsol], dequ[vsol] );

    /*compute the non clustered concentration of the dopants*/
    for( j = 0; j < n_imp; j++ ) {
	imp = soltoimp[j];
	if ( impur[imp].active != NULL )  {
	    impur[imp].active( simple, nn, temp, chem, active, equil, noni );
	    poly_activation( imp, j, simple, active );
	    transient_activation( imp, j, simple, temp, chem, active );
	    if ( imp == B ) boron_clusters( j, simple, temp, chem, active );

	    if ( !simple ) {
		if ( imp == As ) {
		    /*$dir no_recurrence*/
		    for(i = 0; i < nn; i++) {
			net[i] += active[j][i];
			dnet[j][i] = dact[j][j][i];
			dnet[vsol][i] += dact[j][vsol][i];
			dnet[psol][i] += dact[j][psol][i];
		    }
		}
		else {
		    /*$dir no_recurrence*/
		    if (IS_ACCEPTOR(imp)) {
			for(i = 0; i < nn; i++) {
			    net[i] -= active[j][i];
			    dnet[j][i] = -dact[j][j][i];
			}
		    } else {
			for(i = 0; i < nn; i++) {
			    net[i] += active[j][i];
			    dnet[j][i] =  dact[j][j][i];
			}
		    }
		}
	    }
	    else {
		/*$dir no_recurrence*/
		if (IS_ACCEPTOR(imp)) {
		    for(i = 0; i < nn; i++) net[i] -= active[j][i];
		} else {
		    for(i = 0; i < nn; i++) net[i] += active[j][i];
		}
	    }
	}
    }
    gaas_act(temp, net);
}

gaas_act(temp, net)
float temp;
double *net;		/*the net active concentration*/
{
    int r, mat;
    register int i,j;
    double a0, a1, b0, b1, n;
    float string_to_real();

    fmacro("T", temp, "%12e");
    for(r = 0; (r < nreg); r++) {

	mat = mat_reg(r);
	if ( (act_a[mat][0] != NULL) && (act_b[mat][0] != NULL) ) {
	    a0 = string_to_real( act_a[mat][0], -1.0);
	    if (a0 < 0) return;
	    b0 = string_to_real( act_b[mat][0], -1.0);
	    if (b0 < 0) return;
	}
	else {
	    a0 = b0 = 0.0;
	}
	if ( (act_a[mat][1] != NULL) && (act_b[mat][1] != NULL) ) {
	    a1 = string_to_real( act_a[mat][1], -1.0);
	    if (a1 < 0) return;
	    b1 = string_to_real( act_b[mat][1], -1.0);
	    if (b1 < 0) return;
	}
	else {
	    a1 = b1 = 0.0;
	}
	if ( (a0 == 0.0) && (a1 == 0.0) ) continue;
	for(j = 0; j < num_nd_reg(r); j++) {
	    i = nd_reg(r, j);
	    n = net[i];
	    if ( (n > 0) && a0 )      net[i] = a0 * n / ( 1.0 + n / b0 );
	    else if ( (n < 0) && a1 ) net[i] = a1 * n / ( 1.0 + n / b1 );
	}
    }
    umacro("T");
}



#ifdef OLDCODE
/************************************************************************
 *									*
 *	compute_sub - This routine computes the substitutional portion	*
 * of each dopant given the pairing rates with defects.			*
 *									*
 * Original:	7/87							*
 *									*
 ************************************************************************/
compute_sub( nv, temp, chem, active, dsub, net, dnet )
int nv;
float temp;
double **chem;
double **active;
double **dsub;
double *net;
double **dnet;
{
    register int i, j;
    register int imp;
    register int mat;
    int isol = imptosol[I];
    int vsol = imptosol[V];
    int psol = imptosol[Psi];
    double sg, sign[MAXCHG];
    double ifr, vfr, pifr, pvfr;
    double den, den2;

    /*for all impurities*/
    for(i = 0; i < n_imp; i++) {
	imp = soltoimp[i];
	if (impur[imp].active == NULL ) continue;
	sg = (IS_ACCEPTOR(imp))?(-1.0):(1.0);
	sign[N] = sg;
	sign[M] = sg - 1.0;
	sign[D] = sg - 2.0;
	sign[R] = sg + 1.0;

	/*$dir no_recurrence*/
	for(j = 0; j < nv; j++) {
	    mat = nd[j]->mater;

	    /*compute the terms needed for the substitutional portion*/
	    ifr = Ichg[N][j] * Kcpl(I,mat,imp,N) + Ichg[M][j] * Kcpl(I,mat,imp,M) +
		  Ichg[D][j] * Kcpl(I,mat,imp,D) + Ichg[R][j] * Kcpl(I,mat,imp,R);
	    pifr = pIchg[N][j] * Kcpl(I,mat,imp,N) + pIchg[M][j] * Kcpl(I,mat,imp,M) +
		   pIchg[D][j] * Kcpl(I,mat,imp,D) + pIchg[R][j] * Kcpl(I,mat,imp,R);

	    vfr = Vchg[N][j] * Kcpl(V,mat,imp,N) + Vchg[M][j] * Kcpl(V,mat,imp,M) +
		  Vchg[D][j] * Kcpl(V,mat,imp,D) + Vchg[R][j] * Kcpl(V,mat,imp,R);
	    pvfr = pVchg[N][j] * Kcpl(V,mat,imp,N) + pVchg[M][j] * Kcpl(V,mat,imp,M) +
		   pVchg[D][j] * Kcpl(V,mat,imp,D) + pVchg[R][j] * Kcpl(V,mat,imp,R);

	    den = 1.0 + ifr * chem[isol][j] + vfr * chem[vsol][j];

	    /*compute appropriate derivitives of the substitutional portion*/
	    dact[i][i][j]    = dsub[i][j] / den;
	    den2 = den * den;
	    dact[i][isol][j] = - active[i][j] * ifr / den2;
	    dact[i][vsol][j] = - active[i][j] * vfr / den2;
	    dact[i][psol][j] = - active[i][j] * 
				 (pifr*chem[isol][j] + pvfr*chem[vsol][j]) / den2;

	    /*compute the substitutional portion*/
	    active[i][j] /= den;

	    /*compute how much of this is charged...*/
	    ifr = sign[N] * Ichg[N][j] * Kcpl(I,mat,imp,N) + 
		  sign[M] * Ichg[M][j] * Kcpl(I,mat,imp,M) +
		  sign[D] * Ichg[D][j] * Kcpl(I,mat,imp,D) + 
		  sign[R] * Ichg[R][j] * Kcpl(I,mat,imp,R);
	    pifr = sign[N] * pIchg[N][j] * Kcpl(I,mat,imp,N) + 
		   sign[M] * pIchg[M][j] * Kcpl(I,mat,imp,M) +
		   sign[D] * pIchg[D][j] * Kcpl(I,mat,imp,D) + 
		   sign[R] * pIchg[R][j] * Kcpl(I,mat,imp,R);

	    vfr = sign[N] * Vchg[N][j] * Kcpl(V,mat,imp,N) + 
		  sign[M] * Vchg[M][j] * Kcpl(V,mat,imp,M) +
		  sign[D] * Vchg[D][j] * Kcpl(V,mat,imp,D) + 
		  sign[R] * Vchg[R][j] * Kcpl(V,mat,imp,R);
	    pvfr = sign[N] * pVchg[N][j] * Kcpl(V,mat,imp,N) + 
		   sign[M] * pVchg[M][j] * Kcpl(V,mat,imp,M) +
		   sign[D] * pVchg[D][j] * Kcpl(V,mat,imp,D) + 
		   sign[R] * pVchg[R][j] * Kcpl(V,mat,imp,R);

	    net[j] += active[i][j] * (sg + ifr * chem[isol][j] + vfr * chem[vsol][j]);

	    /*compute appropriate derivitives of the charged portion*/
	    den = sg + ifr * chem[isol][j] + vfr * chem[vsol][j];
	    dnet[i][j]    += dact[i][i][j] * den;
	    dnet[isol][j] += dact[i][isol][j] * den;
	    dnet[vsol][j] += dact[i][vsol][j] * den;
	    dnet[psol][j] += dact[i][psol][j] * den;

	    dnet[isol][j] += active[i][j] * ifr;
	    dnet[vsol][j] += active[i][j] * vfr;
	    dnet[psol][j] += active[i][j] * (pifr * chem[isol][j] + pvfr * chem[vsol][j]);

	}
    }
}
#endif
	
