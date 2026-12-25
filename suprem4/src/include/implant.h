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
/*   implant.h                Version 5.1     */
/*   Last Modification : 7/3/91 08:55:07 */

#ifdef STATIC_ALLOCATION_TIME
#define EXTERN
#else
#define EXTERN extern
#endif

/*the structures for the rectangular mesh*/
struct rect_nd {
    int mat;
    double conc;
    double dam;
};

struct rect_pt {
    int nn;
    struct rect_nd *nd;
};

/* layers along one beam column: mesh crossings plus the two side pads */
#define SURF_MAXL (4*MAXMAT)
struct surf_info {
    int nmat;
    int mat[SURF_MAXL];		/*materials*/
    double top[SURF_MAXL];	/*effective depth for material*/
    double bot[SURF_MAXL];	/*effective depth for material*/
    double lft[MAXDIM];		/*the left and right edges*/
    double rht[MAXDIM];		/*the left and right edges*/
    struct surf_info *next;
};

/* a beam column of one implant component, ready for the node averages (imp_cell.c): its range u0..u1
 * across the beam, the slope m of its surface through uc, the dose it carries, and for every layer of
 * the stack the equivalent-depth offset and whether any dose is left there */
struct beam_col {
    double u0, u1, uc, m, dose;
    struct surf_info *s;
    double bias[SURF_MAXL];
    int live[SURF_MAXL];
};
struct imp_info;
extern void imp_cell_component(struct beam_col *col, int ncol, struct imp_info *Idat, double maxlat, double *gain);
extern void imp_cell_store(double *gain, int sol);
extern void imp_cell_start(void);
extern double imp_cell_resolution(double *h, double *sig);

/*define ions which are not also impurities*/
#define BF2 	-1
#define FLUORINE -2	/* damage only (pre-amorphization); no fluorine species is kept (2026-12-09) */

/*is there a manual overide value set for the implant*/
int override;
double Rp, delRp, Rgam, Rkurt;

/*the ignore distance separator*/
#define ERR	1.0e-10

/*is the value within ERR of the coordinate*/
#define WITHIN(A, B) ( ((A)-(B) < ERR) && ((B)-(A) < ERR) )

/* A good dx to use in integrating charge, etc. */
#define  PRS_DX 5.0e-4

/*a data structure to hold the various interesting constants*/
struct imp_info {
    double maxz;	/* Max allowable input to Pearson func */
    double area;	/* Area for this Pearson curve */
    double lat[2];	/* The lateral standard deviation*/
    double vert[5];	/* Vertical information array*/
    double dam[8];	/* Damage characterization */
    };

/*lateral distribution*/
#define LATSIG 0
#define LATAREA 1
    
/* Pearson distribution offsets */
#define	 PRS_A0    0
#define  PRS_B0    1
#define  PRS_B2    2
#define	 PRS_RP	   3		/* Projected range */
#define	 PRS_PEAK  4		/* Value at the centre */

/* Gaussian distribution offsets */
#define	 GUS_RP    0
#define  GUS_SIG   1

/* dual Pearson (imp_dual.c): two components, r * P1 + (1 - r) * P2 */
struct dual_rec { double rp[2], sig[2], gam[2], kurt[2], lat[2], ratio, rot_used; };
extern int dual_lookup(int ion, double energy, double dose, double tilt_deg, double rot_deg, struct dual_rec *d);
extern const char *dual_table_name(void);
/* tilt dependence of the normal-incidence moments (imp_tilt.c): vertical range and
 * straggle as ratios, skewness and kurtosis as differences, lateral spreads along the
 * tilt plane and normal to it as ratios to the normal-incidence lateral straggle */
struct tilt_factors { double rp, sig, dgam, dbeta, lat_tp, lat_n, tilt_used; };
extern const char *tilt_table_name(void);
extern int imp_tilt_factors(int ion, int mat, double energy, double tilt_deg, struct tilt_factors *f);
EXTERN int imp_dual;            /* dualpearson requested */
EXTERN int imp_dechannel;       /* layers above the silicon reduce channeling (dechannel=) */
EXTERN int imp_comp;            /* component being set up: 0 or 1 */
EXTERN double imp_tilt_deg;     /* implant angle (tilt), degrees */
EXTERN double imp_rot_deg;      /* wafer rotation (twist), degrees */
EXTERN double imp_dose_now;     /* implant dose, cm-2 */
/* implant damage (imp_damage.c, 2026-12-09): with imp_damage_mode set, setprs gives the moments of
 * the Kinchin-Pease vacancy profile (sup4gs.dam) instead of the ion's range */
EXTERN int imp_damage_mode;
extern int dam_lookup(int ion, int mat, double e, double *vac, double *rp, double *sig, double *gam,
                      double *beta, double *lat);
extern double dam_eff(int ion);
extern const char *dam_table_name(void);
EXTERN int override2;           /* deck gives both components + ratio */
EXTERN double Rp2, delRp2, Rgam2, Rkurt2, Rratio;

/*the type of vertical distribution*/
EXTERN int imp_model;
#define PEARS 1
#define GAUSS 2
#define MONTE 3

/* Monte Carlo BCA implant options (implant/mc_implant.c) */
struct mc_opts {
    int n_ions;
    int amorphous;
    int seed;
    int dyn_damage;
    int split;
    int mult_rot;
    int calc_iv;
    double temp_K;
    double tilt_deg;
    double rot_deg;
    double dam_factor;
};
extern int do_mc_implant(int ion, double dose, double energy, const struct mc_opts *opts,
                         int sol, int isol, int vsol);

/*damage parameters for silicon*/
#define DAM_A1  0
#define DAM_A2  1
#define DAM_A3  2
#define DAM_NV	3
#define DAM_C1  4
#define DAM_C2  5
#define DAM_Z0  6
#define DAM_WT  7

/* undefine this if your machine doesn't like register vars (esp. with -O) */
#define  Y_SLICE  TRUE 		/* get_edge() direction, want a y-slice */
#define  X_VAL  0		/* cord[X_VAL] is an X value */
#define  Y_VAL  1		/*   .... similar idea .... */

/*various double functions*/
extern double imp_vert();
extern double prson();
extern double zeqv(double dose,double qtot,double dx,double bt,struct imp_info *data);
extern double qeqv(double xst,double xen,double qtot,double dx,struct imp_info *data);
/* cumulative profile cache (imp_qeqv.c): v = profile, q = its integral, on x_k = k dx */
struct cum { double key[9]; int n; double *v, *q; };
extern void imp_cum_reset(void);
extern struct cum *imp_cum(struct imp_info *d, double dx);
extern double imp_cum_at(struct cum *c, double x, double dx, double maxz);
extern double dam_vert();
extern double dam_lat();

#define IMP_LAT( A, B, C ) (0.5 * ( erf((B)/(A)) - erf((C)/(A)) ) )
