/*************************************************************************
 *									 *
 *     Copyright c 1984 The board of trustees of the Leland Stanford 	 *
 *                      Junior University. All rights reserved.		 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of Stanford University. *
 *									 *
 *************************************************************************/
/*   Phosphorus.c                Version 5.1     */
/*   Last Modification : 7/3/91 10:49:47 */


#include <stdio.h>
#include <math.h>
#include <stdlib.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "matrix.h"
#include "material.h"
#include "diffuse.h"

/*definitions for impurity constants as a function of material*/
		/*pre exp constant with neutral V*/
#define Dix0(M)	impur[P].constant[M][1][IS_IMPLANTED(P)]
		/*exp constant with neutral V*/
#define DixE(M)	impur[P].constant[M][2][IS_IMPLANTED(P)]
		/*pre exp constant with neg V*/
#define Dim0(M)	impur[P].constant[M][3][IS_IMPLANTED(P)]
		/*exp constant with neg V*/
#define DimE(M)	impur[P].constant[M][4][IS_IMPLANTED(P)]
		/*pre exp constant with neg V*/
#define Did0(M)	impur[P].constant[M][5][IS_IMPLANTED(P)]
		/*exp constant with neg V*/
#define DidE(M)	impur[P].constant[M][6][IS_IMPLANTED(P)]
		/*pre exp constant with neutral V*/
#define Dvx0(M)	impur[P].constant[M][7][IS_IMPLANTED(P)]
		/*exp constant with neutral V*/
#define DvxE(M)	impur[P].constant[M][8][IS_IMPLANTED(P)]
		/*pre exp constant with neg V*/
#define Dvm0(M)	impur[P].constant[M][9][IS_IMPLANTED(P)]
		/*exp constant with neg V*/
#define DvmE(M)	impur[P].constant[M][10][IS_IMPLANTED(P)]
		/*pre exp constant with neg V*/
#define Dvd0(M)	impur[P].constant[M][11][IS_IMPLANTED(P)]
		/*exp constant with neg V*/
#define DvdE(M)	impur[P].constant[M][12][IS_IMPLANTED(P)]

/*definitions of the segregation coefficients as a function of material*/
#define Seg0(M1, M2) 	impur[P].seg[SEG0][M1][M2]
#define SegE(M1, M2) 	impur[P].seg[SEGE][M1][M2]
#define Trn0(M1, M2) 	impur[P].seg[TRN0][M1][M2]
#define TrnE(M1, M2) 	impur[P].seg[TRNE][M1][M2]

extern double predep_gas_transport(int, int, int, double);

/*solid solubility data*/
static double Psolid[2][100];
static int Pssmax;

/* Solid solubility of phosphorus in silicon at temp (K), from the ss.temp/ss.conc table; also the
 * surface concentration of a solid-source predeposition (diffuse ... solid.sol, predep.c). */
double P_solid_sol(double temp)
{
    int i, j;
    double tmp, Pss;
    for(i = 0; (i < Pssmax) && (Psolid[0][i] < temp); i++);

    /*if we are at the low end*/
    if ( i == 0 ) {
	tmp = (temp - Psolid[0][0]) / (Psolid[0][1] - Psolid[0][0]);
	/* below the table: geometric (linear in log), so the solubility stays positive (2026-11-29) */
	Pss = (Psolid[1][0] > 0 && Psolid[1][1] > 0) ? Psolid[1][0] * pow(Psolid[1][1] / Psolid[1][0], tmp)
	     : tmp * (Psolid[1][1] - Psolid[1][0]) + Psolid[1][0];
    }
    else if ( i == Pssmax ) {
	j = Pssmax - 1;
	tmp = (temp - Psolid[0][j]) / (Psolid[0][j-1] - Psolid[0][j]);
	Pss = (Psolid[1][j] > 0 && Psolid[1][j-1] > 0) ? Psolid[1][j] * pow(Psolid[1][j-1] / Psolid[1][j], tmp)
	     : tmp * (Psolid[1][j-1] - Psolid[1][j]) + Psolid[1][j];
    }
    else {
	tmp = (temp - Psolid[0][i-1]) / (Psolid[0][i] - Psolid[0][i-1]);
	Pss = tmp * (Psolid[1][i] - Psolid[1][i-1]) + Psolid[1][i-1];
    }
    return Pss;
}

static double Psstemp = 0.0;


/************************************************************************
 *									*
 *	This file contains definitions of the Phosphorus routines.  It 	*
 *  includes the routine to calculate diffusion coefficients, the one	*
 *  to calculate any coupling terms between species, and the one to	*
 *  to calculate the boundary condition terms for the Phosphorus.	*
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
 *	Pdiff_coeff(temp, noni, inter, vacan) - This routine returns	*
 *  the phosphorus diffusivity as a function of temperature, n/ni, 	*
 *  interstitial and vacancy concentrations.				*
 *									*
 *  Original:	MEL	1/85						*
 *  Revised:	MEL	3/86	(multiple materials)			*
 *									*
 ************************************************************************/
double Pdiff_coeff(temp, new, equil, noni, idf, vdf, iprt, vprt)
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
    double Dim[MAXMAT];
    double Did[MAXMAT];
    double Dvx[MAXMAT];
    double Dvm[MAXMAT];
    double Dvd[MAXMAT];
    double Vt = kb * temp;

    /*first calculate the fixed stuff*/
    for(i = 0; i < MAXMAT; i++) {
	Dix[i] = Dix0(i) * exp ( - DixE(i) / (kb * temp) );
	Dim[i] = Dim0(i) * exp ( - DimE(i) / (kb * temp) );
	Did[i] = Did0(i) * exp ( - DidE(i) / (kb * temp) );
	Dvx[i] = Dvx0(i) * exp ( - DvxE(i) / (kb * temp) );
	Dvm[i] = Dvm0(i) * exp ( - DvmE(i) / (kb * temp) );
	Dvd[i] = Dvd0(i) * exp ( - DvdE(i) / (kb * temp) );
    }

    for(i = 0; i < nn; i++) {
	mat = nd[i]->mater;

	idf[i] = Dix[mat] + noni[i] * (noni[i] * Did[mat] + Dim[mat]);
	vdf[i] = Dvx[mat] + noni[i] * (noni[i] * Dvd[mat] + Dvm[mat]);

	vprt[i] = noni[i] * (2.0 * Dvd[mat] * noni[i] + Dvm[mat]) / Vt;
	iprt[i] = noni[i] * (2.0 * Did[mat] * noni[i] + Dim[mat]) / Vt;
    }

}





/************************************************************************
 *									*
 *	P_trap_time() - phosphorus trapped at the Si/SiO2 interface	*
 *  (2026-12-01).  Three-phase segregation (Lau et al., Appl. Phys. A	*
 *  49, 671 (1989); Oh & Ward, IEDM 1998, 509; Sentaurus Process	*
 *  'ThreePhaseSegregation') in its local-equilibrium (Langmuir) limit:	*
 *  an electrically inactive interface layer of trap.max sites/cm2 on	*
 *  the silicon side, sigma_eq = trap.max C / (C + C_h), C_h = trap.ch.0	*
 *  exp(-trap.ch.E / kT), relaxed at rate trap.k (1/s; 0 = equilibrium)	*
 *  from the stage's start value.  The interface length of each silicon	*
 *  node comes from the boundary list; the stored dose L sigma enters	*
 *  the phosphorus balance with the stage's time weights:		*
 *  d(C A + L sigma)/dt = transport.  Off by default (trap.max = 0).	*
 *									*
 ************************************************************************/
double p_trap_max = 0.0, p_trap_ch0 = 1.0e17, p_trap_chE = 0.0, p_trap_k = 0.0;
/* Oh & Ward, IEDM 1998, 509 (enhanced Lau model), on when trap.h.0 > 0 (Si side, one species):
 *   d sigma/dt = F = h [ C (1 - (1 - r) sigma/smax) - r (Cmax/smax) sigma ],  h = trap.h.0 exp(-trap.h.E/kT),
 *   r = e/a = trap.r.0 exp(+trap.r.E/kT), Cmax = trap.cmax.0 exp(-trap.cmax.E/kT) (solid solubility).
 * Table 1, phosphorus: h 0.715 exp(-1.75/kT) cm/s, e/a 4e-3 exp(0.37/kT), smax 6.8e14 cm-2. */
double p_trap_h0 = 0.0, p_trap_hE = 1.75, p_trap_r0 = 4.0e-3, p_trap_rE = 0.37, p_trap_cmax0 = 4.8e23, p_trap_cmaxE = 0.73;

void P_trap_time( sol, rhsnm, cs )
int sol;
double *rhsnm;
struct call_str *cs;
{
    int i, k, pt = imptosol[PTRP];
    double *L, ch, e, c1, c2 = 0.0, c3 = 0.0, gam;
    if ( pt < 0 ) return;
    L = (double *) calloc( nn, sizeof(double) );
    for ( k = 0; k < bcnum; k++ ) {   /* silicon-side interface length of every Si/SiO2 node pair */
	int m0 = bval[k].mat[0], m1 = bval[k].mat[1];
	if ( m0 == Si && m1 == SiO2 ) L[bval[k].nx[0]] += bval[k].cpl;
	else if ( m1 == Si && m0 == SiO2 ) L[bval[k].nx[1]] += bval[k].cpl;
    }
    ch = p_trap_ch0 * exp( -p_trap_chE / (kb * cs->temp) );
    e = p_trap_k > 0.0 ? exp( -p_trap_k * cs->new_del ) : 0.0;
    if ( cs->type == TR ) c1 = 2.0 / cs->new_del;
    else if ( cs->type == BE ) c1 = 1.0 / cs->new_del;
    else {   /* BDF2: same weights as the generic time term */
	gam = cs->old_del / ( cs->new_del + cs->old_del );
	c1 = (2.0 - gam) / cs->new_del;
	c2 = (1.0 / gam) / cs->new_del;
	c3 = ((1.0 - gam) * (1.0 - gam) / gam) / cs->new_del;
    }
    {   /* Oh & Ward rate constants at this temperature */ }
    for ( i = 0; i < nn; i++ ) {
	double C, seq, dseq, s0, sn, ds;
	if ( L[i] <= 0.0 || nd[i]->mater != Si ) { cs->new[pt][i] = 0.0; continue; }
	C = cs->new[sol][i] > 0.0 ? cs->new[sol][i] : 0.0;
	s0 = (cs->type == BDF) ? cs->mid[pt][i] : cs->old[pt][i];
	if ( p_trap_h0 > 0.0 ) {
	    /* d sigma/dt = A - B sigma, A = h C, B = h ((1 - r) C + r Cmax) / smax: exact over the stage at the new C */
	    double kT = kb * cs->temp, h = p_trap_h0 * exp( -p_trap_hE / kT ), r = p_trap_r0 * exp( p_trap_rE / kT );
	    double cmax = p_trap_cmax0 * exp( -p_trap_cmaxE / kT ), den, Bk, eb, dt = cs->new_del;
	    if ( r > 1.0 ) r = 1.0;
	    den = (1.0 - r) * C + r * cmax;
	    Bk = h * den / p_trap_max; eb = exp( -Bk * dt );
	    seq = p_trap_max * C / den;
	    dseq = p_trap_max * r * cmax / (den * den);
	    sn = seq + (s0 - seq) * eb;
	    ds = (1.0 - eb) * dseq + (s0 - seq) * (-dt * eb) * h * (1.0 - r) / p_trap_max;
	}
	else {
	    seq = p_trap_max * C / (C + ch);
	    dseq = p_trap_max * ch / ((C + ch) * (C + ch));
	    sn = seq + (s0 - seq) * e;
	    ds = (1.0 - e) * dseq;
	}
	cs->new[pt][i] = sn;
	a[sol][sol][i] += c1 * L[i] * ds;
	if ( cs->type == BDF )
	    rhs[sol][i] -= c1 * L[i] * sn - c2 * L[i] * cs->mid[pt][i] + c3 * L[i] * cs->old[pt][i];
	else
	    rhs[sol][i] -= c1 * L[i] * ( sn - cs->old[pt][i] );
    }
    for ( rhsnm[sol] = 0.0, i = 0; i < nn; i++ ) rhsnm[sol] += rhs[sol][i] * rhs[sol][i];
    if ( getenv("SUPREM4_TRAP_DIAG") ) {
	int nl = 0; double sl = 0, dose = 0, smax = 0;
	for ( i = 0; i < nn; i++ ) if ( L[i] > 0 && nd[i]->mater == Si ) { nl++; sl += L[i]; dose += L[i] * cs->new[pt][i]; if ( cs->new[pt][i] > smax ) smax = cs->new[pt][i]; }
	fprintf( stderr, "[trap] type %d dt %.3g T %.1f bcnum %d Si/SiO2 nodes %d length %.4g cm trapped %.4g per cm (max sigma %.3g) C_h %.3g\n",
		 cs->type, cs->new_del, cs->temp - 273.15, bcnum, nl, sl, dose, smax, ch );
    }
    free( L );
}


/************************************************************************
 *									*
 *	Pboundary - This routine handles the computation of the 	*
 *  phosphorus boundary conditions at the location and values passed.	*
 *  time step is delta and the temperature is temp.  Vel is the 	*
 *  velocity of the boundary.						*
 *									*
 *  Original:	MEL	1/85						*
 *									*
 ************************************************************************/
Pboundary( bval )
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

    sol = imptosol[P];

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

    /*calculate the transport terms*/
    m = Seg0(mat0,mat1) * exp ( - SegE(mat0, mat1) / (kb * temp) );
    h = sqrt( m ) * Trn0(mat0,mat1) * exp ( - TrnE(mat0, mat1) / (kb * temp) );
    h = predep_gas_transport( P, mat0, mat1, h );   /* fixed surface during a predeposition */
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





/************************************************************************
 *									*
 *	Pactive( conc, ans, temp ) - This routine calculates the 	*
 *  electrically active portion of the Arsenic concentration.		*
 *									*
 *  Original:	MEL	7/87						*
 *									*
 ************************************************************************/
Pactive( simple, nn, temp, conc, act, equil, noni )
int simple;
int nn;
float temp;
double **conc;
double **act;
double **equil;
double *noni;
{
    register int i;
    register int j;
    register int ss=imptosol[P];
    double f;
    double p, a, Pss, bPss;
    double b = 0.90;
    double tmp;

    /*compute the solid solubility at this temperature*/
    Psstemp = temp;
    Pss = P_solid_sol(temp);

    f = 1.0;
    p = Pss * (1.0 - b); 
    a = Pss - p * log( p );
    bPss = b * Pss;

    if ( !simple ) {
	for(i = 0; i < nn; i++) {

	    if ( INSULATE( nd[i]->mater ) ) {
		act[ss][i] = conc[ss][i];
		dact[ss][ss][i] = 1.0;
	    }
	    else {
		if ( conc[ss][i] > Pss ) {
		    act[ss][i] = a + p * log( conc[ss][i] - bPss );
		    dact[ss][ss][i] = f * p / (conc[ss][i] - bPss);
		    act[ss][i] *= f;
		}
		else {
		    act[ss][i] = f * conc[ss][i];
		    dact[ss][ss][i] = f;
		}
	    }
	}
    }
    else {
	for(i = 0; i < nn; i++) {

	    if ( INSULATE( nd[i]->mater ) ) {
		act[ss][i] = conc[ss][i];
	    }
	    else {
		if ( conc[ss][i] > Pss ) {
		    act[ss][i] = a + p * log( conc[ss][i] - bPss );
		    act[ss][i] *= f;
		}
		else {
		    act[ss][i] = f * conc[ss][i];
		}
	    }
	}
    }
}






/************************************************************************
 *									*
 *	Phosphorus( par, param ) - This routine gets the 		*
 *  Phosphorus diffusion parameters from the cards and sets them up.	*
 *  They are then used by the rest of the program.			*
 *									*
 *  Original:	MEL	1/85						*
 *									*
 ************************************************************************/
phosphorus( par, param )
char *par;
struct par_str *param;
{ 
    int mat;
    int mat2 = -1;
    register int i,j;
    int tmpfl, imp_flag, gro_flag;
    double t, c;

    /* get type */
    if ( Listed( "acceptor" ) ) {
	SET_FLAGS(P, ACTIVE_ACCEPTOR);
	SET_FLAGS(Pa, ACTIVE_ACCEPTOR);
    }
    if ( Listed( "donor" ) ) {
	CLEAR_FLAGS(P, ACTIVE_ACCEPTOR);
	CLEAR_FLAGS(Pa, ACTIVE_ACCEPTOR);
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

    tmpfl = GET_FLAGS(P);			/* save state */
    for (; i <= j ; i++) {
	if ( i == 0 )	CLEAR_FLAGS(P, IMPLANTED_IMP);
	else		SET_FLAGS(P, IMPLANTED_IMP);
	Fetch( Dix0(mat) , "Dix.0" );
	Fetch( DixE(mat) , "Dix.E" );
	Fetch( Dim0(mat) , "Dim.0" );
	Fetch( DimE(mat) , "Dim.E" );
	Fetch( Did0(mat) , "Dimm.0" );
	Fetch( DidE(mat) , "Dimm.E" );
	Fetch( Dvx0(mat) , "Dvx.0" );
	Fetch( DvxE(mat) , "Dvx.E" );
	Fetch( Dvm0(mat) , "Dvm.0" );
	Fetch( DvmE(mat) , "Dvm.E" );
	Fetch( Dvd0(mat) , "Dvmm.0" );
	Fetch( DvdE(mat) , "Dvmm.E" );
    }

    /* reset implanted source state */
    CLEAR_FLAGS(P, ALL_FLAGS);
    SET_FLAGS(P, tmpfl);

    /* activation kinetics (diffuse/active.c transient_activation) */
    {
	extern double act_tau0[], act_tauE[], act_thresh[];
	if ( is_specified( param, "act.tau.0" ) ) act_tau0[P] = get_float( param, "act.tau.0" );
	if ( is_specified( param, "act.tau.E" ) ) act_tauE[P] = get_float( param, "act.tau.E" );
	if ( is_specified( param, "act.thresh" ) ) act_thresh[P] = get_float( param, "act.thresh" );
	{ extern double spe_max[]; if ( is_specified( param, "spe.max" ) ) spe_max[P] = get_float( param, "spe.max" ); }
	/* phosphorus trapped at the Si/SiO2 interface (P_trap_time) */
	if ( is_specified( param, "trap.max" ) ) p_trap_max = get_float( param, "trap.max" );
	if ( is_specified( param, "trap.ch.0" ) ) p_trap_ch0 = get_float( param, "trap.ch.0" );
	if ( is_specified( param, "trap.ch.E" ) ) p_trap_chE = get_float( param, "trap.ch.E" );
	if ( is_specified( param, "trap.k" ) ) p_trap_k = get_float( param, "trap.k" );
	if ( is_specified( param, "trap.h.0" ) ) p_trap_h0 = get_float( param, "trap.h.0" );
	if ( is_specified( param, "trap.h.E" ) ) p_trap_hE = get_float( param, "trap.h.E" );
	if ( is_specified( param, "trap.r.0" ) ) p_trap_r0 = get_float( param, "trap.r.0" );
	if ( is_specified( param, "trap.r.E" ) ) p_trap_rE = get_float( param, "trap.r.E" );
	if ( is_specified( param, "trap.cmax.0" ) ) p_trap_cmax0 = get_float( param, "trap.cmax.0" );
	if ( is_specified( param, "trap.cmax.E" ) ) p_trap_cmaxE = get_float( param, "trap.cmax.E" );
    }
    /* electrically active limit in poly (diffuse/active.c poly_activation) */
    if ( is_specified( param, "act.poly" ) ) {
	extern double poly_act_limit[];
	poly_act_limit[P] = get_float( param, "act.poly" );
    }

    /*deal with the solid solubility numbers*/
    if ( get_bool( param, "ss.clear") && is_specified( param, "ss.clear" )) {
	Pssmax = 0;
	Psstemp = 0.0;
	Psolid[0][0] = 0.0;
    }
    if ( is_specified( param, "ss.conc" ) && is_specified( param, "ss.temp" ) ) {
	t = get_float( param, "ss.temp" ) + 273.0;
	c = get_float( param, "ss.conc" );

	/*find the spot to store these at*/
	for(i = 0; (i < Pssmax) && (t > Psolid[0][i]); i++);

	/*is this guy equal?*/
	if ( t == Psolid[0][i] ) 
	    Psolid[1][i] = c;
	else {
	    /*move everyone after up a spot*/
	    for(j = Pssmax-1; j >= i; j--) {
		Psolid[0][j+1] = Psolid[0][j];
		Psolid[1][j+1] = Psolid[1][j];
	    }
	    Pssmax++;

	    /*insert the new one*/
	    Psolid[0][i] = t;
	    Psolid[1][i] = c;
	}
	Psstemp = 0.0;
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
