/*************************************************************************
 *									 *
 *     Copyright c 1984 The board of trustees of the Leland Stanford 	 *
 *                      Junior University. All rights reserved.		 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of Stanford University. *
 *									 *
 *************************************************************************/
/*   Oxidant.c                Version 5.1     */
/*   Last Modification : 7/3/91  10:52:22 */


#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "matrix.h"		/* where Odiff, Obc put things */
#include "material.h"
#include "diffuse.h"

/*
 * Oxidant diffusion and reaction coefficients in SiO2 are derived
 * from the Deal-Grove coeffs, whose constants are stored in material.h
 * These numbers are mostly to allow people to diffuse oxidant in
 * say thin nitrides.
 */

/*definitions for impurity constants as a function of material*/
/*most useful when M==SiO2 and S={O2,H2O}*/
#define N1(S,M)	impur[S].constant[M][0][0] /*oxidant atoms/cc material*/
#undef H
#define H(S,M) impur[S].constant[M][1][0] /*Henry's law coeff*/

#define D0(S,M) impur[S].constant[M][2][0] /*pre ex constant of diffusivity*/
#define DE(S,M) impur[S].constant[M][3][0] /*energy constant of diffusivity*/

/*coefficients which are boundary - related. */
#define Seg0(S,M1,M2) 	impur[S].seg[0][M1][M2]
#define SegE(S,M1,M2) 	impur[S].seg[1][M1][M2]
#define Trn0(S,M1,M2) 	impur[S].seg[2][M1][M2]
#define TrnE(S,M1,M2) 	impur[S].seg[3][M1][M2]

extern double KsFermiDep();

/************************************************************************
 *									*
 *	This file contains definitions of the oxidant routines.  It 	*
 *  includes the routine to calculate diffusion coefficients, the one	*
 *  to calculate any coupling terms between species, and the one to	*
 *  to calculate the boundary condition terms for the oxidant.		*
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
 *	Odiff_coeff(temp, noni, inter, vacan) - This routine returns	*
 *  the oxidant diffusivity as a function of temperature, n/ni,		*
 *  interstitial and vacancy concentrations.				*
 *									*
 *  Two entries are provided to handle O2 and H2O cases.		*
 *									*
 *  Original:	CSR	4/86						*
 *									*
 ************************************************************************/

/*Macro up the argument list for repeated use*/
#define argh temp, new, equil, noni, idf, vdf, iprt, vprt
#define argl \
    float temp; \
    double **new; \
    double **equil; \
    double *noni; \
    double *idf; \
    double *vdf; \
    double *iprt; \
    double *vprt;

/* This is the real thing - it returns the diffusivity in one material for
   one species at one temperature.
   As a (misguided) performance hack, it calculates all materials upfront.*/

double Odiff_coeff(m, s, temp)
    int m, s;			/* material, species */
    float temp;			/* why, sigh */
{
    static double Dix[MAXMAT];
    static double o_temp=0, o_press=0, o_s=(-1);
    int i;
    
    do_deal_grove( temp, s);

    if (o_temp != temp || o_press != pressure || o_s != s) {
	o_temp = temp;
	o_press = pressure;
	o_s = s;

	for (i = 0; i < MAXMAT; i++) {
	    /* Default arrhenius model */
	    Dix[ i] = D0( s, i) * exp( -DE (s, i) / (kb * temp) );

	    /* Special case for SiO2: D = B/2 * N1/C */
	    if (i == SiO2)
		Dix[ i] = B_DealGrove /2 * N1( s, i) / (H (s, i) * pressure);
	}
    }
    return( Dix[ m]);
}

/* Vector version to write diffusivity into each node cell */
double Odiff_vcoeff(s, argh)
    int s;		/* Which species we have */
    argl
{
    int i;
    for(i = 0; i < nn; i++) {
        idf[i] = Odiff_coeff( nd[i]->mater, s, temp );
	vdf[i] = iprt[i] = vprt[i] = 0.0;
    }


}

/* Interface to impurity table */
double O2diff_coeff(argh) argl { Odiff_vcoeff (O2, argh); }

double H2Odiff_coeff(argh) argl { Odiff_vcoeff (H2O, argh); }


/************************************************************************
 *									*
 *	Oboundary - This routine handles the computation of the 	*
 *  Oxidant boundary conditions at node i and solutions j and k.  The 	*
 *  time step is delta and the temperature is temp.  Vel is the 	*
 *  velocity of the boundary.						*
 *  This comment is about three years out of date.			*
 *									*
 *  Original:	CSR	4/86						*
 *									*
 ************************************************************************/
Oboundary (s, bval)
    int s;			/*which species we have*/
    struct bound_str *bval;
{
    double f;
    double h,m;
    int sol;		/*the solution location of oxidant*/
    int O2sol, Nsol;
    int mat0, mat1, nx0;
    int row0, row1, cp0, cp1;
    float Orr(); double dln[2];

    sol = imptosol[s];

    /*avoid a lot of "if" statements by making mat0 oxide if either is*/
    if (bval->mat[1] == SiO2) {
	O2sol = 1;
	Nsol = 0;
    }
    else {
	O2sol = 0;
	Nsol = 1;
    }

    mat0 = bval->mat[O2sol];
    mat1 = bval->mat[Nsol];
    row0 = bval->loc[O2sol][O2sol];
    row1 = bval->loc[Nsol][Nsol];
    cp0  = bval->loc[O2sol][Nsol];
    cp1  = bval->loc[Nsol][O2sol];
    nx0  = bval->nx[O2sol];

    /*calculate the transport fluxes*/
    h = Trn0( s, mat0, mat1) * exp( -TrnE( s, mat0, mat1) / (kb * bval->temp));
    m = Seg0( s, mat0, mat1) * exp( -SegE( s, mat0, mat1) / (kb * bval->temp));

    /*special case when mat1 is silicon (or polysilicon) and mat0 is oxide*/
    /* Polysilicon reacts only in the compress model (TSUPREM-4: COMPRESS,
     * VISCOUS, VISCOELA; here compress), keeping other models unchanged. */
    if ((mat1 == Si || (mat1 == Poly && oxide_model == O_ELASTIC)) && mat0 == SiO2) {
	extern int Orr_poly;
	
	/*to compute the reaction rate, need the orientation.*/
	(void)dlocal_normal( nx0, mat1, dln);
	Orr_poly = (mat1 == Poly);
	h = Orr(bval->temp, s, dln, noni[ bval->nx[ Nsol]]);
	Orr_poly = 0;

        /*material 1 side derivitive*/
        f = h * bval->cpl;
        left_side( row0, sol, f );

	/*right side terms*/
	f = bval->cpl * h * bval->conc[O2sol] ;
	right_side(row0, sol, bval->rhs, -f);
    }
    else {

	/* (2026-12-02, audit S9) h = 0 is a zero-flux (Neumann) interface: nothing
	 * to add.  The row of the other side is replaced by C = 0 only when the
	 * oxidant does not diffuse there (its row would otherwise be empty); a
	 * diffusing material keeps its bulk equation (was always wiped). */
	if (h == 0.0) {
	    if (Odiff_coeff(mat1, s, bval->temp) <= 0.0) {
	    clear_row(row1, sol);
	    left_side (row1, sol, 1.0);
	    right_side(row1, sol, bval->rhs, 0.0);
	    }
	}
	else {
	    /*material 1 side derivative*/
	    f = h * bval->cpl;
	    left_side(row0, sol, f);
	    a[sol][sol][cp1] -= f;

	    /*material 2 side term*/
	    f = h * bval->cpl / m;
	    left_side(row1, sol, f);
	    a[sol][sol][cp0] -= f;

	    /*right hand side terms*/
	    f = bval->cpl * h * ( bval->conc[O2sol] - bval->conc[Nsol] / m );
	    right_side(row0, sol, bval->rhs, -f);
	    right_side(row1, sol, bval->rhs, f);
	}
	
    }
    /*disallow update to gas or silicon side*/
    if (mat1 == Si || (mat1 == Poly && oxide_model == O_ELASTIC) || mat1 == GAS) {
	clear_row(row1, sol);
	left_side (row1, sol, 1.0);
	right_side(row1, sol, bval->rhs, 0.0);
    }

}

O2boundary(bval) struct bound_str *bval; { Oboundary (O2, bval); }

H2Oboundary(bval) struct bound_str *bval; { Oboundary (H2O, bval); }

/*-----------------OSS--------------------------------------------------
 * The oxygen solid solubility in various materials.
 * Original: CSR 4/86
 *----------------------------------------------------------------------*/
float Oss (s, mat)
    int s;		/* Which species it is */
    int mat;		/* What material we're in */
{
    /* Henry's law rules OK */
    return ( H( s, mat) * pressure);
}

/*-----------------Orr--------------------------------------------------
 * The reaction rate constant, in its purest form.
 * Original: CSR 8/87
 *----------------------------------------------------------------------*/
/* Polysilicon oxidizes with the silicon model.  Like TSUPREM-4's
 * POLYSILI defaults, it uses the <110> linear rate.  Callers set this
 * flag around Orr()/Ovel() when the reacting node is polysilicon. */
int Orr_poly = 0;

float Orr (temp, s, normal, noni)
     int s;			/* Species */
     float temp;		/* Temperature */
     double *normal;		/* Normal vector */
     double noni;		/* An estimate for Ef effects */
{
    float val, DoOriDep(); double XtalDir[3];
    
    /* B, B/A at this temperature */
    do_deal_grove (temp, s);

    /* Convert to ks */
    val = B_DealGrove/A_DealGrove * N1(s, SiO2) / (H (s, SiO2) * pressure);

    /* Add in orientation dependence */
    if (Orr_poly) {
	XtalDir[0] = XtalDir[1] = 0.70710678118654752; XtalDir[2] = 0;
    }
    else
	SupToXtal( normal, XtalDir);
    val *= DoOriDep( XtalDir, oridep);

    /* Add in fermi-level enhancement */
    val *= KsFermiDep( noni, temp);
    
    return( val );
}

extern float LenEff(), ThinOxideCorr();
/*-----------------Ovel-------------------------------------------------
 * Compute dx/dt from oxidant concentration
 * Original: CSR 4/86
 *----------------------------------------------------------------------*/
float Ovel (temp, s, conc, n, noni)
    float temp;			/* Temperature */
    int s;			/* Which species */
    float conc;			/* Oxidant concentration */
    double *n;			/* XY normal */
    double noni;		/* electron excess */
{
    float v, l, orr;

    /* ks C / N1 */
    orr = Orr( temp, s, n, noni);
    v   = orr * conc / N1( s, SiO2);

    if( s == O2) {
	/* The thin oxide correction: figure an effective length
	 * and plug it into the thin oxide correction term.
	 * Note conc is lagged one timestep.  Oh, well.
	 */
	l = LenEff( conc, orr);
	v += ThinOxideCorr( l, n);
    }
    return (v);
}



/*-----------------LenEff-----------------------------------------------
 * Calculate the effective thickness at a point.
 * Algorithm is to look at the concentration, compare it to C* and figure
 * from the reaction rate coefficients what thickness of oxide would
 * have caused that concentration.
 * Hassle: B/A can depend on position so it has to be passed in.
 *----------------------------------------------------------------------*/
float LenEff( conc, ks)
    float conc, ks;		/* ks turns out more convenient than B/A */
{
    /* -D(C-C*) = kC .:.  X=D/ks(C* / C-1) */
    float D, Cstar;
    
    if( ks <= 0 || conc <= 0) return(MAXFLOAT);
    
    Cstar =  H (gas_type, SiO2) * pressure;
    D = B_DealGrove /2 * N1( gas_type, SiO2) / Cstar;
    
    return( D/ks * (Cstar / conc - 1));
}
    


/*-----------------KsFermiDep-------------------------------------------
 * Fermi-level dependent reaction rate.
 * From Plummer's class notes, based on:
 *
 *   C.P. Ho and J.D. Plummer, " Si/SiO2 Interface Oxidation Kinetics:
 *   A Physical Model for the Influence of High Substrate Doping Levels.
 *   II. Comparison with Experiment and Discussion," J. Electrochem.
 *   Soc, 126 1523-1530 (Sept 1979)
 *
 *----------------------------------------------------------------------*/
#define mabs(a) (((a)>=0)?(a):(-(a)))

double KsFermiDep( noni, temp)
    double noni, temp;
{
    double Vratio, Kratio;
    static double oTemp, iVp, iVpp, iVn, iVnn, Kco;

    /* If the diffusion code hasn't calculated the Fermi level yet, forget it*/
    if( noni == 0) return(1.0);
    if (!BAf_dep) return(1.0);

    if( mabs(temp-oTemp) > 0.01) {
	/* Calculate intrinsic vacancy concentrations at this temperature */
	oTemp = temp;
	iVp  = BAf_ebkr* exp( -BAf_Vp  / (KB*temp));
	iVpp = BAf_ebk * exp( -BAf_Vpp / (KB*temp));
	iVn  = BAf_ebkr* exp( -BAf_Vn  / (KB*temp));
	iVnn = BAf_ebk * exp( -BAf_Vnn / (KB*temp));
	
	/* Temperature dependent rate coeff */
	Kco  = BAf_Kco0 * exp( -BAf_Kcoe  / (KB*temp));

    }
    
    /* Fermi level dependent concentration */
    Vratio = (1 + iVp/noni + iVpp/(noni*noni) + iVn*noni + iVnn*noni*noni)/
	     (1 + iVp      + iVpp             + iVn      + iVnn);

    Kratio = 1 + Kco * (Vratio - 1);

    return( Kratio);
}

#include "FEgeom.h"		/* for maxdof... */
#include "FEmath.h"		/* for lambda */

#include "suprem_options.h"
static int picard_viscosity(void)
{
    static int v = -1;
    if (v < 0) { const char *o = suprem_option("SUPREM4_VISC_PICARD"); v = o != NULL; }
    return v;
}

/*
 * Turn on stress dependences one by one or all together?
 */
static int byhalves=1;
/* The homotopy path is numerical; both paths have the same coefficients
 * at lambda=1. Keep the staged path available for the legacy solver. */
void oxide_staged_homotopy(int staged) {byhalves=staged;}
static int xjacob=1;
/*-----------------FE_oxbulk--------------------------------------------
 * The bulk coefficients for the oxide finite element
 * Original: CSR 7/87
 *----------------------------------------------------------------------*/
#define X 0
#define Y 1
#define XX 0
#define YY 1
#define XY 2
static void cap_exp( double arg, double cap, double *f, double *dfda);   /* (2026-12-02, audit S9) */

FE_oxbulk( matco, mat, eps, sig)
     double *matco;
     int mat;
     double *eps;
     double *sig;
{
    double mu, nu, Eyoung, tau, sigc, exx=eps[XX], eyy=eps[YY], exy=eps[XY];
    double s0xx, s0yy, s0xy, s0dp;
	double f, dfda, d0, d1, d2, dfdx, dfdy, dfdt;
	double de00, de01, de02, de10, de11, de12, de20, de21, de22;
        double dfds, sigd;
    int do_stress;
    extern float proc_temp;
    double clam, dlam;
    int nmu;

    if( mat != SiO2) nmu = mat;
    else if( gas_type != H2O) nmu = SiO2;
    else nmu = MAXMAT;

    mu = mu0[ nmu] * exp( mue[ nmu] / (KB * proc_temp));

    /*Calculate the corresponding Young's modulus,
      *using the shear modulus == viscosity analogy*/
    nu = nux[mat];
    Eyoung = mu * 2 * (1 + nu);

    /*Put in plane strain coefficients into the first three positions*/
    plane_strain( Eyoung, nu, matco);
    sig[XX] = s0xx = matco[0] * exx + matco[1] * eyy;
    sig[YY] = s0yy = matco[1] * exx + matco[0] * eyy;
    sig[XY] = s0xy = matco[2] * exy;
	
    do_stress = stress_dep && (mat == SiO2);
    if (do_stress) {
	if( byhalves) {
	    clam = lambda/0.25;
	    if (clam > 1) clam = 1;
	} else {
	    clam = lambda;
	}
	/* The critical stress at this temperature */
	sigc = (clam*Vc!=0)? 2 * 8.62e-5 * 1.6e-12 * proc_temp / (clam*Vc) : MAXFLOAT;

	/* let's be quite certain about it */
	s0dp  = s0xx - s0yy;
	tau = sqrt( 0.25*s0dp*s0dp + s0xy*s0xy);
	if (tau/sigc < 1e-6) do_stress = 0;
    }
	
    if (!do_stress) {
	/*tangential stiffness matrix*/
	matco[10] = matco[14] = matco[0];
	matco[11] = matco[13] = matco[1];
	matco[12] = matco[15] = matco[16] = matco[17] = 0;
	matco[18] = matco[2];
    }
    else {
	/*Just watch me now!*/
	d0 = matco[0];
	d1 = matco[1];
	d2 = matco[2];

	synch2( tau/sigc, &f, &dfda);
	{   /* SUPREM4_VISC_FMIN (2026-11-28, off by default): floor on the Eyring viscosity
	     * factor f = asinh(a)/a.  At the singular nitride corner a grows without bound,
	     * f -> 0 and the flow stiffness goes near-singular: Newton stalls (huge updates,
	     * line-search steps of 1e-6) and half the LOCOS steps are redone at half size.
	     * Below the floor f is constant (derivative 0, tangent consistent). */
	    static double fmin = -1;
	    if (fmin < 0) { const char *o = suprem_option("SUPREM4_VISC_FMIN"); fmin = o ? atof(o) : 0; if (fmin < 0) fmin = 0; }
	    if (fmin > 0 && f < fmin) { f = fmin; dfda = 0; }
	}
	sig[XX] = s0xx * f;
	sig[YY] = s0yy * f;
	sig[XY] = s0xy * f;

	if (!noderiv && picard_viscosity()) {
	    /* Picard (secant) Jacobian: the stress-dependent viscosity f at the
	     * current iterate times the linear operator.  The residual is
	     * unchanged, so the converged flow is the same; the consistent
	     * tangent's df/dsigma terms made Newton's line search stall at the
	     * singular nitride corner (LOCOS: ~14 iterations, 44 assemblies per
	     * step, 84 % of the run). */
	    matco[10] = d0*f; matco[11] = d1*f; matco[12] = 0;
	    matco[13] = d1*f; matco[14] = d0*f; matco[15] = 0;
	    matco[16] = 0;    matco[17] = 0;    matco[18] = d2*f;
	    matco[0] *= f; matco[1] *= f; matco[2] *= f;
	}
	else if (!noderiv) {

	dfdx = dfda/sigc *  0.25*s0dp/tau * (d0-d1);
	dfdy = dfda/sigc * -0.25*s0dp/tau * (d0-d1);
	dfdt = dfda/sigc *       s0xy/tau * d2;

	/* dsig/deps = D0 ( fI + Df.eps ) */
	de00 = f + dfdx*exx; de01 =     dfdy*exx; de02 =     dfdt*exx;
	de10 =     dfdx*eyy; de11 = f + dfdy*eyy; de12 =     dfdt*eyy;
	de20 =     dfdx*exy; de21 =     dfdy*exy; de22 = f + dfdt*exy;
	matco[10] = d0*de00 + d1*de10;
	matco[11] = d0*de01 + d1*de11;
	matco[12] = d0*de02 + d1*de12;
	matco[13] = d1*de00 + d0*de10;
	matco[14] = d1*de01 + d0*de11;
	matco[15] = d1*de02 + d0*de12;
	matco[16] = d2*de20;
	matco[17] = d2*de21;
	matco[18] = d2*de22;
	matco[0] *= f;
	matco[1] *= f;
	matco[2] *= f;
        }
    }

    /* The oxidant diffusivity from B */
    matco[ 5] = Odiff_coeff( mat, gas_type, proc_temp );
    
    /* Stress dependent reduction */
    if (stress_dep) {
	if (byhalves) {
	    if (lambda < 0.5) dlam = 0;
	    else dlam = (lambda - 0.5)/0.5;
	} else {
	    dlam = lambda;
	}
	if (dlam*Vd != 0) {
	    sigd = 8.62e-5 * 1.6e-12 * proc_temp / (dlam*Vd);
/* expl is reserved word in C Standard ISO90 and conflicts with mathcalls */
/* DClark - 18Oct98 */
	    exp_l( 0.5 * (sig[XX] + sig[YY])/sigd, &f, &dfda, dlam);
	    cap_exp( 0.5 * (sig[XX] + sig[YY])/sigd, Dlim, &f, &dfda);   /* (2026-12-02, audit S9) C1 cap */
	    dfds = 0.5 * dfda/sigd;
	}
	else {
	    f = 1.0;
	    dfds = 0.0;
	}
	matco[20] = f;
	if (!noderiv) {
	    if (xjacob) {
		matco[21+XX] = dfds*(matco[10]+matco[13]);
		matco[21+YY] = dfds*(matco[11]+matco[14]);
		matco[21+XY] = dfds*(matco[12]+matco[15]);
	    } else {
		matco[21+XX] = 0;
		matco[21+YY] = 0;
		matco[21+XY] = 0;
	    }
	}
    }
    else {
	matco[20] = 1.0;
	matco[21+XX] = matco[21+YY] = matco[21+XY] = 0;
    }

}


/*-----------------KSUBS------------------------------------------------
 * The surface reaction rate coefficient.
 * Original: CSR 7/87
 *----------------------------------------------------------------------*/
ksubs( rval, sig, n, extra )
    double *rval;		/* List of return values */
    double *sig, *n;		/* Stress tensor, local normal */
    double *extra;		/* Info stored by arrangement with FEconvert */
     
{
    extern float proc_temp;
    double sigr, sign, arg, f1, dfda, dfds1, f2, dfds2, sigt, sigh;
    double rlam, noni=extra[0], conc=extra[1], rho;

    rval[3] = Orr( proc_temp, gas_type, n, noni);
    rho = (1 - alpha[SiO2][Si])/alpha[SiO2][Si];
    rval[4] =  rho / N1( gas_type, SiO2);
    if( gas_type == O2)
	rval[10] = rho * ThinOxideCorr( LenEff( (float) conc, (float) rval[3]), n);
    else
	rval[10] = 0.0;
    
    /* Stress dependent reduction */
    if (stress_dep) {
	if( byhalves) {
	    if (lambda < 0.25) rlam = 0;
	    else if (lambda > 0.5)  rlam = 1;
	    else rlam = (lambda - 0.25) / 0.25;
	} else {
	    rlam = lambda;
	}
	if (rlam*Vr != 0) {
	    sigr = 8.62e-5 * 1.6e-12 * proc_temp / (rlam*Vr);
	    sign = sig[XX]*n[X]*n[X] + sig[YY]*n[Y]*n[Y] + 2*sig[XY]*n[X]*n[Y];

	    arg = sign/sigr;
/* expl is reserved word in C Standard ISO90 and conflicts with mathcalls */
/* DClark - 18Oct98 */
	    exp_l( arg, &f1, &dfda, rlam);
	    cap_exp( arg, 1.0, &f1, &dfda);   /* (2026-12-02, audit S9) C1 cap */

	    dfds1 = dfda/sigr;

	}
	else {
	    f1 = 1.0;
	    dfds1 = 0;
	}
	if (rlam * Vt != 0) {
	    sigt = 8.62e-5 * 1.6e-12 * proc_temp / (rlam*Vt);
	    sigh = sig[XX]*n[Y]*n[Y] + sig[YY]*n[X]*n[X] - 2*sig[XY]*n[X]*n[Y];
	    
	    arg = sigh/sigt;
/* expl is reserved word in C Standard ISO90 and conflicts with mathcalls */
/* DClark - 18Oct98 */
	    exp_l( arg, &f2, &dfda, rlam);
	    cap_exp( arg, 1.0, &f2, &dfda);   /* (2026-12-02, audit S9) C1 cap */

	    dfds2 = dfda/sigt;

	}
	else {
	    f2 = 1.0;
	    dfds2 = 0;
	}
	if( xjacob) {
	    rval[XX] = rval[3] * (f2 * dfds1 * n[X]*n[X] + f1 * dfds2 * n[Y]*n[Y]);
	    rval[YY] = rval[3] * (f2 * dfds1 * n[Y]*n[Y] + f1 * dfds2 * n[X]*n[X]);
	    rval[XY] = rval[3] * (f2 * dfds1 - f1 * dfds2) * 2*n[X]*n[Y];
	} else {
	    rval[XX] = rval[YY] = rval[XY] = 0;
	}
	rval[5] = f1*f2;
    }
    else {
	rval[XX] = rval[YY] = rval[XY] = 0;
	rval[5] = 1.0;
    }
}
    

/* (2026-12-02, audit S9) thin-oxide correction of the surface velocity from
 * the CURRENT finite-element oxidant value (the D dof), with its derivative.
 * ksubs() stores it from the oxidant concentration of the previous diffusion
 * step (extra[1]) with no Jacobian; triox_bc() now evaluates it at the Newton
 * iterate.  d toc / dC by a central difference (ThinOxideCorr / LenEff are
 * tabulated in single precision elsewhere). */
double toc_current( conc, ks0, n, dtoc)
    double conc, ks0, *n, *dtoc;
{
    double rho, h, tp, tm, t0;
    *dtoc = 0.0;
    if (gas_type != O2) return 0.0;
    rho = (1 - alpha[SiO2][Si])/alpha[SiO2][Si];
    t0 = rho * ThinOxideCorr( LenEff( (float) conc, (float) ks0), n);
    if (conc <= 0) return t0;
    h = 1e-3 * conc;
    tp = rho * ThinOxideCorr( LenEff( (float) (conc + h), (float) ks0), n);
    tm = rho * ThinOxideCorr( LenEff( (float) (conc - h), (float) ks0), n);
    *dtoc = (tp - tm) / (2 * h);
    return t0;
}


/*-----------------ThermSig---------------------------------------------
 * Evaluate the thermal stresses.
 *----------------------------------------------------------------------*/
static double istrain[MAXMAT][3];
static double istress[MAXMAT][3];

ThermSig( temp1, temp2)
    float temp1, temp2;
{
    int r, m, l;
    float string_to_real(), Ta, dT, exp, temp, alph;
    static float wg3[3]={5.0/9.0, 8.0/9.0, 5.0/9.0}, lg3[3] = {-0.7745966692, 0, 0.7745966692};
    int used[MAXMAT];
    
    for (m = 0; m < MAXMAT; m++) {
	istrain[m][XX] = istrain[m][YY] = istrain[m][XY] = 0;
	used[m] = 0;
    }
    for (r = 0; r < nreg; r++)
	used[ mat_reg(r)] = 1;

    Ta = 0.5*(temp1+temp2);
    dT = 0.5*(temp2-temp1);
    if (dT > -1e-3 && dT < 1e-3) return;

    /* For each material, integrate the lcte from temp1 to temp2 */
    /* Use simple 3-pt Gaussian integration */
    for (m = 0; m < MAXMAT; m++) {
	if (!used[m]) continue;
	if (!atherm[m]) continue;
	exp = 0;
	for (l = 0; l < 3; l++) {
	    temp = Ta + lg3[l]*dT;
	    fmacro("T", temp, "%12e");
	    alph = string_to_real( atherm[ m], -1.0);
	    umacro("T");
	    if (alph < 0) return;
	    exp += wg3[l] * alph;
	}
	exp *= dT;
	istrain[ m][XX] = istrain[m][YY] = exp;
    }
}

/*-----------------AddIntSig--------------------------------------------
 * Add nitride intrinsic stress, assuming it is all Sxx.
 *----------------------------------------------------------------------*/
AddIntSig()
{
    int m;
    for (m = 0; m < MAXMAT; m++)
	istress[m][XX] = IntStress[m];
}
    
plane_strain(E, v, matco)
    double E,v, *matco;
{
    matco[0] = E * (1-v) / ((1+v)*(1-2*v));
    matco[1] = E *  v    / ((1+v)*(1-2*v));
    matco[2] = E         / ((1+v)*  2    );
}



/*-----------------SUP4_ECOEFF------------------------------------------
 * Coefficients for the elasticity solver.
 * Original: CSR 7/87
 *----------------------------------------------------------------------*/
sup4_ecoeff( matco, mat, eps, sig)
     double *matco;
     int mat;
     double *eps, *sig;
{
    int i; double feps[3];
    for (i = 10; i < 20; i++) matco[i] = 0;

    feps[XX] = eps[XX] + istrain[ mat][XX];
    feps[YY] = eps[YY] + istrain[ mat][YY];
    feps[XY] = eps[XY] + istrain[ mat][XY];
    
    plane_strain( E[mat], pr[ mat], matco);
    
    sig[XX] = matco[0] * feps[ XX] + matco[1] * feps[ YY];
    sig[YY] = matco[1] * feps[ XX] + matco[0] * feps[ YY];
    sig[XY] = matco[2] * feps[ XY];
    
    sig[XX] += istress[ mat][XX];
    sig[XY] += istress[ mat][XY];
    sig[YY] += istress[ mat][YY];
    return(0);
}

extern double asinh();
synch2( arg, val, deriv)
     double arg, *val, *deriv;
{
    double s;
    if (arg > -1e-6 && arg < 1e-6) {
	*val = 1; *deriv = 0;
    }
    else {
	s = asinh( arg);
	*val = s/arg;
	*deriv = (1/cosh(s) - *val)/arg;
    }
}

/* (2026-12-02, audit S9) C1 upper cap of the stress factor f = exp(arg).
 * The former "if (f > cap) {f = cap; dfda = 0;}" had a slope jump at
 * arg = ln(cap) -- for the reaction-rate factors (cap 1) exactly at zero
 * normal stress, where planar oxidation sits.  Now: f = exp(arg) below
 * ln(cap) - d, f = cap at and above ln(cap) (unchanged there, so the stress-free
 * rate is exact), and a monotone cubic Hermite blend in between matching value
 * and slope at both ends (largest deviation from min(exp, cap) ~ d/7 of cap = 0.7 %, d = 0.05). */
static void cap_exp( double arg, double cap, double *f, double *dfda)
{
    const double d = 0.05;
    double L, a0, p0, u, diff;
    if (!(cap > 0)) return;
    L = log(cap);
    a0 = L - d;
    if (arg >= L) { *f = cap; *dfda = 0; return; }
    if (arg <= a0 || a0 < -4.6) {          /* exp region (or the rational tail: hard cap as before) */
	if (*f > cap) { *f = cap; *dfda = 0; }
	return;
    }
    /* Express the cubic Hermite blend in u = (L - arg)/d = 1 - t so f and dfda
     * suffer no catastrophic cancellation as arg approaches the cap L. */
    p0 = exp(a0);                          /* value and slope of exp at the blend start */
    u = (L - arg) / d;
    diff = cap - p0;
    *f = cap - u*u * ((3.0 - 2.0*u)*diff - (1.0 - u)*d*p0);
    *dfda = u * (6.0*(1.0 - u)*diff - (2.0 - 3.0*u)*d*p0) / d;
}

/* expl is reserved word in C Standard ISO90 and conflicts with mathcalls */
/* DClark - 18Oct98 */
exp_l( arg, f, dfda, lambda)
    double arg, *f, *dfda, lambda;
{	
    double argLim, eargl;
    argLim = 4.6;
    eargl = exp( argLim);
    
    if (arg < -argLim) {
        /* Rational tail matched in value and slope to exp(-argLim).
         * The old arg+1 denominator jumped by a factor 3.6 at the seam,
         * making the constitutive residual discontinuous for Newton. */
        double denominator=1-argLim-arg;
        *f=1/(eargl*denominator);
        *dfda=*f/denominator;
    }
    else {
	*f = exp(arg);
	*dfda = *f;
    }
}

#ifdef DEBUG
test_bulk(ex, ey, ez, dx, dy, dz)
     double ex, ey, ez, dx, dy, dz;
{
    double matco[30], matco1[30], sig[3], eps[3], sig1[3], a, b, c, det, i0, i1, i2; 
    nux[ SiO2] = 0.499; mu0[ SiO2] = 2413.9; mue[ SiO2] = 2.525; proc_temp=1273; Vc=200e-24;
    stress_dep = 1;


    eps[XX] = ex; eps[YY] = ey; eps[XY] = ez;
    FE_oxbulk( matco, SiO2, eps, sig);

    eps[XX] += dx; eps[YY] += dy; eps[XY] += dz;
    FE_oxbulk( matco1, SiO2, eps, sig1);

    
    printf("%g %g\n", sig1[XX]-sig[XX], matco[10]*dx + matco[11]*dy + matco[12]*dz);
    printf("%g %g\n", sig1[YY]-sig[YY], matco[13]*dx + matco[14]*dy + matco[15]*dz);
    printf("%g %g\n", sig1[XY]-sig[XY], matco[16]*dx + matco[17]*dy + matco[18]*dz);
    printf("%g %g\n", matco1[20]-matco[20],
	   matco[21+XX]*dx + matco[21+YY]*dy + matco[21+XY]*dz);
}
#endif

#ifndef HAVE_ASINH
double asinh( arg)
     double arg;
{
    double s, delta;

    /* Initial guess */
    if (arg > 2) s = log(2*arg);
    else if (arg < -2) s = -log(-2*arg);
    else s = arg;

    /* Newton loop */
    do {
	delta = (arg - sinh(s))/cosh(s);
	s += delta;
    }
    while (delta > 1e-12 || delta < -1e-12);
    return(s);
}
#endif
