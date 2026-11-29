/* date: 05 jul 85 (mje)
 *
 * "qeqv" : Find the equivalent dose through a given depth.
 *
 * calling sequence:
 *	double
 *	qeqv(xdep, dx, kp)
 *
 * where:
 *	<return>	- (double) Dose through 'xdep'.
 *	xdep		- (double) Depth through which to calculate dose.
 *	dx		- (double) Delta x to use in calculations.
 *	kp		- (double []) Pearson constants.
 *
 * written: Michael Eldredge (apr 85)
 *
 * imp_qeqv.c	5.1	7/3/91	12:08:40
 */

#include <stdlib.h>
#include <string.h>
#include <math.h>
#define  abs(V) ((V) < 0.? -(V) : (V))

/* Offsets to the Pearson-IV constants array */
#include "global.h"
#include "constant.h"
#include "implant.h"

/* Cumulative profile (2026-11-29).  The equivalent-depth chain integrates the profile
 * for every column and layer; a heavy channeling tail is cut off very deep (maxz), and
 * the integrals from zero cost tens of thousands of steps each (11 s for one
 * dual-Pearson implant on a 15k-node mesh).  The profile is now integrated once per
 * set of constants on the grid x_k = k dx (trapezoids, as before) and read back with
 * the trapezoid of the linear interpolant inside a step. */
#define NCUM 64
static struct cum C[NCUM];
static int ncum, nextcum;

/* the cache lives for one implant: do_implant() resets it */
void imp_cum_reset(void)
{
    int i;
    for (i = 0; i < ncum; i++) { free(C[i].v); free(C[i].q); }
    ncum = nextcum = 0;
}

struct cum *imp_cum(struct imp_info *d, double dx)
{
    double key[9];
    int i, k;
    struct cum *c;
    for (k = 0; k < 5; k++) key[k] = d->vert[k];
    key[5] = d->maxz; key[6] = d->area; key[7] = dx; key[8] = imp_model;
    for (i = 0; i < ncum; i++)
        if (!memcmp(C[i].key, key, sizeof key)) return &C[i];
    if (ncum < NCUM) c = &C[ncum++];
    else { c = &C[nextcum]; nextcum = (nextcum + 1) % NCUM; free(c->v); free(c->q); }
    memcpy(c->key, key, sizeof key);
    c->n = (int)ceil(d->maxz / dx);
    if (c->n < 1) c->n = 1;
    c->v = malloc(sizeof(double) * (c->n + 1));
    c->q = malloc(sizeof(double) * (c->n + 1));
    c->q[0] = 0;
    for (k = 0; k <= c->n; k++) {
        double x = (k == c->n) ? d->maxz : k * dx;
        c->v[k] = imp_vert(x, d);
        if (k > 0) c->q[k] = c->q[k-1] + 0.5 * (c->v[k] + c->v[k-1]) * (x - (k - 1) * dx);
    }
    return c;
}

/* integral of the profile from 0 to x (um x profile units) */
double imp_cum_at(struct cum *c, double x, double dx, double maxz)
{
    int k;
    double xk, xk1, vl;
    if (x <= 0) return 0;
    if (x >= maxz) return c->q[c->n];
    k = (int)(x / dx);
    if (k >= c->n) k = c->n - 1;
    xk = k * dx; xk1 = (k + 1 == c->n) ? maxz : (k + 1) * dx;
    vl = c->v[k] + (c->v[k+1] - c->v[k]) * (x - xk) / (xk1 - xk);
    return c->q[k] + 0.5 * (c->v[k] + vl) * (x - xk);
}

double
qeqv(xst, xen, qtot, dx, data)
double	 xst, xen ;
double	 qtot ;		/* total possible dose */
double	 dx ;
struct imp_info	 *data ;
{
    double x, end;
    struct cum *c;

    if (!(dx>0) || !(data->area>0) || !isfinite(xst) || !isfinite(xen))
        return NAN;
    x=fmax(0.0,xst);
    end=fmin(xen,data->maxz);
    if(end<=x)return 0;
    c = imp_cum(data, dx);
    return (imp_cum_at(c, end, dx, data->maxz) - imp_cum_at(c, x, dx, data->maxz))*1e-4*qtot/data->area;
}
