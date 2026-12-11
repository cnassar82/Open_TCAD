/*************************************************************************
 *									 *
 *     Copyright c 1984 The board of trustees of the Leland Stanford 	 *
 *                      Junior University. All rights reserved.		 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of Stanford University. *
 *									 *
 *************************************************************************/
/*   predep.c                Version 5.1     */
/*   Last Modification : 7/3/91 10:50:08  */

#include <stdio.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "material.h"
#include "diffuse.h"


/************************************************************************
 *									*
 *	predep( ) - This routine checks the gas specified and its type	*
 *  and sets up any initial conditions that may be needed.		*
 *									*
 *  Original:	MEL	6/85						*
 *									*
 ************************************************************************/
static int solid_imp = -1;   /* the dopant of a solid-source predeposition in progress, else -1 */
static int predep_imp = -1;  /* the dopant of any predeposition step in progress (gas.conc or solid.sol) */

/* Transport across a gas interface during a dopant predeposition: the dopant sources these model
 * (planar BN / SiP2O7 sources, doped-glass and POCl3/BBr3 sources) hold the surface at a fixed
 * concentration, so the gas boundary is made fast (1e-3 cm/s, some 1e4 times D/dx at the surface):
 * the surface then sits at gas.conc (Seg = 1), not at the small flux modelrc's Trn allows (boron
 * 2e-9 cm/s at 950 C). Out-diffusion in every other ambient keeps the modelrc transport (2026-12-10). */
double predep_gas_transport(int imp, int mat0, int mat1, double h)
{
    if (predep_imp >= 0 && imp == predep_imp && (mat0 == GAS || mat1 == GAS)) return 1e-3;
    return h;
}
extern double B_solid_sol(double), P_solid_sol(double);

/* Reset the gas concentration of a solid-source predeposition to the solid solubility at temp (K):
 * called by solve_time at the start of every time step, so a ramped deposition (800 -> 950 C at
 * 5 C/min) deposits at the solubility of the moment. Nothing to do for other ambients. */
void predep_solid_update(double temp)
{
    int ie;
    double conc;
    if (solid_imp < 0) return;
    conc = (solid_imp == B) ? B_solid_sol(temp) : P_solid_sol(temp);
    for(ie = 0; ie < np; ie++)
	if ( is_surf(ie) ) {
	    int gn = node_mat(nd_pt(ie,0), GAS);   /* -1: a surface point without a gas node */
	    if (gn >= 0) set_sol_nd( gn, imptosol[solid_imp], conc );
	}
}

/* The end of a diffuse step: no predeposition is in progress any more, so nothing outside the
 * step (a later implant, epitaxy or activation) sees the fast gas transport or the solid source. */
void predep_end(void)
{
    solid_imp = predep_imp = -1;
}

predep( )
{ 
    float conc , Oss();
    int i, j, ie;
    int imp, impa;

    solid_imp = predep_imp = -1;   /* set again below only by a predeposition step */

    /* clear all gas concentrations */
    for( i = 0; i < nn; i++ )
	if ( nd[i]->mater == GAS ) 
	    for( j = 0; j < n_imp; j++ ) 
		if ( IS_DIFFUSE( soltoimp[j] ) ) nd[i]->sol[j] = 0.1 * ABE[soltoimp[j]];

    /*worry about getting the gas right*/
    /*here are checks on all impurity types as they are added*/
    if ( (gas_type != GAS_B) && (gas_type != GAS_As) &&
	 (gas_type != GAS_Sb) && (gas_type != GAS_P) &&
	 (gas_type != GAS_DRYO2) && (gas_type != GAS_WETO2) &&
	 (gas_type != GAS_Be) && (gas_type != GAS_Mg) &&
	 (gas_type != GAS_Se) && (gas_type != GAS_Si) &&
	 (gas_type != GAS_Sn) && (gas_type != GAS_Ge) &&
	 (gas_type != GAS_Zn) && (gas_type != GAS_C) &&
	 (gas_type != GAS_G)
    ) return;

    /*for oxidation, always "predep" XVEL, YVEL*/
    if (gas_type == H2O || gas_type == O2) {
	add_impurity( XVEL, 0.0, -1); 
	add_impurity( YVEL, 0.0, -1);
	add_impurity( DELA, 0.0, -1);
    }

    /*but that's all, unless we're actually diffusing oxidant*/
    if ((gas_type == GAS_DRYO2 || gas_type == GAS_WETO2) &&
	(oxide_model == O_ANALYTIC || oxide_model == O_ERFG ||
	 oxide_model == O_ERF1 || oxide_model == O_ERF2))
	return;

    /*deduce impurity number from gas number: they are the same now*/
    imp = gas_type;

    /*
     *Some time in the misty future this line will read something like
     *conc = solid_solubility (impurity, material, partial_pressure)
     *Better still we will use a material dependent number in the loop.
     *Right now we only have a ss routine for oxidant.
     */
    if (imp == H2O || imp == O2)
	conc = Oss (imp, SiO2);
    else
	conc = gas_conc;

    /* Solid source (diffuse ... solid.sol, gas_conc < 0): the gas holds the dopant at its solid
     * solubility in silicon, so with Seg = 1 against the gas the silicon surface sits at solid
     * solubility, as in SUPREM-III's solidsol (BN and SiP2O7 planar sources, RIT 1991 NPN). The
     * value follows the temperature: predep_solid_update() resets it every time step (2026-12-10). */
    if (conc < 0.0 && imp != H2O && imp != O2) {
	if (imp != B && imp != P) {
	    fprintf(stderr, "diffuse: solid.sol is available for boron and phosphorus only\n");
	    return;
	}
	solid_imp = imp;
	conc = (imp == B) ? B_solid_sol(1273.0) : P_solid_sol(1273.0);   /* reset per step */
    }

    /*make sure selected impurity is in (and complementary ones out)*/
    if (imp == H2O) lose_impurity( O2);
    if (imp == O2)  lose_impurity( H2O);

    add_impurity( imp, 1.0, -1);
    if (imp != H2O && imp != O2) predep_imp = imp;

    /*initialize the active concentration*/
    switch(imp) {
    case As  : impa = Asa;  break;
    case Sb  : impa = Sba;  break;
    case B   : impa = Ba;   break;
    case P   : impa = Pa;   break;
    case iBe : impa = iBea; break;
    case iMg : impa = iMga; break;
    case iSe : impa = iSea; break;
    case iSi : impa = iSia; break;
    case iSn : impa = iSna; break;
    case iGe : impa = iGea; break;
    case iZn : impa = iZna; break;
    case iC  : impa = iCa;  break;
    case iG  : impa = iGa;  break;
    default  : impa = 0;    break;
    }
    if (impa) {
	add_impurity( impa, 1.0, -1 );
	SET_FLAGS(impa, ACTIVE);
    }

    /*set the gas node concs*/
    for(ie = 0; ie < np; ie++) {
	if ( is_surf(ie) ) 
	    set_sol_nd( node_mat(nd_pt(ie,0), GAS), imptosol[imp], conc );
    }
    return;
}
