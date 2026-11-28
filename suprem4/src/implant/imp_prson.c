/* date: 23 apr 85 (mje)
 *
 * "prson" : Calculate the value of a Pierson type-IV distribution.
 *
 * calling sequence:
 *	y = prson(x, a, b0, b2) ;
 *
 * where:
 *	INPUT:
 *	x	- (double) distance from centre of distribution.
 *	a	- (double)
 *	b0	- (double)
 *	b2	- (double)
 *
 *	OUTPUT:
 *	y	- (double) The values of the pierson distribution at X.
 *
 * notes:
 *
 *	Calculates the value of a Pierson Type-IV distribution described 
 *	by:
 *
 *       d f(x)      (x-a) * f(x)        0 < b1*b1/4*b0*b2 < 1
 *       ------ = ------------------
 *         dx     b0 + b1*x + b2*x*x            b1=a
 *
 *
 * written: A. G. Gonzalez (22 jul 77)
 * mod	  : Stephen E. Hansen (20 jan 82)
 *		Translate to RATFOR and addapt to SUPREM-III.
 * mod    : Michael Eldredge  (jul 83)
 *		UNIX conversion to Ratfor using FORTRAN-77.
 * mod    : Michael Eldredge  (apr 85)
 *		Covert to C. Addapt to SUPREM-IV.
 *
 * imp_prson.c	5.1	7/3/91	12:08:38
 */

/* system intinsics : get decls for sqrt(), log(), atan2() */
#include <stdlib.h>
#include <math.h>
#define	 abs(A)	((A) >= 0.0? (A) : -(A))
#define	 min2(A,B)	((A) >= (B)? (B) : (A))
#define	 max2(A,B)	((A) >= (B)? (A) : (B))

#include "global.h"
#include "constant.h"
#include "implant.h"

/* Log of the (unnormalized) Pearson density; -HUGE_VAL outside a limited range.
 * Working in logs keeps near-Gaussian shapes (beta -> 3, b2 -> 0) finite: their
 * log density is the difference of two large terms, whose exponential alone
 * overflows (beta = 3.02 gave exp(788) = inf at the peak, then NaN profiles). */
double
prson_log(x, pc)
	double	 x ;
	struct imp_info	 *pc;		/* Pearson-IV constants */
	{
	double	 b1, disc, f1, f2, f3, f4, f5 ;
	double	 a0 = pc->vert[PRS_A0] ;
	double	 b0 = pc->vert[PRS_B0] ;
	double	 b2 = pc->vert[PRS_B2] ;
	double y1, y2, ymn, ymx;

	b1 = a0 ;
	/* Gaussian limit (gamma = 0, beta = 3): f'/f = (x - a)/b0 */
	if (fabs(b2) < 1e-12) {
		if (fabs(b1) < 1e-15) return (x - a0) * (x - a0) / (2.0 * b0) ;
		/* Pearson III: f'/f = (x - a)/(b0 + b1 x) */
		if (b0 + b1 * x == 0.0 || (b0 + b1 * x) / b1 < 0.0) return -HUGE_VAL ;
		return x / b1 - (a0 + b0 / b1) / b1 * log(fabs(b0 + b1 * x)) ;
		}
	disc = (b1 * b1) - (4.0 * b0 * b2) ;
	f1 = log( abs(b0 + b1 * x + b2 * x * x) ) / (2.0 * b2) ;
	f2 = b1 / b2 + 2.0 * a0 ;
	f3 = 2.0 * b2 * x + b1 ;
	/* Pearson IV */
	if (disc < 0.0) {
		f4 = sqrt(-disc) ;
		f5 = atan2(f3, f4) ;
		return f1 - f2 * f5 / f4 ;
		}
	/* Pearson V and VI have limited range */
	f4 = sqrt(disc) ;
	y1 = -0.5 * (a0 - f4) / b2;
	y2 = -0.5 * (a0 + f4) / b2;
	ymn = min2(y1,y2);
	ymx = max2(y1,y2);
	if ( (a0 < ymn) && (x > ymn) ) return -HUGE_VAL ;
	if ( (a0 > ymn) && (a0 < ymx) && ((x < ymn) || (x > ymx)) ) return -HUGE_VAL ;
	if ( (a0 > ymx) && (x < ymx) ) return -HUGE_VAL ;
	if (disc == 0.0) return f1 + f2 / f3 ;			/* Pearson V */
	f5 = log( abs((f3 - f4) / (f3 + f4)) ) ;		/* Pearson VI */
	return f1 - 0.5 * f2 * f5 / f4 ;
	}

/* Value relative to the peak: exp(log density - log peak density). */
double
prson(x, pc)
	double	 x ;
	struct imp_info	 *pc;
	{
	double l = prson_log(x, pc) ;
	if (l == -HUGE_VAL) return 0.0 ;
	return exp(l - pc->vert[PRS_PEAK]) ;
	}
