/* date: 05 jul 85 (mje)
 *
 * "zeqv" : Find the equivalent dose through a given depth.
 *
 * calling sequence:
 *	double
 *	zeqv(dose, dx, kp)
 *
 * where:
 *	<return>	- (double) depth over which Dose extends.
 *	dose		- (double) Dose over which to find an 'zeqiv'
 *	dx		- (double) Delta x to use in calculations.
 *	kp		- (double []) Pearson constants.
 *
 * notes:
 *	> What happens if the target dose is too large for the implantation
 *	  parameters?
 *
 * written: Michael Eldredge (apr 85)
 *
 * imp_zeqv.c	5.1	7/3/91	12:08:46
 */

#include <stdlib.h>
#include <math.h>
#define  abs(V) ((V) < 0.? -(V) : (V))

/* Offsets to the Pearson-IV constants array */
#include "global.h"
#include "constant.h"
#include "implant.h"

double
zeqv(dose, qtot, dx, bt, data)
	double	 dose ;
	double	 qtot ;
	double	 dx ;
	double bt;
	struct imp_info	 *data ;
	{

    double target, remaining, width, slope, discriminant, fraction, denominator, xk, xk1;
    struct cum *c;
    int lo, hi, k;

    if (!(dx>0) || !(qtot>0) || !(data->area>0) || !isfinite(dose))
        return NAN;
    if(dose<=0)return 0;
    if(dose>=qtot)return data->maxz;
    target=(dose/qtot)*data->area*1e4;
    c = imp_cum(data, dx);           /* cumulative profile (imp_qeqv.c) */
    if (target >= c->q[c->n]) return data->maxz;
    lo = 0; hi = c->n;               /* q[lo] <= target < q[hi] */
    while (hi - lo > 1) { k = (lo + hi) / 2; if (c->q[k] <= target) lo = k; else hi = k; }
    xk = lo * dx; xk1 = (hi == c->n) ? data->maxz : hi * dx;
    width = xk1 - xk;
    /* Invert this trapezoid, keeping the solution inside its bracket. Dividing the
     * excess by the right endpoint value is unbounded when the profile falls to zero. */
    remaining=(target-c->q[lo])/width;
    slope=c->v[hi]-c->v[lo];
    discriminant=fmax(0.0,c->v[lo]*c->v[lo]+2*slope*remaining);
    denominator=c->v[lo]+sqrt(discriminant);
    fraction=denominator>0 ? 2*remaining/denominator:0;
    fraction=fmin(1.0,fmax(0.0,fraction));
    return xk+width*fraction;
}
