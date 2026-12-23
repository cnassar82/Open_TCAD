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
/*   solve_time.c                Version 5.1     */
/*   Last Modification : 7/3/91 10:50:18 */

#include <stdio.h>
#include "suprem_options.h"
#include <stdlib.h>
#include <sys/times.h>
#include <math.h>
#include <assert.h>
#include <string.h>

#include "global.h"
#include "constant.h"
#include "geom.h"
#include "diffuse.h"
#include "impurity.h"
#include "material.h"	/* for the substrate orientation */
#include "matrix.h"
#include "sysdep.h"
#include "device.h"
#include "poly.h"
#include "defect.h"
#include "time_control.h"
#include "expr.h"

#define DAMP 0.9

extern double timed_milne(), timed_trbdf(), timed_hybrid();
extern double start_step(), solstep(), do_oxide(), grid_dt();
extern double do_poly();
extern void film_exchange_step(double, double), film_exchange_done(int);
extern int time_val();
static double state_loss_step(float temp,double *area);
static double rezone_loss_step(float temp);


/************************************************************************
 *									*
 *	solve_time( time, temp, etc. ) - This routine solves the 	*
 *  diffusion equations.  It steps the time algorthim and handles the 	*
 *  coordination of oxide growth and diffusion.	  The variable time 	*
 *  is the length of this temperature step.				*
 *									*
 *  Original:	MEL	12/84						*
 *									*
 ************************************************************************/
extern void predep_solid_update(double temp);
static void ramp_track_defects(float old_temp, float new_temp)
{
    int k, i, m, imps[2] = { I, V };
    extern int arr_alloc_nn;
    double *eq_old[2] = { NULL, NULL }, *eq_new, *deq, *noni_use = noni, *tmp_noni = NULL;
    double told[MAXMAT], tnew[MAXMAT];
    if (fabs((double)new_temp - (double)old_temp) < 0.05) return;
    if (!noni || nn > arr_alloc_nn) {
        tmp_noni = salloc(double, nn);
        for (i = 0; i < nn; i++)
            tmp_noni[i] = (noni && i < arr_alloc_nn) ? noni[i] : 1.0;
        noni_use = tmp_noni;
    }
    deq = salloc(double, nn);
    comp_mat(old_temp);
    init_pseudo(old_temp);
    for (m = 0; m < MAXMAT; m++) told[m] = Tfrac(m);
    for (k = 0; k < 2; k++) {
        int sl = imptosol[imps[k]];
        if (sl < 0 || IS_PSEUDO(imps[k])) continue;
        eq_old[k] = salloc(double, nn);
        get_Cstar(imps[k], nn, old_temp, noni_use, eq_old[k], deq);
    }
    comp_mat(new_temp);
    init_pseudo(new_temp);
    for (m = 0; m < MAXMAT; m++) tnew[m] = Tfrac(m);
    eq_new = salloc(double, nn);
    for (k = 0; k < 2; k++) {
        int sl = imptosol[imps[k]];
        if (!eq_old[k]) continue;
        get_Cstar(imps[k], nn, new_temp, noni_use, eq_new, deq);
        for (i = 0; i < nn; i++) {
            double c = nd[i]->sol[sl];
            if ((nd[i]->mater != Si && nd[i]->mater != Poly) || eq_old[k][i] <= 0.0 || eq_new[i] <= 0.0) continue;
            if (c <= eq_old[k][i])
                c = c * (eq_new[i] / eq_old[k][i]);
            else
                c = eq_new[i] + (c - eq_old[k][i]);
            if (new[sl] && i < arr_alloc_nn) new[sl][i] = c;
            nd[i]->sol[sl] = c;
        }
        free(eq_old[k]);
    }
    /* Track equilibrium trap occupancy Tfrac(T) across temperature ramps so
     * bulk traps do not dump spurious interstitials during ramp-up. */
    if (imptosol[T] >= 0) {
        int st = imptosol[T];
        for (i = 0; i < nn; i++) {
            int mat = nd[i]->mater;
            double c = nd[i]->sol[st];
            if ((mat != Si && mat != Poly) || told[mat] <= 0.0 || tnew[mat] <= 0.0) continue;
            c = c * (tnew[mat] / told[mat]);
            if (c > 1.0) c = 1.0;
            if (c < 0.0) c = 0.0;
            if (new[st] && i < arr_alloc_nn) new[st][i] = c;
            nd[i]->sol[st] = c;
        }
    }
    if (tmp_noni) free(tmp_noni);
    free(eq_new);
    free(deq);
}

solve_time( time, temp, temp_end, ramp_dt, itime, timemeth, dump, movie, cont )
float time;		/*the length of time to take this diffusion/oxidation*/
float temp;		/*the starting temperature (K)*/
float temp_end;		/*the final temperature (K)*/
double ramp_dt;		/*maximum temperature change per timestep during a ramp (K)*/
double itime;
int timemeth; 		/*time step method*/
int dump;	/*frequency of file writes*/
char *movie;		/*the movie command string*/
int cont;
{
    double t;			/*the current time, total*/
    static double del_df;	/*the next delta for the diffusion*/
    static float prev_temp = -1.0;
    double last_ddf;		/* the last delta for the diffusion */
    double Ktd, Kto, Ktp;
    int ramping;
    double dTdt;
    double dt_ramp;
    float cur_temp;
    float time_form();
    struct tms before, after;
    int wrcnt = 1;
    register int i;
    double err = 1.0;
    double *oarea;

    /*set up the loop*/
    t = 0;
    UpdateSymbolic = 0;
    ramping = (fabs((double)temp_end - (double)temp) > 1e-6 && time > 0.0);
    dTdt = ramping ? ((double)temp_end - (double)temp) / (double)time : 0.0;
    dt_ramp = (ramping && ramp_dt > 0.0) ? (ramp_dt / fabs(dTdt)) : MAXFLOAT;
    cur_temp = temp;


    /*initialize the equilibrium defect concentrations*/
    err = start_step( temp, cont, (cont && prev_temp > 0) ? prev_temp : temp );
    printf("estimated first time step %e\n", err);

    /*the time dependent writes*/
    dump_data( total, dump, movie, &wrcnt );

    if ( itime != 0.0 ) del_df = itime;
    /* A structure restart can begin with `continue` before this process has
     * taken any adaptive step. Its static history is then still zero. */
    if(!isfinite(del_df) || del_df<=0)del_df=methdata.init_time;
    /* A restart after implantation/deposition can contain a fast interface
     * relaxation. The requested first step is an upper bound, not a reason
     * to discard the inventory-based startup estimate. */
    if(isfinite(err) && err>0 && err<del_df)del_df=err;
    /* Point-defect initial layer (2026-12-01).  When a segment starts with free interstitials or
     * vacancies far from equilibrium at the anneal temperature (a temperature step on a continued anneal,
     * implant damage loaded as I / V profiles), every point-defect mode relaxes with its own time
     * constant, from ~h^2/D (microseconds at a 2 nm surface mesh with a sink-like surface) to seconds in
     * the bulk.  A larger first step lands inside that layer: the TR stage maps the fast modes to negative
     * values and backward Euler's error estimate stays O(1) for any dt in the layer, so halving runs out
     * of budget.  Start such a segment from a small step and let the controller grow it: each mode has
     * relaxed by the time dt passes its time constant.  Trigger: max over Si / poly nodes of
     * max(C / Ceq, Ceq / C) > 2 for I or V, on a fresh anneal or a continue at a different temperature
     * (a same-temperature continue resumes a consistent state; its rare stiff restarts are handled by the
     * backward-Euler retry in timed_trbdf).  SUPREM4_TSTEP_RESTART_DT sets the step (s; 0 disables). */
    {
        const char *e = getenv("SUPREM4_TSTEP_RESTART_DT");
        double dt0 = e ? atof(e) : 1.0e-6, worst = 1.0;
        int k, imps[2] = { I, V };
        int fresh = !cont || prev_temp < 0 || fabs(temp - prev_temp) > 0.5;
        if (fresh && dt0 > 0 && dt0 < del_df) {
            double *eq = salloc(double, nn), *deq = salloc(double, nn);
            for (k = 0; k < 2; k++) {
                int sl = imptosol[imps[k]];
                if (sl < 0 || IS_PSEUDO(imps[k])) continue;
                get_Cstar(imps[k], nn, temp, noni, eq, deq);
                for (i = 0; i < nn; i++) {
                    double c = nd[i]->sol[sl], r;
                    if ((nd[i]->mater != Si && nd[i]->mater != Poly) || eq[i] <= 0 || c <= 0) continue;
                    r = c > eq[i] ? c / eq[i] : eq[i] / c;
                    if (r > worst) worst = r;
                }
            }
            free(eq); free(deq);
            if (worst > 2.0) {
                if (getenv("SUPREM4_SOLVE_DIAG"))
                    fprintf(stderr,"[time-diag] point defects %.3g x off equilibrium at segment start: first step %g s (was %g)\n",
                            worst, dt0, del_df);
                del_df = dt0;
            }
        }
    }
    last_ddf = del_df;

    /*loop until t = the time at the end of the ride*/
    while ( t < time ) {

	if ( (time - t) <= 1e-12 * (time > 1.0 ? time : 1.0) ) break;
	if ( ramping && ramp_dt > 0.0 ) {
	    /* Temperature-adaptive ramp step: keep full resolution (ramp_dt) within 50 K
	     * of the ramp peak where >90% of Arrhenius diffusion occurs, and relax the
	     * step at lower temperatures where diffusivity is 4x-10000x smaller. */
	    double t_now = (double)temp + dTdt * t;
	    double t_peak = (temp > temp_end) ? (double)temp : (double)temp_end;
	    double below = t_peak - t_now;
	    double mult = 1.0;
	    if ( below > 120.0 ) mult = oxidizing ? 2.0 : 5.0;
	    else if ( below > 50.0 ) mult = 2.0;
	    dt_ramp = (ramp_dt * mult) / fabs(dTdt);
	    if ( del_df > dt_ramp ) del_df = dt_ramp;
	}
	if ( (t + del_df) > time) del_df = time - t;

	if ( ramping ) {
	    float prev_cur = cur_temp;
	    cur_temp = (float)(temp + dTdt * (t + 0.5 * del_df));
	    ramp_track_defects( prev_cur, cur_temp );
	    last_temp = cur_temp;
	} else {
	    cur_temp = temp;
	}
	predep_solid_update( cur_temp );   /* a solid source follows the temperature */

	/*Print some sort of header for the timestep*/
	if (verbose >= V_NORMAL)
	    printf("--------------------\nelapsed time = %g\n", total);
	else if (ramping)
	    printf("Solving %12g + %12g = %12g, %8g%%, T %.1f C, np %d\n",
		   total,del_df, total+del_df, 100*del_df/last_ddf, cur_temp - 273.0, np);
	else
	    printf("Solving %12g + %12g = %12g, %8g%%, np %d\n",
		   total,del_df, total+del_df, 100*del_df/last_ddf, np);
	{   /* point budget (2026-11-28): flag a step that grows the mesh by > 30 % */
	    static int last_np = 0;
	    if (last_np > 0 && np > 1.3 * last_np + 500)
		fprintf(stderr, "[point-budget] points %d -> %d in one step at t=%g s\n", last_np, np, total);
	    last_np = np;
	}

	times(&before);

	/*The oxidation step.  It may cut back the time step */
	extern double prof_now(void), prof_core_write, prof_core_run, prof_core_read, prof_dt_area, prof_dt_coll, prof_dt_bp;
	const int prof = getenv("SUPREM4_PROFILE") != NULL;
	double pt0 = prof ? prof_now() : 0, pt1 = 0, pt2 = 0, pt3 = 0, want_df = del_df;
	double cw0 = prof_core_write, cr0 = prof_core_run, cd0 = prof_core_read;
	extern char prof_area_where[400];
	prof_dt_area = prof_dt_coll = prof_dt_bp = -1; prof_area_where[0] = 0;
	if (oxidizing) {
	    GridSave();
	    Kto = do_oxide(cur_temp,sub_ornt,(gas_type==GAS_WETO2),&del_df);
	}
	else
	    Kto = time - t + 1;

	if (grain_growing) {
            GridSave();
            Ktp = do_poly(cur_temp,&del_df);
        }
        else
            Ktp = time - t + 1;

	/* Re-center ramp midpoint temperature if oxidation/poly cut back del_df */
	if ( ramping && del_df < want_df ) {
	    float prev_cur = cur_temp;
	    cur_temp = (float)(temp + dTdt * (t + 0.5 * del_df));
	    ramp_track_defects( prev_cur, cur_temp );
	    last_temp = cur_temp;
	    predep_solid_update( cur_temp );
	}

	/*solve the time step and get the increase*/
	/* Choose the more conservative of the oxide and diffusion increases */
        {
            const char *control=getenv("SUPREM4_POSITIVITY_STEP");
            if(control && !strcmp(control,"1") && UpdateSymbolic) {
                double bound=rezone_loss_step(cur_temp);
                if(isfinite(bound) && bound>0 && bound<del_df) {
                    if(getenv("SUPREM4_SOLVE_DIAG"))
                        fprintf(stderr,"[time-bound] time=%.17g requested=%.17g depletion=%.17g\n",total,del_df,bound);
                    del_df=bound;
                }
            }
        }
	if (prof) pt1 = prof_now();
	Ktd = solstep( del_df, cur_temp, timemeth, TRUE );
	if (prof) pt2 = prof_now();

	total += del_df;
	t += del_df;

	/* Diagnostic (2026-12-02): SUPREM4_TRACE_BOX="x0,x1,y0,y1,imp" (um, impurity number) prints after
	 * every step the largest value of that impurity per material inside the box; the first time the
	 * silicon maximum crosses each decade from 1e14 up, the structure is written (trace_<decade>.str). */
	{
	    const char *box=getenv("SUPREM4_TRACE_BOX");
	    static int crossed[30];
	    double x0,x1,y0,y1; int ip;
	    if(box && sscanf(box,"%lf,%lf,%lf,%lf,%d",&x0,&x1,&y0,&y1,&ip)==5 && imptosol[ip]>=0) {
		int sl=imptosol[ip],m,best[MAXMAT];double bv[MAXMAT];
		for(m=0;m<MAXMAT;m++){best[m]=-1;bv[m]=0;}
		for(i=0;i<nn;i++) {
		    double x=cordinate(pt_nd(i),0)*1e4,y=cordinate(pt_nd(i),1)*1e4;
		    if(x<x0||x>x1||y<y0||y>y1)continue;
		    m=mat_nd(i);
		    if(m>=0 && m<MAXMAT && nd[i]->sol[sl]>bv[m]){bv[m]=nd[i]->sol[sl];best[m]=i;}
		}
		fprintf(stderr,"[trace] t=%.6g dt=%.4g",total,del_df);
		for(m=0;m<MAXMAT;m++) if(best[m]>=0)
		    fprintf(stderr,"  mat%d max %.3e @(%.5f,%.5f) node %d",m,bv[m],
			    cordinate(pt_nd(best[m]),0)*1e4,cordinate(pt_nd(best[m]),1)*1e4,best[m]);
		fprintf(stderr,"\n");
		if(best[Si]>=0) {
		    int dec=(int)floor(log10(bv[Si]>1?bv[Si]:1));
		    if(dec>=14 && dec<30 && !crossed[dec]) {
			char name[64];extern int ig2_write();
			crossed[dec]=1;snprintf(name,sizeof name,"trace_%d.str",dec);
			ig2_write(name,0,1.0);
			fprintf(stderr,"[trace] wrote %s\n",name);
		    }
		}
	    }
	}

	last_ddf = del_df;
        del_df = min(Ktd, min(Kto, Ktp));

	/* But if given a formula, take that instead */
	if( timemeth == FORM)
	    del_df = time_form( methdata.dtform, total, del_df);

	if( verbose >= V_NORMAL)
	    printf("    new timestep is %g increase %g [Ktd %.2e Kto %.2e]\n", del_df, del_df/last_ddf, Ktd/last_ddf, Kto/last_ddf);

	/* if there is polylayer, calculate grain size */
	if (n_poly>0)
	    for (i=0;i<n_poly;i++){
		poly_gs(i,cur_temp,last_ddf);
		grain_gs(i,cur_temp,last_ddf);
	    }


	/* now remove the nodes we wanted to kill but kept around  */
	/* so their dose would redistribute */
	if (oxidizing || grain_growing) {
	    GridSave();
	    grid_sub( last_ddf );
	}
	if (prof) {
	    extern int prof_fe_warm, prof_fe_cold, prof_fe_full;
	    fprintf(stderr, "[profile-fe] warm %d cold %d full %d\n", prof_fe_warm, prof_fe_cold, prof_fe_full);
	    prof_fe_warm = prof_fe_cold = prof_fe_full = 0;
	    pt3 = prof_now();
	    fprintf(stderr, "[profile] t %.6g want %.4g dt %.4g area %.4g coll %.4g bp %.4g Ktd %.4g Kto %.4g np %d | "
		    "oxide %.3f (core write %.3f run %.3f read %.3f) diffuse %.3f gridsub %.3f | %s\n",
		    total, want_df, last_ddf, prof_dt_area, prof_dt_coll, prof_dt_bp, Ktd, Kto, np,
		    pt1 - pt0 - (prof_core_write - cw0) - (prof_core_run - cr0) - (prof_core_read - cd0),
		    prof_core_write - cw0, prof_core_run - cr0, prof_core_read - cd0, pt2 - pt1, pt3 - pt2, prof_area_where);
	}

	dump_data( total, dump, movie, &wrcnt );

	times(&after);
	print_time("Time for step", &before, &after);

	/* Flush those buffers, you sucker! */
	flushbuf();
    }

    if ( ramping ) {
	comp_mat( temp_end );
	init_pseudo( temp_end );
	last_temp = temp_end;
    }
    prev_temp = temp_end;
}

flushbuf() {fflush( stdout); fflush( stderr); }



/************************************************************************
 *									*
 *	do_oxide() - This routine manages the velocities and the moving	*
 *  boundary set up.							*
 *								 	*
 ************************************************************************/
double do_oxide( temp, ornt, oxhow, dt )
float temp;
int ornt;
int oxhow;
double *dt;
{
    int xv=imptosol[XVEL];
    int yv=imptosol[YVEL];
    int xvst= MAXIMP - 5, yvst = MAXIMP - 6;
    register int i;

    /*just a quick check...*/
    if ( yvst < n_imp ) panic("stack overflowed heap");

    /*save away the old velocities*/
    for(i = 0; i < nn; i++) {
	nd[i]->sol[xvst] = nd[i]->sol[xv];
	nd[i]->sol[yvst] = nd[i]->sol[yv];
    }

    /*solve the growth*/
    oxgrow(temp, ornt, oxhow, dt );

    return( grid_dt ());
}



/************************************************************************
 *									*
 *	solstep() - This was made a separate routine so it could be	*
 *  recursive.  In the case of negative concentrations, the routine	*
 *  splits the timestep in half and takes two steps.			*
 *									*
 *  Original:	MEL	7/87						*
 *									*
 ************************************************************************/
double solstep( del_df, temp, timemeth, compute )
double del_df;
float temp;
int timemeth;
int compute;	/*flag for computation of the split variable*/
{
    double Kt = MAXFLOAT;   /* (2026-12-02) set when there is nothing to solve (n_imp == 0) */
    static unsigned int trial_depth=0, trial_count=0;
    int xv = imptosol[XVEL];
    int yv = imptosol[YVEL];
    register int i,j,sj;
    double tsave;
    struct retry_velocity {
        struct nd_str *node;
        double start[2], end[2];
    } *history=NULL;
    int history_count=0;

    /* Bound the existing recursive retry tree. An unresolvable moving mesh
     * is a reported failed run, with a valid checkpoint, never infinite
     * subdivision or a published successful process stage. */
    if (!trial_depth) trial_count=0;
    if (trial_depth>=16 || ++trial_count>128 || del_df<=0 ||
        !isfinite(del_df) || total+del_df==total) {
        fprintf(stderr,"ERROR: diffusion retry budget exhausted at time=%.17g dt=%.17g "
                "depth=%u trials=%u; writing last valid state to step_failure.str\n",
                total,del_df,trial_depth,trial_count);
        if (ig2_write("step_failure.str",0,1.0)<0)
            fprintf(stderr,"ERROR: could not write failed-step checkpoint\n");
        exit(EXIT_FAILURE);
    }
    trial_depth++;
    tsave = total;

    if (n_imp != 0) {
	film_exchange_step( temp, del_df );   /* one exchange with the films for all stages (film_exchange.c) */
	switch( timemeth ) {
	case TRBDF  :   Kt = timed_trbdf( del_df, temp, compute );
			Kt = (Kt > 1.0)?(DAMP * (Kt - 1.0) + 1.0): Kt;
			if ( (del_df > 1.0) && (Kt < MAXFLOAT / del_df) )
			    Kt = Kt * del_df;
			else if ( del_df <= 1.0 )
			    Kt = Kt * del_df;
			else
			    Kt = MAXFLOAT;
		        break;
	case FORM   :   Kt = timed_trbdf( del_df, temp, FALSE );
		        break;
	}
	film_exchange_done( Kt >= 0.0 );
    }

    /*if Kt is negative split in half and repeat*/
    if ( Kt < 0.0 ) {
	/*back the points up*/
	del_df *= 0.5;

        /* timed_trbdf/do_vel reload velocity history from nd[].sol.
         * Keep it there, not in scratch arrays which the child overwrites.
         * Node objects remain stable when min-fill permutes their indices. */
        if (xv!=-1) {
            history_count=nn;
            history=salloc(struct retry_velocity,history_count);
            for(i=0;i<history_count;i++) {
                history[i].node=nd[i];
                history[i].start[0]=nd[i]->sol[MAXIMP-5];
                history[i].start[1]=nd[i]->sol[MAXIMP-6];
                history[i].end[0]=nd[i]->sol[xv];
                history[i].end[1]=nd[i]->sol[yv];
                nd[i]->sol[xv]=.5*(history[i].start[0]+history[i].end[0]);
                nd[i]->sol[yv]=.5*(history[i].start[1]+history[i].end[1]);
            }
        }

	/*solve first half of step*/
	Kt = solstep( del_df, temp, timemeth, FALSE );

        if (xv!=-1) for(i=0;i<history_count;i++) {
            struct nd_str *node=history[i].node;
            node->sol[MAXIMP-5]=.5*(history[i].start[0]+history[i].end[0]);
            node->sol[MAXIMP-6]=.5*(history[i].start[1]+history[i].end[1]);
            node->sol[xv]=history[i].end[0];
            node->sol[yv]=history[i].end[1];
        }

	total += del_df;

	/*reset the solution space*/
	for( j = 0; j < tm_nsol; j++ ) {
	    sj = tm_sol[j];
	    for(i = 0; i < nn; i++) new[sj][i] = mid[sj][i] = old[sj][i] = nd[i]->sol[sj];
	}

	/*solve second half of step*/
	Kt = solstep( del_df, temp, timemeth, compute );
	total -= del_df;

        if (xv!=-1) for(i=0;i<history_count;i++) {
            struct nd_str *node=history[i].node;
            node->sol[MAXIMP-5]=history[i].start[0];
            node->sol[MAXIMP-6]=history[i].start[1];
            node->sol[xv]=history[i].end[0];
            node->sol[yv]=history[i].end[1];
        }
        free(history);

    }
    total = tsave;
    trial_depth--;
    return( Kt );
}




/************************************************************************
 *									*
 *	dump_data() - Write out stuff at each time step.		*
 *									*
 ************************************************************************/
dump_data( total, dump, movie, cnt )
double total;
int dump;
char *movie;
int *cnt;
{
    char barfname[20];

    *cnt += 1;
    if (*cnt == dump) {
	sprintf(barfname, "s%g", total);
	(void)ig2_write (barfname, /*flip*/ 0, /* scale */ 1.0);
	*cnt = 0;
    }

    if ( movie ) make_movie( movie, total );
}





/************************************************************************
 *									*
 *	time_form()	- Let the user specify a time step.		*
 *									*
 ************************************************************************/

float time_form( expr, total, dt)
    char *expr;
    float total;
    float dt;
{
    float string_to_real();
    double gdt, val;
    char *s, *index();

    /*Calculate the grid-motion-limited time step*/
    if( (s=index( expr, 'g')) != 0 && s[1]=='d' && s[2]=='t') {
	gdt = grid_dt();
	if( gdt != 0)
	    fmacro( "gdt", grid_dt(), "%e");
	else {
	    fprintf( stderr, "*** Sorry, gdt is zero, sticking with timestep = %g\n", dt);
	    return( dt);
	}
    }

    /*Calculate a timestep as an expression using the total time and gdt */
    fmacro( "t", total, "%e");
    fmacro( "dt", dt, "%e");
    val = string_to_real( expr, -1.0);
    if (val < 0) {
	fprintf(stderr, "problems with the formula %s", expr);
	val = dt;	/*constant*/
    }
    umacro( "t");
    umacro( "dt");
    umacro( "gdt");
    return( val);
}


/************************************************************************
 *									*
 *	start_step( temp ) - This routine estimates an initial timestep.*
 *									*
 *  Original:	MEL	10/86						*
 *									*
 ************************************************************************/
double start_step( temp, cont, from )
float temp;
int cont;
float from;	/*temperature the defects are in equilibrium with (K)*/
{
    double *oarea;
    register int j;
    register int i;
    register int cimp;
    int is;
    double del;


    /*compute the total area for use in calculations*/
    oarea = salloc(double, (ned>nn)?ned:nn);
    sum_coeff(oarea);

    /*set up old to compute right hand side*/
    for( j = 0; j < n_imp; j++ )
	for( i = 0; i < nn; i++) old[j][i] = nd[i]->sol[j];
    init_rhs(temp, old, olda, oarea);

    /*set up nodes... (this gets the active concentrations initialized)*/
    for( j = 0; j < n_imp; j++ ) {
	switch( (i = soltoimp[j]) ) {
	case Pa   : cimp = P  ; break;
	case Ba   : cimp = B  ; break;
	case Sba  : cimp = Sb ; break;
	case Asa  : cimp = As ; break;
	case iBea : cimp = iBe; break;
	case iMga : cimp = iMg; break;
	case iSea : cimp = iSe; break;
	case iSia : cimp = iSi; break;
	case iSna : cimp = iSn; break;
	case iGea : cimp = iGe; break;
	case iZna : cimp = iZn; break;
	case iCa  : cimp = iC ; break;
	case iGa  : cimp = iG ; break;
	default: cimp = -1; break;
	}
	if (cimp > 0) {
	    extern double act_tau0[];
	    /* activation kinetics: the stored active field is the memory of the previous step */
	    if ( act_tau0[cimp] > 0.0 ) continue;
	    for( i = 0; i < nn; i++) nd[i]->sol[j] = olda[imptosol[cimp]][i];
	}
    }

    /*this gets the potential initialized..*/
    init_dev(temp);

    /*compute initial values of the steady state variables*/
    steady_state( temp, ss_nsol, ss_sol, new, oarea );

    /* A continue card at a new temperature is an instant ramp: point defects and trap occupancy follow
     * it as they do inside a ramp card (2026-12-23).  They used to keep the values of the old
     * temperature, and the bulk traps then emptied into the wafer (I/I* = 16 after a step up to
     * 1100 C, decaying over two hours).  Here and not earlier: C* needs the noni of init_dev(). */
    if ( cont ) ramp_track_defects( from, temp );

    /*initialize, if needed, the defect concentrations*/
    if ( !damage_read && !cont ) {
	is = imptosol[I];
	get_Cstar( I, nn, temp, noni, new[is], dequ[is] );
	for(i = 0; i < nn; i++) nd[i]->sol[is] = new[is][i];
	is = imptosol[V];
	get_Cstar( V, nn, temp, noni, new[is], dequ[is] );
	for(i = 0; i < nn; i++) nd[i]->sol[is] = new[is][i];
    }
    is = imptosol[T];
    if(is != -1 && !cont )
	for(i = 0; i < nn; i++) nd[i]->sol[is] = Tfrac(nd[i]->mater);

    /*if oxidizing compute some quicky oxide velocities*/
    {
	int faked_vertical = 0;
	if (oxidizing) {
	    /* Don't use a fancy model if we're just looking for rough calc */
	    int save_om = oxide_model;
	    if (oxide_model == O_ELASTIC ||
		oxide_model == O_VISCOUS ||
		oxide_model == O_VISCOEL) {
		oxide_model = O_VERTICAL;
		faked_vertical = 1;
	    }
	    oxide_vel( temp, sub_ornt, (gas_type == GAS_WETO2), 1e-32);
	    oxide_model = save_om;
	}

	/* Initialization above changes potentials and defect fields. Estimate
	 * from the resulting state, not the stale pre-initialization RHS. */
	del=state_loss_step(temp,oarea);

	/* Wipe throwaway O_VERTICAL startup velocities so visco_growth() never
	 * mistakes them for a converged viscous warm start or recovery field. */
	if (faked_vertical) {
	    WipeVel();
	    point_vel();
	}
    }
    free(oarea);
    return del;
}

/* A rezone can create a new fast chemical relaxation. Recompute a startup
 * estimate on the actual current mesh, without reinitializing defects,
 * potentials or physical concentrations. This is a depletion predictor,
 * not a proof of nonlinear TR-BDF2 positivity; trial rejection remains. */
static double rezone_loss_step(float temp)
{
    double *area=salloc(double,(ned>nn)?ned:nn),bound;
    upd_diff(0.0,area,FALSE,TRUE);
    bound=state_loss_step(temp,area);
    free(area);return bound;
}

static double state_loss_step(float temp,double *oarea)
{
    int j,i,is;double del,tmp;
    for(j=0;j<n_imp;j++)for(i=0;i<nn;i++)old[j][i]=nd[i]->sol[j];
    init_rhs(temp,old,olda,oarea);
    /* Only generic conservative, non-pseudo transient equations have M*C
     * storage. Algebraic variables and custom storage laws cannot use this
     * estimate. No zero-area or zero-concentration row can force dt=0. */
    for(del = MAXFLOAT, i = 0; i < tm_nsol; i++) {
	is = tm_sol[i];
	if(IS_PSEUDO(soltoimp[is]) || IS_STEADY(soltoimp[is]) ||
           impur[soltoimp[is]].time_val!=time_val)continue;
	for(j = 0; j < nn; j++) {
	    tmp=diffusion_loss_step(old[is][j],oarea[j],newb[is][j]);
	    if(tmp<del) {
		del=tmp;
		if(getenv("SUPREM4_SOLVE_DIAG"))
		    fprintf(stderr,"[start-diag] imp=%d node=%d mat=%d x=%.5f y=%.5f conc=%.4g area=%.4g rhs=%.4g dt=%.4g\n",
			    soltoimp[is],j,nd[j]->mater,pt[nd[j]->pt]->cord[0]*1e4,pt[nd[j]->pt]->cord[1]*1e4,
			    old[is][j],oarea[j],newb[is][j],tmp);
	    }
	}
    }
    return( del );
}


/*-----------------grid_dt----------------------------------------------
 * The grid-motion-limited time step.
 * This should rarely limit the time step, the diffusion generally being
 * more critical.  The exception is when there is no diffusion.
 * Algorithm is very simple, just the oxide grid criterion / maximum vel.
 *----------------------------------------------------------------------*/
double oxide_relative_dt(int ix, int iy);
double grid_dt()
{
    int ix, iy, i, in;
    int reg1,reg2;
    double vel, maxVel, spacing;
    float rough_perp();

    /*
     * Figure the fastest moving point
     */
    maxVel=0;
    if((ix=imptosol[XVEL]) >= 0 && (iy=imptosol[YVEL]) >= 0) {
	for( i = 0; i < nn; i++) {
	    vel = hypot( nd[ i]->sol[ ix], nd[ i]->sol[ iy]);
	    if( vel > maxVel)
		maxVel = vel;
	}
    }

    if( maxVel == 0) return(MAXFLOAT);


    /*
     * Figure the perpendicular spacing. Usually this is given
     * but sometimes we have to actually figure it out.
     */
    if (grain_growing) spacing  = grain_grid * grain_gdt;
    else spacing  = oxide_grid * oxide_gdt;
    if( spacing <= 0) {

        /* This one isn't supposed to happen */
        if (grain_gdt <= 0) {
            fprintf( stderr, "*** The parameter grain.gdt on the method card is zero, choosing 0.25!\n");
            grain_gdt = 0.25;
        }
        else if (oxide_gdt <= 0) {
            fprintf (stderr, "*** The parameter oxide.gdt on the method card is zero, choosing 0.25!\n");
            oxide_gdt = 0.25;
        }


	/* Look at interface nodes */
	for( i = 0; i < nn; i++)
	    if( nd[ i]->mater == SiO2)
		if( ( in = node_mat( i, Si)) >= 0) {
		    float SilToOx[2], d;
		    assert( 0 == local_normal( in, SiO2, SilToOx));
		    d = rough_perp( nd[ i]->pt, SiO2, SilToOx);
		    if( d > spacing)
			spacing = d;
		}
        /* Look at polyinterface nodes */
        for( i = 0; i < nn; i++)
            if (ask(nd[i],REG_BND) && (pl_interface(i,&reg1,&reg2)) >= 2) {
                float SilToOx[2], d;
                assert( 0 == local_normal2( i, reg2, SilToOx));
                d = rough_perp( nd[ i]->pt, reg2, SilToOx);
                if( d > spacing)
                        spacing = d;
            }

        if (spacing <= 0)
            return( MAXFLOAT);  /* Huh?  Grid movement with no oxide? */
        else
            if (grain_growing) spacing *= grain_gdt / 2;
            else  spacing *= oxide_gdt / 2;

    }

    /* Max dt is distance / velocity */
    {
        double dt = spacing / maxVel, rel = oxide_relative_dt(ix, iy);
        return rel < dt ? rel : dt;
    }
}

/*-----------------oxide_relative_dt------------------------------------
 * Interface motion per step relative to the local oxide thickness
 * (2026-11-28).  A fixed limit (grid.oxide x oxide.gdt) cannot serve a
 * 10 A native oxide and a 6000 A field oxide: 0.25 lets the first step of a
 * gate oxidation move the interface 100 s of growth at once and the
 * following solves fail at any step (RIT PMOS); 0.002 (0.8 A) made
 * thick oxidations take thousands of steps.  Each oxidizing Si/SiO2
 * interface node may move at most SUPREM4_OXIDE_REL_STEP (default 0.05)
 * of the oxide thickness over it (distance to the nearest exposed oxide
 * surface point), with the thickness floored at the 10 A native oxide.
 * Vertical model only: the flow models are limited by the core.
 *----------------------------------------------------------------------*/
double oxide_relative_dt(int ix, int iy)
{
    const char *opt = suprem_option("SUPREM4_OXIDE_REL_STEP");
    double frac = opt ? atof(opt) : 0, best = MAXFLOAT;
    const double floor_cm = 1e-7;
    int i, j, ns = 0;
    float (*surf)[2];
    if (frac <= 0 || oxide_model != O_VERTICAL || ix < 0 || iy < 0) return MAXFLOAT;
    surf = malloc(sizeof(*surf) * (np > 0 ? np : 1));
    if (!surf) return MAXFLOAT;
    for (i = 0; i < np; i++) {
        if (!(is_surf(i))) continue;
        for (j = 0; j < num_nd(i); j++)
            if (nd[nd_pt(i, j)]->mater == SiO2) { surf[ns][0] = xcord(i); surf[ns][1] = ycord(i); ns++; break; }
    }
    if (ns == 0) { free(surf); return MAXFLOAT; }
    for (i = 0; i < nn; i++) {
        double vel, d2 = MAXFLOAT, x, y, thick;
        if (nd[i]->mater != SiO2 || node_mat(i, Si) < 0) continue;
        vel = hypot(nd[i]->sol[ix], nd[i]->sol[iy]);
        if (vel <= 0) continue;
        x = xcord(pt_nd(i)); y = ycord(pt_nd(i));
        for (j = 0; j < ns; j++) {
            double dx = surf[j][0] - x, dy = surf[j][1] - y, q = dx * dx + dy * dy;
            if (q < d2) d2 = q;
        }
        thick = sqrt(d2);
        if (thick < floor_cm) thick = floor_cm;
        if (frac * thick / vel < best) best = frac * thick / vel;
    }
    free(surf);
    return best;
}

/*-----------------int_dose---------------------------------------------
 *----------------------------------------------------------------------*/

int_dose()
{
    register int ie, i, j;
    register int n;
    double dose[MAXIMP];

    for(j = 0; j < n_imp; j++) dose[j] = 0.0;

    for(ie = 0; ie < ne; ie++) {

	for(i = 0; i < 3; i++) {
	    n = tri[ie]->nd[i];

	    for(j = 0; j < n_imp; j++)
		dose[j] += nd[n]->sol[j] * tri[ie]->earea[i];
	}
    }

    for(j = 0; j < n_imp; j++)
	printf("integrated dose of imp %d is %e\n", soltoimp[j], dose[j]);
}
