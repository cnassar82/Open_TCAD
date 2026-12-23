/* The implant averaged over control volumes (src/implant/imp_cell.c), without SUPREM: the volumes'
 * areas, the integral over them against brute force, the lateral error functions, and the joining of
 * columns.  run_implant_cell.sh builds and runs it. */
#define STATIC_ALLOCATION_TIME
#include <assert.h>
#include "../src/implant/imp_cell.c"

double tr[MAXDIM][MAXDIM];
double prson(double x, struct imp_info *d) { return exp(-x*x); }
void panic(char *s) { puts(s); exit(1); }

static double rnd(void) { return rand() / (RAND_MAX + 1.0); }

static double area_of(double q[5][2], int n)
{
    double a = 0;
    int i;
    for (i = 0; i < n; i++) a += q[i][0]*q[(i+1)%n][1] - q[(i+1)%n][0]*q[i][1];
    return 0.5 * fabs(a);
}

/* the areas of tri_geom: Voronoi, or mixed when obtuse; chp != 0: chp_fix's for obtuse triangles */
static int stored(double p[3][2], int chp, float *w)
{
    double s = 0.5 * fabs((p[1][0]-p[0][0])*(p[2][1]-p[0][1]) - (p[1][1]-p[0][1])*(p[2][0]-p[0][0])), d[3], l[3];
    int i, j, k, o = -1;
    for (i = 0; i < 3; i++) {
	j = (i+1)%3; k = (i+2)%3;
	d[i] = (p[j][0]-p[i][0])*(p[k][0]-p[i][0]) + (p[j][1]-p[i][1])*(p[k][1]-p[i][1]);
	l[i] = (p[j][0]-p[k][0])*(p[j][0]-p[k][0]) + (p[j][1]-p[k][1])*(p[j][1]-p[k][1]);
	if (d[i] < 0) o = i;
    }
    for (i = 0; i < 3; i++) {
	j = (i+1)%3; k = (i+2)%3;
	w[i] = l[j] * d[j] / (16*s) + l[k] * d[k] / (16*s);
    }
    if (o >= 0) {
	j = (o+1)%3; k = (o+2)%3;
	if (chp) {			/* half the side to the obtuse corner, up to its perpendicular */
	    w[j] = l[k] / 8 * 2*s / d[j];
	    w[k] = l[j] / 8 * 2*s / d[k];
	    w[o] = s - w[j] - w[k];
	} else { w[o] = s/2; w[j] = w[k] = s/4; }
    }
    return o;
}

/* the definition: sum over the strips of dose x depth profile x lateral share */
static double at(struct strip *st, int nst, double u, double y)
{
    double f = 0;
    int g, r;
    for (g = 0; g < nst; g++) {
	struct depth_profile *p = st[g].l[0].p;
	double s = sqrt(2.0) * p->d->lat[LATSIG] * 1e-4, y1 = y - st[g].m * u;
	double w = 0.5 * (erf((u - st[g].u0) / s) - erf((u - st[g].u1) / s));
	for (r = 0; r < st[g].n; r++)
	    if (y1 >= st[g].l[r].lo && y1 < st[g].l[r].hi)
		f += st[g].dose / st[g].l[r].p->d->area * imp_vert((y1 - st[g].l[r].k) * 1e4, st[g].l[r].p->d) * w;
    }
    return f;
}

static double brute(double q[5][2], int n, struct strip *st, int nst)
{
    double u0 = 1e30, u1 = -1e30, t = 0, lo, hi;
    int i, j, N = 300;
    for (i = 0; i < n; i++) { u0 = fmin(u0, q[i][0]); u1 = fmax(u1, q[i][0]); }
    for (i = 0; i < N; i++) {
	double u = u0 + (i + .5) * (u1 - u0) / N;
	if (!chord(q, n, u, &lo, &hi)) continue;
	for (j = 0; j < N; j++) t += at(st, nst, u, lo + (j + .5) * (hi - lo) / N) * (hi - lo) / N * (u1 - u0) / N;
    }
    return t;
}

int main(void)
{
    struct imp_info idat[MAXREG];
    struct beam_col col[200];
    struct surf_info sf[200];
    struct strip st[201];
    double poly[3][5][2], worst = 0, peak;
    int i, j, k, n[3], nst, seen[2] = {0, 0};

    /* the volumes: SUPREM's areas, corners on their own node */
    srand(1);
    for (k = 0; k < 20000; k++) {
	double p[3][2], s;
	float w[3];
	int o;
	for (i = 0; i < 3; i++) { p[i][0] = 1e-4 * rnd(); p[i][1] = 1e-4 * rnd() * (k % 3 ? 1 : .05); }
	s = 0.5 * fabs((p[1][0]-p[0][0])*(p[2][1]-p[0][1]) - (p[1][1]-p[0][1])*(p[2][0]-p[0][0]));
	if (s < 1e-13) continue;
	o = stored(p, k & 1, w);
	seen[o >= 0]++;
	cell_polygons(p, w, poly, n);
	for (i = 0; i < 3; i++) {
	    assert(fabs(area_of(poly[i], n[i]) - w[i]) < 1e-5 * s);
	    assert(poly[i][0][0] == p[i][0] && poly[i][0][1] == p[i][1]);
	}
    }
    assert(seen[0] > 1000 && seen[1] > 1000);
    puts("PASS control volumes: Voronoi, mixed and perpendicular pieces have SUPREM's areas");

    /* a Gaussian profile, 30 nm deep, 8 nm wide, 6 nm to the side, in regions 0 and 1 of material 3 */
    mode = TWOD; imp_model = GAUSS; nreg = 2;
    memset(idat, 0, sizeof idat);
    for (i = 0; i < 2; i++) {
	struct imp_info *d = &idat[i];
	reg[i] = calloc(1, sizeof *reg[i]);
	mat_reg(i) = 3;
	d->vert[GUS_RP] = .030; d->vert[GUS_SIG] = .008; d->maxz = .2;
	d->lat[LATSIG] = .006; d->lat[LATAREA] = sqrt(2*PI) * .006;
	d->area = .008e-4 * sqrt(PI/2) * (erf(.17/.008/sqrt(2.0)) + erf(.030/.008/sqrt(2.0)));
    }
    /* columns: flat, a slope, a step down; the last with a buried layer of the same material */
    memset(sf, 0, sizeof sf);
    for (i = 0; i < 4; i++) {
	static const double u[5] = {-1e-3, -2e-6, 1e-6, 4e-6, 1e-3}, m[4] = {0, .5, 0, -.2}, y0[4] = {0, 0, 1.5e-6, 1.5e-6};
	col[i].u0 = u[i]; col[i].u1 = u[i+1]; col[i].uc = i == 0 ? u[1] : u[i]; col[i].m = m[i]; col[i].dose = 1e14 * (1 + i);
	col[i].s = &sf[i]; col[i].live[0] = col[i].live[1] = 1;
	sf[i].nmat = i == 3 ? 2 : 1; sf[i].mat[0] = 0; sf[i].mat[1] = 1;
	sf[i].top[0] = y0[i]; sf[i].bot[0] = i == 3 ? 4e-6 : 1e-3; sf[i].top[1] = 6e-6; sf[i].bot[1] = 1e-3;
	col[i].bias[0] = y0[i]; col[i].bias[1] = y0[i] + 1e-6;
    }
    imp_cum_reset(); nprof = 0;
    nst = make_strips(col, 4, 3, idat, 8 * .006e-4, st);
    assert(nst == 4 && st[3].n == 2);
    for (peak = 0, k = 0; k < 400; k++) peak = fmax(peak, at(st, nst, -5e-6, k * 2.5e-8));
    for (k = 0; k < 60; k++) {
	/* elements from a tenth of the straggle to ten times */
	double size = 1e-4 * .008 * pow(10, -1 + 2 * rnd()), c0 = 1.2e-5 * (rnd() - .5), c1 = 8e-6 * rnd(), p[3][2], g[3] = {0, 0, 0}, s;
	float w[3];
	for (i = 0; i < 3; i++) { p[i][0] = c0 + size * (rnd() - .5); p[i][1] = c1 + size * (rnd() - .5); }
	s = 0.5 * fabs((p[1][0]-p[0][0])*(p[2][1]-p[0][1]) - (p[1][1]-p[0][1])*(p[2][0]-p[0][0]));
	if (s < 0.02 * size * size) continue;
	stored(p, k & 1, w);
	cell_polygons(p, w, poly, n);
	cell_integral(poly, n, st, nst, 8 * .006e-4, g);
	for (i = 0; i < 3; i++) {
	    double b = brute(poly[i], n[i], st, nst), e = fabs(g[i] - b) / (peak * w[i]);
	    worst = fmax(worst, e);
	    if (e > 3e-3) { printf("element %d of %.3g nm: %g, brute force %g\n", k, size * 1e7, g[i], b); return 1; }
	}
    }
    printf("PASS integrals: within %.1e of the peak concentration of a brute-force sum\n", worst);

    /* the lateral share: tails with full relative accuracy, one on a wide source */
    {
	double r2 = sqrt(2.0), v = lateral(-10/r2, -11/r2, erfc(10/r2), erfc(11/r2));
	assert(fabs(v / (.5 * (erfc(10/r2) - erfc(11/r2))) - 1) < 1e-14);
	assert(fabs(lateral(900., -900., 0., 0.) - 1) < 1e-15);
	assert(fabs(lateral(1., -.5, erfc(1.), erfc(.5)) - .5 * (erf(1.) + erf(.5))) < 1e-15);
	assert(fabs(lateral(2., .5, erfc(2.), erfc(.5)) - .5 * (erf(2.) - erf(.5))) < 1e-15);
    }
    puts("PASS lateral share");

    /* a flat wafer in 200 columns is one strip, a tilted one too */
    for (j = 0; j < 2; j++) {
	double m = j ? -.123 : 0;
	for (i = 0; i < 200; i++) {
	    col[i].u0 = -1e-4 + i * 1e-6; col[i].u1 = -1e-4 + (i + 1) * 1e-6; col[i].uc = .5 * (col[i].u0 + col[i].u1);
	    col[i].m = m; col[i].dose = 1e14; col[i].s = &sf[i]; col[i].live[0] = 1;
	    sf[i].nmat = 1; sf[i].mat[0] = 0;
	    sf[i].top[0] = col[i].bias[0] = m * col[i].uc; sf[i].bot[0] = 1e-3;
	}
	nst = make_strips(col, 200, 3, idat, 8 * .006e-4, st);
	assert(nst == 1 && st[0].u1 - st[0].u0 > 1.99e-4);
    }
    puts("PASS columns of a flat surface join");
    for (i = 0; i < nprof; i++) free(Prof[i].neg);
    imp_cum_reset();
    return 0;
}
