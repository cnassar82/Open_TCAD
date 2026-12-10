/*************************************************************************
 *									 *
 *     Copyright c 1984 The board of trustees of the Leland Stanford 	 *
 *                      Junior University. All rights reserved.		 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of Stanford University. *
 *									 *
 *************************************************************************/
/*   Boron.c                Version 5.1     */
/*   Last Modification : 7/3/91 10:49:37 */


#include <stdio.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "matrix.h"
#include "material.h"
#include "diffuse.h"

/*definitions for impurity constants as a function of material*/
		/*pre exp constant with neutral V*/
#define Dix0(M)	impur[B].constant[M][1][IS_IMPLANTED(B)]
		/*exp constant with neutral V*/
#define DixE(M)	impur[B].constant[M][2][IS_IMPLANTED(B)]
		/*pre exp constant with neg V*/
#define Dip0(M)	impur[B].constant[M][3][IS_IMPLANTED(B)]
		/*exp constant with neg V*/
#define DipE(M)	impur[B].constant[M][4][IS_IMPLANTED(B)]
		/*fractional interstitialcy*/
#define Fi(M)	impur[B].constant[M][5][IS_IMPLANTED(B)]

/*definitions of the segregation coefficients as a function of material*/
#define Seg0(M1, M2) 	impur[B].seg[SEG0][M1][M2]
#define SegE(M1, M2) 	impur[B].seg[SEGE][M1][M2]
#define Trn0(M1, M2) 	impur[B].seg[TRN0][M1][M2]
#define TrnE(M1, M2) 	impur[B].seg[TRNE][M1][M2]

extern double predep_gas_transport(int, int, int, double);

/*solid solubility data*/
static double Bsolid[2][100];
static int Bssmax;


/************************************************************************
 *									*
 *	This file contains definitions of the Boron routines.  It 	*
 *  includes the routine to calculate diffusion coefficients, the one	*
 *  to calculate any coupling terms between species, and the one to	*
 *  to calculate the boundary condition terms for the Boron.		*
 *  Provided the user does not want to change the parameters or access	*
 *  other data, they should be able to modify these extensively without *
 *  any harm to the convergence or solution techniques.			*
 *  									*
 *  Several data base access routines are defined in the file species.c	*
 *  to make it easier for the user to implement routines and get at	*
 *  other data.								*
 *									*
 ************************************************************************/


/************************************************************************
 *									*
 *	Bdiff_coeff(temp, noni, inter, vacan) - This routine returns	*
 *  the boron diffusivity as a function of temperature, n/ni, 	*
 *  interstitial and vacancy concentrations.				*
 *									*
 *  Original:	MEL	1/85						*
 *  Revised:	MEL	3/86	(multiple materials)			*
 *									*
 ************************************************************************/
double Bdiff_coeff(temp, new, equil, noni, idf, vdf, iprt, vprt)
float temp;		/*temperature*/
double **new;		/*the current concentration set*/
double **equil;		/*the equilibrium concentration set*/
double *noni;		/*the scaled electron concentration*/
double *idf;		/*the interstitial diffusivity*/
double *vdf;		/*the vacancy diffusivity*/
double *iprt;		/*the partial of the interstitial diffusivity*/
double *vprt;		/*the partial of the vacancy diffusivity*/
{
    register int i;
    int mat;
    double Dix[MAXMAT];
    double Dip[MAXMAT];
    double diff, part, Vt = kb * temp;

    /*first calculate the fixed stuff*/
    for(i = 0; i < MAXMAT; i++) {
	Dix[i] = Dix0(i) * exp ( - DixE(i) / (kb * temp) );
	Dip[i] = Dip0(i) * exp ( - DipE(i) / (kb * temp) );
    }

    for(i = 0; i < nn; i++) {
	mat = nd[i]->mater;

	/*calculate the total diffusivity*/
	diff = Dix[mat] + Dip[mat] / noni[i];
	part = - Dip[mat] / (noni[i] * Vt);

	idf[i] = Fi( mat ) * diff;
	vdf[i] = (1.0 - Fi( mat )) * diff;

	iprt[i] = Fi( mat ) * part;
	vprt[i] = (1.0 - Fi( mat )) * part;
    }

}



/* Three-phase boron interface trapping at Si/SiO2 (mirrors Phosphorus.c P_trap_time):
 *   Oh & Ward, IEDM 1998, 509 (enhanced Lau model), on when trap.h.0 > 0:
 *     d sigma/dt = h [ C (1 - (1 - r) sigma/smax) - r (Cmax/smax) sigma ],
 *     h = trap.h.0 exp(-trap.h.E/kT), r = trap.r.0 exp(+trap.r.E/kT),
 *     Cmax = trap.cmax.0 exp(-trap.cmax.E/kT).
 *   Langmuir equilibrium / relaxation form when trap.h.0 == 0:
 *     sigma_eq = smax * C / (C + ch), ch = trap.ch.0 exp(-trap.ch.E/kT). */
double b_trap_max = 0.0, b_trap_ch0 = 1.0e17, b_trap_chE = 0.0, b_trap_k = 0.0;
double b_trap_h0 = 0.0, b_trap_hE = 1.75, b_trap_r0 = 4.0e-3, b_trap_rE = 0.37, b_trap_cmax0 = 3.0e18, b_trap_cmaxE = 1.0;

void B_trap_time( sol, rhsnm, cs )
int sol;
double *rhsnm;
struct call_str *cs;
{
    int i, k, bt = imptosol[BTRP];
    double *L, ch, e, c1, c2 = 0.0, c3 = 0.0, gam;
    if ( bt < 0 ) return;
    L = (double *) calloc( nn, sizeof(double) );
    for ( k = 0; k < bcnum; k++ ) {
	int m0 = bval[k].mat[0], m1 = bval[k].mat[1];
	if ( m0 == Si && m1 == SiO2 ) L[bval[k].nx[0]] += bval[k].cpl;
	else if ( m1 == Si && m0 == SiO2 ) L[bval[k].nx[1]] += bval[k].cpl;
    }
    ch = b_trap_ch0 * exp( -b_trap_chE / (kb * cs->temp) );
    e = b_trap_k > 0.0 ? exp( -b_trap_k * cs->new_del ) : 0.0;
    if ( cs->type == TR ) c1 = 2.0 / cs->new_del;
    else if ( cs->type == BE ) c1 = 1.0 / cs->new_del;
    else {
	gam = cs->old_del / ( cs->new_del + cs->old_del );
	c1 = (2.0 - gam) / cs->new_del;
	c2 = (1.0 / gam) / cs->new_del;
	c3 = ((1.0 - gam) * (1.0 - gam) / gam) / cs->new_del;
    }
    for ( i = 0; i < nn; i++ ) {
	double C, seq, dseq, s0, sn, ds;
	if ( L[i] <= 0.0 || nd[i]->mater != Si ) { cs->new[bt][i] = 0.0; continue; }
	C = cs->new[sol][i] > 0.0 ? cs->new[sol][i] : 0.0;
	s0 = (cs->type == BDF) ? cs->mid[bt][i] : cs->old[bt][i];
	if ( b_trap_h0 > 0.0 ) {
	    double kT = kb * cs->temp, h = b_trap_h0 * exp( -b_trap_hE / kT ), r = b_trap_r0 * exp( b_trap_rE / kT );
	    double cmax = b_trap_cmax0 * exp( -b_trap_cmaxE / kT ), den, Bk, eb, dt = cs->new_del;
	    if ( r > 1.0 ) r = 1.0;
	    den = (1.0 - r) * C + r * cmax;
	    Bk = h * den / b_trap_max; eb = exp( -Bk * dt );
	    seq = b_trap_max * C / den;
	    dseq = b_trap_max * r * cmax / (den * den);
	    sn = seq + (s0 - seq) * eb;
	    ds = (1.0 - eb) * dseq + (s0 - seq) * (-dt * eb) * h * (1.0 - r) / b_trap_max;
	}
	else {
	    seq = b_trap_max * C / (C + ch);
	    dseq = b_trap_max * ch / ((C + ch) * (C + ch));
	    sn = seq + (s0 - seq) * e;
	    ds = (1.0 - e) * dseq;
	}
	cs->new[bt][i] = sn;
	a[sol][sol][i] += c1 * L[i] * ds;
	if ( cs->type == BDF )
	    rhs[sol][i] -= c1 * L[i] * sn - c2 * L[i] * cs->mid[bt][i] + c3 * L[i] * cs->old[bt][i];
	else
	    rhs[sol][i] -= c1 * L[i] * ( sn - cs->old[bt][i] );
    }
    for ( rhsnm[sol] = 0.0, i = 0; i < nn; i++ ) rhsnm[sol] += rhs[sol][i] * rhs[sol][i];
    if ( getenv("SUPREM4_TRAP_DIAG") ) {
	int nl = 0; double sl = 0, dose = 0, smax = 0;
	for ( i = 0; i < nn; i++ ) if ( L[i] > 0 && nd[i]->mater == Si ) { nl++; sl += L[i]; dose += L[i] * cs->new[bt][i]; if ( cs->new[bt][i] > smax ) smax = cs->new[bt][i]; }
	fprintf( stderr, "[btrap] type %d dt %.3g T %.1f bcnum %d Si/SiO2 nodes %d length %.4g cm trapped %.4g per cm (max sigma %.3g) C_h %.3g\n",
		 cs->type, cs->new_del, cs->temp - 273.15, bcnum, nl, sl, dose, smax, ch );
    }
    free( L );
}

Bboundary( bval )
struct bound_str *bval;
{
    Ptboundary( B, bval );
}

Gaboundary( bval )
struct bound_str *bval;
{
    Ptboundary( Ga, bval );
}


/************************************************************************
 *									*
 *	Bboundary - This routine handles the computation of the 	*
 *  boron boundary conditions at node i and solutions j and k.  The 	*
 *  time step is delta and the temperature is temp.  Vel is the 	*
 *  velocity of the boundary.						*
 *									*
 *  Original:	MEL	1/85						*
 *									*
 ************************************************************************/
Ptboundary( imp, bval )
int imp;
struct bound_str *bval;
{
    double f;
    double h,m;
    int sol;		/*the solution location of antimony*/
    int row0 = bval->loc[0][0];
    int row1 = bval->loc[1][1];
    int cp0  = bval->loc[0][1];
    int cp1  = bval->loc[1][0];
    int mat0 = bval->mat[0];
    int mat1 = bval->mat[1];
    float temp = bval->temp;

    sol = imptosol[imp];

    /*calculate the transport terms*/
    m = Seg0(mat0,mat1) * exp ( - SegE(mat0, mat1) / (kb * temp) );
    h = sqrt( m ) * Trn0(mat0,mat1) * exp ( - TrnE(mat0, mat1) / (kb * temp) );
    h = predep_gas_transport( B, mat0, mat1, h );   /* fixed surface during a predeposition */
    /* a pair of materials with no segregation data (Seg.0 = 0, e.g. TiSi2 against the
     * gas) has no transport across it; the terms below divide by m (2026-11-29) */
    if ( !(m > 0.0) || !(h > 0.0) ) return(0);

    /*material 1 side derivative of segregation terms*/
    f = h * bval->cpl;
    left_side(row0, sol, f);
    a[sol][sol][cp1] -= f;

    /*material 2 side derivative of segregation terms*/
    f = h * bval->cpl / m;
    left_side(row1, sol, f);
    a[sol][sol][cp0] -= f;

    /*right hand side of segregation terms*/
    f = bval->cpl * h * ( bval->conc[0] - bval->conc[1] / m );
    right_side(row0, sol, bval->rhs, -f);
    right_side(row1, sol, bval->rhs, f);

    /*compute the moving boundary flux - if required*/
    if ( (bval->dela[0] != 0.0) && (mat1 == SiO2) ) {
	a[sol][sol][row0]  -= bval->dela[0];
	a[sol][sol][cp1]   += bval->dela[0];
	f = bval->dela[0] * bval->conc[0];
	right_side( row0, sol, bval->rhs, f );
	right_side( row1, sol, bval->rhs, -f );
    }
    if ( (bval->dela[1] != 0.0) && (mat0 == SiO2) ) {
	a[sol][sol][row1]  -= bval->dela[1];
	a[sol][sol][cp0]   += bval->dela[1];
	f = bval->dela[1] * bval->conc[1];
	right_side( row1, sol, bval->rhs, f );
	right_side( row0, sol, bval->rhs, -f );
    }

    /*if either side is gas, disallow any update*/
    if ( mat0 == GAS ) {
	clear_row(row0, sol);
	left_side (row0, sol, 1.0);
    }
    if ( mat1 == GAS ) {
	clear_row(row1, sol);
	left_side (row1, sol, 1.0);
    }
}

Bactive( simple, nn, temp, chem, act, equil, noni )
int simple;
int nn;
float temp;
double **chem;
double **act;
double **equil;
double *noni;
{
    Ptypeactive( B, simple, nn, temp, chem, act, equil, noni );
}

Gaactive( simple, nn, temp, chem, act, equil, noni )
int simple;
int nn;
float temp;
double **chem;
double **act;
double **equil;
double *noni;
{
    Ptypeactive( Ga, simple, nn, temp, chem, act, equil, noni );
}




/* Solid solubility of the dopant in silicon at temp (K), from the ss.temp/ss.conc table; also the
 * surface concentration of a solid-source predeposition (diffuse ... solid.sol, predep.c). */
double B_solid_sol(double temp)
{
    int i, j;
    double tmp, Bss;
    for(i = 0; (i < Bssmax) && (Bsolid[0][i] < temp); i++);

    /*if we are at the low end*/
    if ( i == 0 ) {
	tmp = (temp - Bsolid[0][0]) / (Bsolid[0][1] - Bsolid[0][0]);
	/* below the table: geometric (linear in log), so the solubility stays positive (2026-11-29) */
	Bss = (Bsolid[1][0] > 0 && Bsolid[1][1] > 0) ? Bsolid[1][0] * pow(Bsolid[1][1] / Bsolid[1][0], tmp)
	     : tmp * (Bsolid[1][1] - Bsolid[1][0]) + Bsolid[1][0];
    }
    else if ( i == Bssmax ) {
	j = Bssmax - 1;
	tmp = (temp - Bsolid[0][j]) / (Bsolid[0][j-1] - Bsolid[0][j]);
	Bss = (Bsolid[1][j] > 0 && Bsolid[1][j-1] > 0) ? Bsolid[1][j] * pow(Bsolid[1][j-1] / Bsolid[1][j], tmp)
	     : tmp * (Bsolid[1][j-1] - Bsolid[1][j]) + Bsolid[1][j];
    }
    else {
	tmp = (temp - Bsolid[0][i-1]) / (Bsolid[0][i] - Bsolid[0][i-1]);
	Bss = tmp * (Bsolid[1][i] - Bsolid[1][i-1]) + Bsolid[1][i-1];
    }
    return Bss;
}

/************************************************************************
 *									*
 *	Bactive( conc, ans, temp ) - This routine calculates the 	*
 *  electrically active portion of the Arsenic concentration.		*
 *									*
 *  Original:	MEL	7/87						*
 *									*
 ************************************************************************/
Ptypeactive( imp, simple, nn, temp, chem, act, equil, noni )
int imp;
int simple;
int nn;
float temp;
double **chem;
double **act;
double **equil;
double *noni;
{
    register int i;
    register int j;
    register int ss = imptosol[imp];
    double f;
    double p, a, bBss;
    double b = 0.90;
    double tmp;
    double Bss;

    /*compute the solid solubility at this temperature*/
    Bss = B_solid_sol(temp);

    f = 1.0;
    p = Bss * (1.0 - b); 
    a = Bss - p * log( p );
    bBss = b * Bss;

    if ( !simple ) {
	for(i = 0; i < nn; i++) {

	    if ( INSULATE( nd[i]->mater ) ) {
		act[ss][i] = chem[ss][i];
		dact[ss][ss][i] = 1.0;
	    }
	    else {
		if ( chem[ss][i] > Bss ) {
		    act[ss][i] = a + p * log( chem[ss][i] - bBss );
		    dact[ss][ss][i] = f * p / (chem[ss][i] - bBss );
		    act[ss][i] *= f;
		}
		else {
		    act[ss][i] = f * chem[ss][i];
		    dact[ss][ss][i] = f;
		}
	    }
	}
    }
    else {
	for(i = 0; i < nn; i++) {

	    if ( INSULATE( nd[i]->mater ) ) {
		act[ss][i] = chem[ss][i];
	    }
	    else {
		if ( chem[ss][i] > Bss ) {
		    act[ss][i] = a + p * log( chem[ss][i] - bBss );
		    act[ss][i] *= f;
		}
		else {
		    act[ss][i] = f * chem[ss][i];
		}
	    }
	}
    }
}



/************************************************************************
 *									*
 *	Boron( par, param ) - This routine gets the 			*
 *  Boron diffusion parameters from the cards and sets them up.	*
 *  They are then used by the rest of the program.			*
 *									*
 *  Original:	MEL	1/85						*
 *									*
 ************************************************************************/
boron( par, param )
char *par;
struct par_str *param;
{ 
    int mat;
    int mat2 = -1;
    register int i, j;
    int tmpfl, imp_flag, gro_flag;
    double t, c;

    /* get type */
    if ( Listed( "acceptor" ) ) {
	SET_FLAGS(B, ACTIVE_ACCEPTOR);
	SET_FLAGS(Ba, ACTIVE_ACCEPTOR);
    }
    if ( Listed( "donor" ) ) {
	CLEAR_FLAGS(B, ACTIVE_ACCEPTOR);
	CLEAR_FLAGS(Ba, ACTIVE_ACCEPTOR);
    }

    /*get the material number specified*/
    if ( get_bool( param, "silicon" ) )	mat = Si;
    if ( get_bool( param, "oxide" ) )	mat = SiO2;
    if ( get_bool( param, "oxynitride" ) )	mat = OxNi;
    if ( get_bool( param, "poly" ) )	mat = Poly;
    if ( get_bool( param, "nitride" ) )	mat = SiNi;
    if ( get_bool( param, "gas" ) )	mat = GAS;
    if ( get_bool( param, "gaas" ) )	mat = GaAs;
    if ( get_bool( param, "titanium" ) )	mat = Ti;
    if ( get_bool( param, "tisi2" ) )	mat = TiSi2;
    if ( get_bool( param, "molybdenum" ) )	mat = Mo;

    /*fetch the values for each constant in this material*/
    i = 0; j = 1;
    imp_flag = get_bool( param, "implanted" );
    gro_flag = get_bool( param, "grown.in" );
    if ( gro_flag & !imp_flag ) j = 0;	/* parameters for grown.in only */
    if ( imp_flag & !gro_flag ) i = 1;	/* parameters for implanted only */

    tmpfl = GET_FLAGS(B);			/* save state */
    for (; i <= j ; i++) {
	if ( i == 0 )	CLEAR_FLAGS(B, IMPLANTED_IMP);
	else		SET_FLAGS(B, IMPLANTED_IMP);
	Fetch( Dix0(mat) , "Dix.0" );
	Fetch( DixE(mat) , "Dix.E" );
	Fetch( Dip0(mat) , "Dip.0" );
	Fetch( DipE(mat) , "Dip.E" );
	Fetch( Fi(mat)   , "Fi" );
    }

    /* reset implanted source state */
    CLEAR_FLAGS(B, ALL_FLAGS);
    SET_FLAGS(B, tmpfl);

    /* TED clustering of boron (diffuse/active.c transient_activation): capture radius (cm), C_enh / n_i */
    {
	extern double cl_ac, cl_fac;
	if ( is_specified( param, "cl.ac" ) ) cl_ac = get_float( param, "cl.ac" );
	if ( is_specified( param, "cl.fac" ) ) cl_fac = get_float( param, "cl.fac" );
	{ extern double cl_n; if ( is_specified( param, "cl.n" ) ) cl_n = get_float( param, "cl.n" ); }
	{   extern double cl_mmax, cl_sh, cl_kex;   /* S-dependent cluster interstitial content (diffuse/Interst.c) */
	    if ( is_specified( param, "cl.mmax" ) ) cl_mmax = get_float( param, "cl.mmax" );
	    if ( is_specified( param, "cl.sh" ) ) cl_sh = get_float( param, "cl.sh" );
	    if ( is_specified( param, "cl.kex" ) ) cl_kex = get_float( param, "cl.kex" ); }
    }
    /* activation kinetics (diffuse/active.c transient_activation) */
    {
	extern double act_tau0[], act_tauE[], act_thresh[];
	if ( is_specified( param, "act.tau.0" ) ) act_tau0[B] = get_float( param, "act.tau.0" );
	if ( is_specified( param, "act.tau.E" ) ) act_tauE[B] = get_float( param, "act.tau.E" );
	if ( is_specified( param, "act.thresh" ) ) act_thresh[B] = get_float( param, "act.thresh" );
	{ extern double spe_max[]; if ( is_specified( param, "spe.max" ) ) spe_max[B] = get_float( param, "spe.max" ); }
    }
    /* electrically active limit in poly (diffuse/active.c poly_activation) */
    if ( is_specified( param, "act.poly" ) ) {
	extern double poly_act_limit[];
	poly_act_limit[B] = get_float( param, "act.poly" );
    }
    /* three-phase boron interface trapping at Si/SiO2 (B_trap_time) */
    if ( is_specified( param, "trap.max" ) ) b_trap_max = get_float( param, "trap.max" );
    if ( is_specified( param, "trap.ch.0" ) ) b_trap_ch0 = get_float( param, "trap.ch.0" );
    if ( is_specified( param, "trap.ch.E" ) ) b_trap_chE = get_float( param, "trap.ch.E" );
    if ( is_specified( param, "trap.k" ) ) b_trap_k = get_float( param, "trap.k" );
    if ( is_specified( param, "trap.h.0" ) ) b_trap_h0 = get_float( param, "trap.h.0" );
    if ( is_specified( param, "trap.h.E" ) ) b_trap_hE = get_float( param, "trap.h.E" );
    if ( is_specified( param, "trap.r.0" ) ) b_trap_r0 = get_float( param, "trap.r.0" );
    if ( is_specified( param, "trap.r.E" ) ) b_trap_rE = get_float( param, "trap.r.E" );
    if ( is_specified( param, "trap.cmax.0" ) ) b_trap_cmax0 = get_float( param, "trap.cmax.0" );
    if ( is_specified( param, "trap.cmax.E" ) ) b_trap_cmaxE = get_float( param, "trap.cmax.E" );

    /*deal with the solid solubility numbers*/
    if ( get_bool( param, "ss.clear") && is_specified( param, "ss.clear" )) {
	Bssmax = 0;
	Bsolid[0][0] = 0.0;
    }
    if ( is_specified( param, "ss.conc" ) && is_specified( param, "ss.temp" ) ) {
	t = get_float( param, "ss.temp" ) + 273.0;
	c = get_float( param, "ss.conc" );

	/*find the spot to store these at*/
	for(i = 0; (i < Bssmax) && (t > Bsolid[0][i]); i++);

	/*is this guy equal?*/
	if ( t == Bsolid[0][i] ) 
	    Bsolid[1][i] = c;
	else {
	    /*move everyone after up a spot*/
	    for(j = Bssmax-1; j >= i; j--) {
		Bsolid[0][j+1] = Bsolid[0][j];
		Bsolid[1][j+1] = Bsolid[1][j];
	    }
	    Bssmax++;

	    /*insert the new one*/
	    Bsolid[0][i] = t;
	    Bsolid[1][i] = c;
	}
    }

    /*now fetch any segregation data that comes our way*/
    if ( Listed( "/silicon" ) )	mat2 = Si;
    if ( Listed( "/oxide" ) )	mat2 = SiO2;
    if ( Listed( "/oxynitride" ) ) mat2 = OxNi;
    if ( Listed( "/poly" ) )	mat2 = Poly;
    if ( Listed( "/nitride" ) )	mat2 = SiNi;
    if ( Listed( "/gas" ) )	mat2 = GAS;
    if ( Listed( "/gaas" ) )	mat2 = GaAs;
    if ( Listed( "/titanium" ) )	mat2 = Ti;
    if ( Listed( "/tisi2" ) )	mat2 = TiSi2;
    if ( Listed( "/molybdenum" ) )	mat2 = Mo;
    
    if (mat2 != -1) {
	if (is_specified(param, "Seg.0")) {
	    Seg0(mat2, mat) = get_float( param, "Seg.0" );
	    Seg0(mat, mat2) = 1.0 / Seg0(mat2, mat);
	}
	if (is_specified(param, "Seg.E")) {
	    SegE(mat2, mat) = get_float( param, "Seg.E" );
	    SegE(mat, mat2) = - SegE(mat2, mat);
	}
	if (is_specified(param, "Trn.0")) {
	    Trn0(mat, mat2) = get_float( param, "Trn.0" );
	    Trn0(mat2, mat) = Trn0(mat, mat2);
	}
	if (is_specified(param, "Trn.E")) {
	    TrnE(mat, mat2) = get_float( param, "Trn.E" );
	    TrnE(mat2, mat) = TrnE(mat, mat2);
	}
    }
}
