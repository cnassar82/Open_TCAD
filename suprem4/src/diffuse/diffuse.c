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
/*   diffuse.c                Version 5.1     */
/*   Last Modification : 7/3/91 10:50:02 */

#include <stdio.h>
#include "thin_film.h"
#include "suprem_options.h"
#include <setjmp.h>
#include <unistd.h>
#include <sys/times.h>
#include <math.h>

#include "global.h"
#include "constant.h"
#include "geom.h"
#include "diffuse.h"
#include "defect.h"
#include "matrix.h"
#include "impurity.h"
#include "material.h"
#include "expr.h"
#include "material_domain.h"


/************************************************************************
 *									*
 *	diffuse( par, param ) - diffuse solves the partial differential *
 *  equations associated with the diffusion process.     		*
 *									*
 *  Original:	MEL	1/85						*
 *									*
 ************************************************************************/
int diffuse( char *par, struct par_str *param )
{
    float time, temp, cs;
    struct tms before, after;
    int cont;
    int dump;
    int r;
    char *movie;

    if( InvalidMeshCheck()) return( -1);
    material_domain_normalize();

    /*change the solution flags from the default configuration*/
    CLEAR_FLAGS(Psi, ALL_FLAGS);
    SET_FLAGS(Psi, (PSEUDO | MOBILE | DIFFUSING | STEADY | LOCKSTEP) );

    {   /* activation kinetics: equilibrium until a time step sets the step size */
	extern double act_dt; extern int act_kinetic;
	extern double act_tau0[];
	act_dt = 0.0; act_kinetic = 0;
	/* the activation kinetics keep their state in the active fields: make sure they exist (a
	 * profile-loaded dopant has none; a new field starts at 1, i.e. inactive above act.thresh) */
	if ( act_tau0[B] > 0 || act_tau0[P] > 0 || act_tau0[As] > 0 || act_tau0[Sb] > 0 ) check_active();
	{   /* TED clustering of boron: the cluster inventory (diffuse/active.c boron_clusters) */
	    extern double cl_ac;
	    if ( cl_ac > 0.0 && imptosol[B] != -1 && imptosol[BCL] == -1 ) add_impurity( BCL, 0.0, -1 );
	    {   extern double p_trap_max;   /* phosphorus trapped at Si/SiO2 (diffuse/Phosphorus.c) */
		if ( p_trap_max > 0.0 && imptosol[P] != -1 && imptosol[PTRP] == -1 ) add_impurity( PTRP, 0.0, -1 ); }
	    {   extern double cl_mmax;   /* interstitials bound in the clusters (S-dependent buffer, diffuse/Interst.c) */
		if ( cl_ac > 0.0 && cl_mmax > 0.0 && imptosol[BCL] != -1 && imptosol[BCLI] == -1 ) add_impurity( BCLI, 0.0, -1 ); }
	}
    }
    time = get_float( param, "time" ) * 60;		/*convert to seconds*/
    last_temp = temp = get_float( param, "temp" ) + 273; 	/*convert to Kelvin*/
    cont = is_specified( param, "cont" ) && get_bool( param, "cont" );
    if (get_bool (param, "argon")) gas_type = GAS_ARGON;
    if (get_bool (param, "nitrogen")) gas_type = GAS_ARGON;
    if (get_bool (param, "ammonia")) gas_type = GAS_ARGON;
    if (get_bool (param, "dryo2")) gas_type = GAS_DRYO2;
    if (get_bool (param, "weto2")) gas_type = GAS_WETO2;
    if (get_bool (param, "antimony")) gas_type = GAS_Sb;
    if (get_bool (param, "arsenic")) gas_type = GAS_As;
    if (get_bool (param, "boron")) gas_type = GAS_B;
    if (get_bool (param, "phosphorus")) gas_type = GAS_P;
    if (get_bool (param, "beryllium")) gas_type = GAS_Be;
    if (get_bool (param, "magnesium")) gas_type = GAS_Mg;
    if (get_bool (param, "selenium")) gas_type = GAS_Se;
    if (get_bool (param, "isilicon")) gas_type = GAS_Si;
    if (get_bool (param, "tin")) gas_type = GAS_Sn;
    if (get_bool (param, "germanium")) gas_type = GAS_Ge;
    if (get_bool (param, "zinc")) gas_type = GAS_Zn;
    if (get_bool (param, "carbon")) gas_type = GAS_C;
    if (get_bool (param, "generic")) gas_type = GAS_G;

    if (is_specified( param, "solid.sol"))
	gas_conc = -1.0;
    else
	gas_conc = get_float( param, "gas.conc" );
    pressure = get_float( param, "pressure");

    dump = get_int (param, "dump");
    movie = get_string( param, "movie" );

    {   /* titanium silicide growth over this anneal (TSUPREM-4 model; before the dopant
	 * diffusion of the step) */
	extern int geometry_core_silicide(double, double, double);
	geometry_core_silicide(temp - 273, temp - 273, time);
    }

    /* Negligible thermal budget (2026-11-28): below SUPREM4_MIN_DIFFUSION_TEMP (C,
     * default 700; suprem_options.h) an inert anneal moves no dopant (boron: sqrt(D t) < 1 A per hour at
     * 600 C) and the models, calibrated for ~700-1200 C, underflow to NaN (a 400 C
     * metal sinter failed at t=0 in every structure).  Time passes, nothing is solved. */
    if (!oxidizing && gas_type != GAS_B && gas_type != GAS_P && gas_type != GAS_As && gas_type != GAS_Sb) {
	const char *mt = suprem_option("SUPREM4_MIN_DIFFUSION_TEMP");
	const double tmin = mt ? atof(mt) : 0;
	if (tmin > 0 && temp - 273 < tmin) {
	    fprintf(stderr, "[diffuse] %.0f C is below %.0f C: negligible diffusion, step skipped (%.4g min)\n",
		    temp - 273, tmin, time / 60);
	    total += time;
	    return(0);
	}
    }

    /*if we are oxidizing the wafer, drop down a initial layer to work on*/
    fprintf(stderr, "[DIAG] diffuse: gas_type=%d cont=%d oxidizing=%d\n",
            gas_type, cont, oxidizing);
    if ( oxidizing ) {

	if (!cont) {
	    /* Reset the 1d thickness. */
	    t1d = tinit;

	    /* Add a thin oxide layer to any exposed silicon surfaces.
	     * With the geometry core (2026-11-28): deposited like any film (a
	     * robust union with the existing oxide, merged by material, then the
	     * core's resolution repair) instead of NativeOxide's hand-built cap,
	     * whose walk along a bird's-beak tip after an oxide strip either
	     * self-intersected (panic) or left sub-resolution cap elements in
	     * which the dopant solve diverged (RIT PMOS gate oxidation). */
	    {
		const char *core = getenv("SUPREM4_GEOMETRY_CORE");
		char cmd[200];
		/* any oxide model: etch and deposit use the core whenever it is on */
		const char *mode_nd = suprem_option("SUPREM4_NATIVE_DEPOSIT");
		const int core_on = core && *core && strcmp(core, "0") != 0;
		/* native film no thinner than twice the core's event size (2026-11-29,
		 * SUPREM4_NATIVE_MIN_UM, default 0.002 um with the core): a 10 A film (the
		 * modelrc "initial") equals the event size, so the core saw pinches and
		 * necks along it on every oxidation step (regenerations, oxide split into
		 * point-touching pieces, meshes 7k <-> 45k, a flat-triangle panic) */
		double tnat = tinit;
		if (core_on) {
		    const char *mn = suprem_option("SUPREM4_NATIVE_MIN_UM");
		    const double tmin_cm = (mn ? atof(mn) : 0) * 1e-4;
		    if (tnat < tmin_cm) tnat = tmin_cm;
		}
		snprintf(cmd, sizeof cmd, "deposit oxide thick=%.6g divisions=1 space=0.02", tnat * 1e4);
		if (core_on && mode_nd && !strcmp(mode_nd, "always")) {
		    do_str(cmd);
		} else if (core_on && mode_nd) {
		    /* hybrid (default with the core): NativeOxide coats bare
		     * silicon only; where its cap construction fails (a
		     * bird's-beak tip after an oxide strip) the mesh is restored
		     * and the oxide is deposited instead, which also coats old
		     * oxide with tinit (a deposit over everything). */
		    extern jmp_buf *panic_recover;
		    static jmp_buf env;
		    char snap[1024];
		    const char *dir = getenv("SUPREM4_CORE_TMP");
		    snprintf(snap, sizeof snap, "%s/.native_snapshot_%d.str", dir && *dir ? dir : ".", (int)getpid());
		    if (ig2_write(snap, 0, 1.0) < 0) NativeOxide(tnat);
		    else if (setjmp(env) == 0) {
			panic_recover = &env;
			NativeOxide(tnat);
			panic_recover = NULL;
			unlink(snap);
		    } else {
			fprintf(stderr, "[native-oxide] cap construction failed: mesh restored, oxide deposited instead\n");
			if (ig2_read(snap, 0, 1.0) < 0) panic("native oxide: cannot restore the mesh");
			create_db(nn == 0);
			unlink(snap);
			do_str(cmd);
		    }
		} else
		    NativeOxide(tinit);
	    }
            material_domain_normalize();
	    geom("after native oxide deposit");
	}
    }
    else {
	/*check for polysilicon*/
	for(r = 0; (r < nreg) && (mat_reg(r) != Poly); r++);

	/*no poly silicon*/
	if ( r == nreg ) {
	    lose_impurity( XVEL);	lose_impurity( YVEL);   lose_impurity( DELA);
	}
	lose_impurity( O2);	lose_impurity( H2O);
	lose_impurity( Sxx);	lose_impurity( Sxy);	lose_impurity( Syy);

	/* Dopant transport through a dielectric barrier needs the film
	 * resolved through its thickness; a one-element film couples its two
	 * interfaces directly. The film is stationary in this ambient, and
	 * conforming bisection leaves every piecewise-linear field unchanged. */
	{
	    const char *layers=suprem_option("SUPREM4_THIN_FILM_LAYERS");
	    int tf_splits = (layers && atoi(layers)>1) ? thin_film_conform(atoi(layers)) : 0;
	    if(tf_splits) {
		geom("after thin film conformity");
		if (tf_splits > 50) {
		    extern void geometry_core_thin_film_regrid(void);
		    geometry_core_thin_film_regrid();
		}
	    }
	}
    }

    if ( is_specified( param, "gold.surf" ) ) {
	cs = get_float( param, "gold.surf" );
	add_impurity( Au, cs, GAS);
    }

    /*check for any predep cases that are necessary*/
    predep();

    if (!cont) {
	total = 0.0;

	/*compute temperature dependent material stuff*/
	comp_mat( temp );

	/*initialize defects to equilibrium values as a function of temp*/
	init_pseudo( temp );
    }

    /*initialize temperature dependent material stuff*/
    comp_mat( temp );

    /*initialize defects to equilibrium values as a function of temp*/
    init_pseudo( temp );

    /*initialize the diffusion code*/
    if(getenv("SUPREM4_MOTION_TRACE")) {
        int ip, ix, bad = -1;
        for(ip = 0; ip < np && bad < 0; ip++)
            for(ix = 0; ix < mode; ix++)
                if(!isfinite(pt[ip]->vel[ix])) { bad = ip; break; }
        fprintf(stderr, "[DIAG] pre-init_diffuse: n_imp=%d vx=%d vy=%d np=%d vel_bad_point=%d\n",
                n_imp, imptosol[XVEL], imptosol[YVEL], np, bad);
        if(bad >= 0)
            fprintf(stderr, "[DIAG] vel_bad: x=%.17g y=%.17g vx=%.17g vy=%.17g\n",
                    (double)pt[bad]->cord[0], (double)pt[bad]->cord[1],
                    (double)pt[bad]->vel[0], (double)pt[bad]->vel[1]);
    }
    init_diffuse();

    if ( methdata.defmodel == FULLCPL ) {
	printf("***************************************************************\n");
	printf("*                                                             *\n");
	printf("*  Parameter extraction has not been completed for the full   *\n");
	printf("* coupling model.  This model should be considered a research *\n");
	printf("* tool only.                                                  *\n");
	printf("*                                                             *\n");
	printf("***************************************************************\n");
    }

    times(&before);
    /* Continuation reuses the adaptive step for this call only. Do not
     * erase the configured initial step for later independent anneals. */
    solve_time( time, temp, cont ? 0.0 : methdata.init_time, methdata.timemeth,
		dump, movie, cont);
    times(&after);
    print_time("total diffusion time", &before, &after);
    damage_read=FALSE;

    /* Automatic regrid after a long diffusion (profiles have flattened). */
    if (time >= 30 * 60) {
	extern void geometry_core_auto_regrid(const char *, double);
	geometry_core_auto_regrid("auto regrid (diffusion)", 2.0);
    }
    return(0);
}



