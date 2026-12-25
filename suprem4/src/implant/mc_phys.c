/*
 * mc_phys.c - Binary Collision Approximation (BCA) physics for SUPREM-IV
 * Monte Carlo ion implantation:
 *   - Deterministic SplitMix64 / xoshiro256** PRNG
 *   - ZBL universal screened Coulomb potential & exact 8-pt Gauss-Mehler
 *     scattering integral (theta_cm and Robinson-Torrens time integral tau)
 *     cached in a 2D log-log lookup table
 *   - ZBL electronic stopping S_e(E) for amorphous materials (Bragg's rule)
 *   - Crystal-TRIM / Oen-Robinson impact-parameter-dependent local electronic
 *     stopping for crystalline silicon (random-average exact)
 *   - Norgett-Robinson-Torrens (NRT) modified Kinchin-Pease vacancies
 *   - Silicon Debye thermal vibration amplitude u_1(T)
 *   - Amorphous TRIM-like collision step
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "impurity.h"
#include "material.h"
#include "implant.h"
#include "mc_impl.h"

/* ========================================================================
 * Deterministic PRNG: SplitMix64 seeding + xoshiro256**
 * ======================================================================== */

static mc_u64 splitmix64(mc_u64 *x)
{
    mc_u64 z = (*x += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

static mc_u64 rotl64(mc_u64 x, int k)
{
    return (x << k) | (x >> (64 - k));
}

void mc_rng_seed(struct mc_rng *r, mc_u64 seed, mc_u64 stream1, mc_u64 stream2)
{
    mc_u64 x = seed ^ (stream1 * 0x9e3779b97f4a7c15ULL) ^ (stream2 * 0xbf58476d1ce4e5b9ULL);
    r->s[0] = splitmix64(&x);
    r->s[1] = splitmix64(&x);
    r->s[2] = splitmix64(&x);
    r->s[3] = splitmix64(&x);
}

mc_u64 mc_rng_u64(struct mc_rng *r)
{
    mc_u64 result = rotl64(r->s[1] * 5ULL, 7) * 9ULL;
    mc_u64 t = r->s[1] << 17;
    r->s[2] ^= r->s[0];
    r->s[3] ^= r->s[1];
    r->s[1] ^= r->s[2];
    r->s[0] ^= r->s[3];
    r->s[2] ^= t;
    r->s[3] = rotl64(r->s[3], 45);
    return result;
}

/* Uniform in (0, 1) strictly excluding 0 and 1 for log/sqrt safety */
double mc_rng_uniform(struct mc_rng *r)
{
    mc_u64 u = mc_rng_u64(r) >> 11;
    return ((double)u + 0.5) * (1.0 / 9007199254740992.0);
}

/* Standard normal N(0, 1) via Box-Muller */
double mc_rng_gauss(struct mc_rng *r)
{
    double u1 = mc_rng_uniform(r);
    double u2 = mc_rng_uniform(r);
    return sqrt(-2.0 * log(u1)) * cos(2.0 * PI * u2);
}

/* ========================================================================
 * Element & Material Database
 * ======================================================================== */

/* ZBL 1985 proton stopping coefficients A1..A8 (eV / (1e15 atoms/cm^2))
 * from Ziegler, Biersack, Littmark (1985) Vol. 1, Table 3-1.
 * Units: 1 eV / (1e15 atoms/cm^2) = 0.1 eV * A^2.
 */
static const struct mc_elem MC_ELEMS[] = {
    /* Z,    M,      Ed,   I_ex,  {A1..A8},                                                          v_F/v0 */
    {  1,   1.008,  10.0,  19.2, { 1.262,  1.440,  242.6,  12000., 0.1159, 0.0,   0.0,    0.0    }, 1.00 },
    {  6,  12.011,  28.0,  78.0, { 2.631,  2.989, 1445.,    957.2, 0.02819, 0.0,  0.0,    0.0    }, 1.15 },
    {  7,  14.007,  28.0,  82.0, { 2.954,  3.350, 1683.,   1900.,  0.02513, 0.0,  0.0,    0.0    }, 1.05 },
    {  8,  15.999,  28.0,  95.0, { 2.652,  3.000, 1920.,   2000.,  0.02230, 0.0,  0.0,    0.0    }, 1.00 },
    { 13,  26.982,  25.0, 166.0, { 4.154,  4.739, 2766.,    164.5, 0.02023, 0.0,  0.0,    0.0    }, 0.927},
    { 14,  28.086,  15.0, 173.0, { 4.150,  4.700, 3040.,    160.0, 0.01850, 0.0,  0.0,    0.0    }, 0.985},
    { 22,  47.867,  25.0, 233.0, { 5.468,  6.250, 4712.,    171.0, 0.01020, 0.0,  0.0,    0.0    }, 0.90 },
    { 31,  69.723,  10.0, 334.0, { 5.388,  6.140, 6200.,    140.0, 0.00820, 0.0,  0.0,    0.0    }, 0.95 },
    { 33,  74.922,  10.0, 347.0, { 5.450,  6.200, 6500.,    145.0, 0.00780, 0.0,  0.0,    0.0    }, 0.95 },
    { 42,  95.950,  33.0, 424.0, { 6.380,  7.280, 8100.,    130.0, 0.00680, 0.0,  0.0,    0.0    }, 1.05 }
};
#define MC_N_ELEMS ((int)(sizeof(MC_ELEMS) / sizeof(MC_ELEMS[0])))

static const struct mc_elem *find_elem(int Z)
{
    int i;
    for (i = 0; i < MC_N_ELEMS; i++) {
        if (MC_ELEMS[i].Z == Z) return &MC_ELEMS[i];
    }
    return &MC_ELEMS[5]; /* Silicon fallback */
}

/* Ion nuclear properties and crystalline Si electronic stopping parameters.
 * x_loc: local (Oen-Robinson) fraction of electronic stopping in crystalline Si;
 * c_or : exponential decay factor in exp(-c_or * p / a_U);
 * se_scale: Z_1 oscillation correction relative to LSS/Brandt-Kitagawa baseline,
 *           calibrated against SRIM-2013 sup4gs.imp amorphous ranges.
 */
int mc_ion_props(int sup_ion, int *Z, double *M, struct mc_xtal_el *xel)
{
    struct mc_xtal_el d;
    d.x_loc = 0.70;
    d.c_or = 0.30;
    d.se_scale = 1.0;

    switch (sup_ion) {
    case B:
        *Z = 5;  *M = 10.811;
        d.x_loc = 0.82; d.c_or = 0.30; d.se_scale = 1.62;
        break;
    case FLUORINE:
        *Z = 9;  *M = 18.998;
        d.x_loc = 0.80; d.c_or = 0.30; d.se_scale = 1.28;
        break;
    case P:
        *Z = 15; *M = 30.974;
        d.x_loc = 0.80; d.c_or = 0.30; d.se_scale = 1.28;
        break;
    case As:
        *Z = 33; *M = 74.922;
        d.x_loc = 0.80; d.c_or = 0.30; d.se_scale = 1.14;
        break;
    case Sb:
        *Z = 51; *M = 121.760;
        d.x_loc = 0.80; d.c_or = 0.30; d.se_scale = 1.04;
        break;
    case I:
    case iSi:
        *Z = 14; *M = 28.086;
        d.x_loc = 0.80; d.c_or = 0.30; d.se_scale = 1.28;
        break;
    case iGe:
        *Z = 32; *M = 72.630;
        d.x_loc = 0.80; d.c_or = 0.30; d.se_scale = 1.14;
        break;
    case iBe:
        *Z = 4;  *M = 9.012;
        d.x_loc = 0.75; d.c_or = 0.30; d.se_scale = 1.10;
        break;
    case iC:
        *Z = 6;  *M = 12.011;
        d.x_loc = 0.75; d.c_or = 0.30; d.se_scale = 1.10;
        break;
    case iMg:
        *Z = 12; *M = 24.305;
        d.x_loc = 0.70; d.c_or = 0.30; d.se_scale = 1.00;
        break;
    case iSe:
        *Z = 34; *M = 78.971;
        d.x_loc = 0.65; d.c_or = 0.30; d.se_scale = 0.92;
        break;
    case iSn:
        *Z = 50; *M = 118.710;
        d.x_loc = 0.65; d.c_or = 0.30; d.se_scale = 0.95;
        break;
    case iZn:
        *Z = 30; *M = 65.380;
        d.x_loc = 0.65; d.c_or = 0.30; d.se_scale = 0.95;
        break;
    case Cs:
        *Z = 55; *M = 132.905;
        d.x_loc = 0.65; d.c_or = 0.30; d.se_scale = 0.95;
        break;
    case Ga:
        *Z = 31; *M = 69.723;
        d.x_loc = 0.65; d.c_or = 0.30; d.se_scale = 0.95;
        break;
    default:
        return -1;
    }
    if (xel) *xel = d;
    return 0;
}

int mc_mat_props(int sup_mat, struct mc_mat *m)
{
    memset(m, 0, sizeof(*m));
    m->sup_mat = sup_mat;
    m->is_si_crystal = 0;

    switch (sup_mat) {
    case Si:
        m->n_comp = 1;
        m->elem_Z[0] = 14; m->elem_M[0] = 28.086; m->elem_f[0] = 1.0; m->elem_Ed[0] = 15.0;
        m->N_atom = MC_SI_DENSITY;
        m->is_si_crystal = 1;
        break;
    case Poly:
        m->n_comp = 1;
        m->elem_Z[0] = 14; m->elem_M[0] = 28.086; m->elem_f[0] = 1.0; m->elem_Ed[0] = 15.0;
        m->N_atom = MC_SI_DENSITY;
        break;
    case SiO2:
        /* 2.27 g/cm^3 SiO2 (M=60.084 -> 2.275e22 mol/cm^3 -> 6.825e22 atoms/cm^3) */
        m->n_comp = 2;
        m->elem_Z[0] = 14; m->elem_M[0] = 28.086; m->elem_f[0] = 1.0 / 3.0; m->elem_Ed[0] = 15.0;
        m->elem_Z[1] = 8;  m->elem_M[1] = 15.999; m->elem_f[1] = 2.0 / 3.0; m->elem_Ed[1] = 28.0;
        m->N_atom = 0.06825;
        break;
    case SiNi:
        /* 3.10 g/cm^3 Si3N4 (M=140.28 -> 1.331e22 mol/cm^3 -> 9.318e22 atoms/cm^3) */
        m->n_comp = 2;
        m->elem_Z[0] = 14; m->elem_M[0] = 28.086; m->elem_f[0] = 3.0 / 7.0; m->elem_Ed[0] = 15.0;
        m->elem_Z[1] = 7;  m->elem_M[1] = 14.007; m->elem_f[1] = 4.0 / 7.0; m->elem_Ed[1] = 28.0;
        m->N_atom = 0.09318;
        break;
    case OxNi:
        /* 2.70 g/cm^3 Si2ON2 (M=100.18 -> 1.623e22 mol/cm^3 -> 8.115e22 atoms/cm^3) */
        m->n_comp = 3;
        m->elem_Z[0] = 14; m->elem_M[0] = 28.086; m->elem_f[0] = 0.40; m->elem_Ed[0] = 15.0;
        m->elem_Z[1] = 8;  m->elem_M[1] = 15.999; m->elem_f[1] = 0.20; m->elem_Ed[1] = 28.0;
        m->elem_Z[2] = 7;  m->elem_M[2] = 14.007; m->elem_f[2] = 0.40; m->elem_Ed[2] = 28.0;
        m->N_atom = 0.08115;
        break;
    case PhRs:
        /* 1.10 g/cm^3 Novolac photoresist (C7 H7 O, M=107.13 -> 9.27e22 atoms/cm^3) */
        m->n_comp = 3;
        m->elem_Z[0] = 6;  m->elem_M[0] = 12.011; m->elem_f[0] = 7.0 / 15.0; m->elem_Ed[0] = 28.0;
        m->elem_Z[1] = 1;  m->elem_M[1] = 1.008;  m->elem_f[1] = 7.0 / 15.0; m->elem_Ed[1] = 10.0;
        m->elem_Z[2] = 8;  m->elem_M[2] = 15.999; m->elem_f[2] = 1.0 / 15.0; m->elem_Ed[2] = 28.0;
        m->N_atom = 0.09270;
        break;
    case Al:
        /* 2.70 g/cm^3 -> 6.026e22 atoms/cm^3 */
        m->n_comp = 1;
        m->elem_Z[0] = 13; m->elem_M[0] = 26.982; m->elem_f[0] = 1.0; m->elem_Ed[0] = 25.0;
        m->N_atom = 0.06026;
        break;
    case Ti:
        /* 4.51 g/cm^3 -> 5.674e22 atoms/cm^3 */
        m->n_comp = 1;
        m->elem_Z[0] = 22; m->elem_M[0] = 47.867; m->elem_f[0] = 1.0; m->elem_Ed[0] = 25.0;
        m->N_atom = 0.05674;
        break;
    case TiSi2:
        /* 4.04 g/cm^3 TiSi2 (M=104.04 -> 2.338e22 mol/cm^3 -> 7.015e22 atoms/cm^3) */
        m->n_comp = 2;
        m->elem_Z[0] = 22; m->elem_M[0] = 47.867; m->elem_f[0] = 1.0 / 3.0; m->elem_Ed[0] = 25.0;
        m->elem_Z[1] = 14; m->elem_M[1] = 28.086; m->elem_f[1] = 2.0 / 3.0; m->elem_Ed[1] = 15.0;
        m->N_atom = 0.07015;
        break;
    case Mo:
        /* 10.22 g/cm^3 -> 6.414e22 atoms/cm^3 */
        m->n_comp = 1;
        m->elem_Z[0] = 42; m->elem_M[0] = 95.950; m->elem_f[0] = 1.0; m->elem_Ed[0] = 33.0;
        m->N_atom = 0.06414;
        break;
    case GaAs:
        /* 5.32 g/cm^3 -> 4.428e22 atoms/cm^3 */
        m->n_comp = 2;
        m->elem_Z[0] = 31; m->elem_M[0] = 69.723; m->elem_f[0] = 0.5; m->elem_Ed[0] = 10.0;
        m->elem_Z[1] = 33; m->elem_M[1] = 74.922; m->elem_f[1] = 0.5; m->elem_Ed[1] = 10.0;
        m->N_atom = 0.04428;
        break;
    default:
        /* Fallback to amorphous Si */
        m->n_comp = 1;
        m->elem_Z[0] = 14; m->elem_M[0] = 28.086; m->elem_f[0] = 1.0; m->elem_Ed[0] = 15.0;
        m->N_atom = MC_SI_DENSITY;
        break;
    }

    m->lambda = pow(m->N_atom, -1.0 / 3.0);
    m->p_max_am = 1.0 / sqrt(PI * m->N_atom * m->lambda);
    return 0;
}

/* ========================================================================
 * ZBL Universal Screened Coulomb Potential & Gauss-Mehler Scattering
 * ======================================================================== */

/* Precomputed Z powers for hot inner loop (eliminates millions of pow() calls) */
#define MC_MAX_Z_TAB 100
static double mc_zpow023[MC_MAX_Z_TAB];
static double mc_zpow23[MC_MAX_Z_TAB];
static double mc_zpow16[MC_MAX_Z_TAB];
static int mc_zpow_ready = 0;

static void init_zpow(void)
{
    int z;
    if (mc_zpow_ready) return;
    mc_zpow023[0] = mc_zpow23[0] = mc_zpow16[0] = 0.0;
    for (z = 1; z < MC_MAX_Z_TAB; z++) {
        mc_zpow023[z] = pow((double)z, 0.23);
        mc_zpow23[z]  = pow((double)z, 2.0 / 3.0);
        mc_zpow16[z]  = pow((double)z, 1.0 / 6.0);
    }
    mc_zpow_ready = 1;
}

double mc_zbl_au(int Z1, int Z2)
{
    double p1, p2;
    if (mc_zpow_ready && Z1 > 0 && Z1 < MC_MAX_Z_TAB && Z2 > 0 && Z2 < MC_MAX_Z_TAB) {
        p1 = mc_zpow023[Z1];
        p2 = mc_zpow023[Z2];
    } else {
        p1 = pow((double)Z1, 0.23);
        p2 = pow((double)Z2, 0.23);
    }
    return (0.8854 * MC_BOHR_A) / (p1 + p2);
}

double mc_zbl_screen(double x)
{
    if (x > 100.0) return 0.0;
    return 0.1818 * exp(-3.2 * x)
         + 0.5099 * exp(-0.9423 * x)
         + 0.2802 * exp(-0.4029 * x)
         + 0.02817 * exp(-0.2016 * x);
}

static double zbl_dscreen(double x)
{
    if (x > 100.0) return 0.0;
    return -0.58176    * exp(-3.2 * x)
           -0.48047877 * exp(-0.9423 * x)
           -0.11289258 * exp(-0.4029 * x)
           -0.005679072* exp(-0.2016 * x);
}

/* Solve h(x0) = x0 - Phi(x0)/eps - s^2/x0 = 0 for x0 > 0.
 * Since Phi'(x) < 0, h'(x) = 1 - Phi'(x)/eps + s^2/x^2 > 1 strictly everywhere,
 * guaranteeing a unique root and monotone Newton-Raphson convergence.
 */
static double solve_x0(double eps, double s)
{
    double x, lo, hi;
    int iter;

    /* Safe bracket [lo, hi] */
    lo = (s > 1e-12) ? s : 1e-12;
    hi = s + 1.0 / eps + 1.0;
    /* Tighten upper bound when eps is tiny */
    if (hi > 100.0) {
        double test = s + 40.0;
        if (test > lo && (test - mc_zbl_screen(test) / eps - (s * s) / test) >= 0.0)
            hi = test;
    }
    while ((hi - mc_zbl_screen(hi) / eps - (s * s) / hi) < 0.0) {
        lo = hi;
        hi *= 2.0;
    }
    /* Ensure lo has h(lo) <= 0 */
    if (s <= 1e-12) {
        while ((lo - mc_zbl_screen(lo) / eps) > 0.0 && lo > 1e-30) {
            hi = lo;
            lo *= 0.1;
        }
    }

    /* Initial guess: Coulomb approximation (1/(2*eps) + sqrt(1/(4*eps^2) + s^2)) clamped */
    x = 0.5 / eps + sqrt(0.25 / (eps * eps) + s * s);
    if (x <= lo || x >= hi) x = 0.5 * (lo + hi);

    for (iter = 0; iter < 40; iter++) {
        double phi = mc_zbl_screen(x);
        double dphi = zbl_dscreen(x);
        double h = x - phi / eps - (s * s) / x;
        double dh = 1.0 - dphi / eps + (s * s) / (x * x);
        double dx;

        if (h < 0.0) lo = x;
        else hi = x;

        if (fabs(h) <= 1e-13 * (1.0 + x)) break;
        dx = h / dh;
        x -= dx;
        if (x <= lo || x >= hi) x = 0.5 * (lo + hi);
        if (fabs(dx) <= 1e-13 * x) break;
    }
    return x;
}

/* Exact 8-point Gauss-Mehler quadrature for ZBL scattering angle theta_cm
 * and Robinson-Torrens reduced time integral tau_red.
 */
void mc_zbl_scatter_exact(double eps, double s, double *theta_cm, double *tau_red)
{
    static const int NQ = 8;
    double x0, s2_x02, phi0, sum_th = 0.0, sum_tau = 0.0, w;
    int k;

    if (eps <= 0.0) {
        *theta_cm = PI;
        *tau_red = 0.0;
        return;
    }
    if (s <= 1e-12) {
        /* Head-on collision */
        x0 = solve_x0(eps, 0.0);
        phi0 = mc_zbl_screen(x0);
        w = PI / (2.0 * NQ);
        for (k = 1; k <= NQ; k++) {
            double u = cos((2.0 * k - 1.0) * PI / (4.0 * NQ));
            double x = x0 / u;
            double om_u2 = 1.0 - u * u;
            double num = (phi0 - u * mc_zbl_screen(x)) / (eps * x0);
            double G = sqrt(num / om_u2);
            sum_tau += (1.0 / (u * u)) * (1.0 / G - sqrt(om_u2));
        }
        *theta_cm = PI;
        *tau_red = x0 * (1.0 - w * sum_tau);
        return;
    }

    x0 = solve_x0(eps, s);
    s2_x02 = (s * s) / (x0 * x0);
    if (s2_x02 > 1.0) s2_x02 = 1.0;
    phi0 = mc_zbl_screen(x0);
    w = PI / (2.0 * NQ);

    for (k = 1; k <= NQ; k++) {
        double u = cos((2.0 * k - 1.0) * PI / (4.0 * NQ));
        double u2 = u * u;
        double om_u2 = 1.0 - u2;
        double x = x0 / u;
        double num = (phi0 - u * mc_zbl_screen(x)) / (eps * x0) + s2_x02 * om_u2;
        double G, invG, free_term;
        if (num < 1e-30) num = 1e-30;
        G = sqrt(num / om_u2);
        invG = 1.0 / G;
        sum_th += invG;
        free_term = sqrt(om_u2 / (1.0 - s2_x02 * u2));
        sum_tau += (1.0 / u2) * (invG - free_term);
    }

    *theta_cm = PI - 2.0 * (s / x0) * w * sum_th;
    if (*theta_cm < 0.0) *theta_cm = 0.0;
    if (*theta_cm > PI) *theta_cm = PI;

    *tau_red = x0 * (sqrt(1.0 - s2_x02) - w * sum_tau);
}

/* 2D log-log lookup table for fast ZBL scattering */
#define MC_TAB_NE 200
#define MC_TAB_NS 180
#define MC_EPS_MIN 1.0e-6
#define MC_EPS_MAX 1.0e4
#define MC_S_MIN   1.0e-4
#define MC_S_MAX   30.0

static int mc_tab_ready = 0;
static double mc_ln_eps_min, mc_inv_dln_eps;
static double mc_ln_s_min, mc_inv_dln_s;
static double mc_tab_lnth[MC_TAB_NE][MC_TAB_NS];
static double mc_tab_tau[MC_TAB_NE][MC_TAB_NS];

void mc_phys_init(void)
{
    int ie, is;
    double dln_e, dln_s;
    init_zpow();
    if (mc_tab_ready) return;

    mc_ln_eps_min = log(MC_EPS_MIN);
    dln_e = (log(MC_EPS_MAX) - mc_ln_eps_min) / (MC_TAB_NE - 1);
    mc_inv_dln_eps = 1.0 / dln_e;

    mc_ln_s_min = log(MC_S_MIN);
    dln_s = (log(MC_S_MAX) - mc_ln_s_min) / (MC_TAB_NS - 1);
    mc_inv_dln_s = 1.0 / dln_s;

    for (ie = 0; ie < MC_TAB_NE; ie++) {
        double eps = exp(mc_ln_eps_min + ie * dln_e);
        for (is = 0; is < MC_TAB_NS; is++) {
            double s = exp(mc_ln_s_min + is * dln_s);
            double th, tau;
            mc_zbl_scatter_exact(eps, s, &th, &tau);
            mc_tab_lnth[ie][is] = (th > 1.0e-30) ? log(th) : -70.0;
            mc_tab_tau[ie][is] = tau;
        }
    }
    mc_tab_ready = 1;
}

void mc_zbl_scatter(double eps, double s, double *theta_cm, double *tau_red)
{
    double fe, fs, te, ts, v00, v10, v01, v11, lnth;
    int ie, is;

    if (!mc_tab_ready) mc_phys_init();

    if (s > MC_S_MAX) {
        *theta_cm = 0.0;
        *tau_red = 0.0;
        return;
    }
    if (eps <= MC_EPS_MIN || eps >= MC_EPS_MAX || s <= MC_S_MIN) {
        mc_zbl_scatter_exact(eps, s, theta_cm, tau_red);
        return;
    }

    fe = (log(eps) - mc_ln_eps_min) * mc_inv_dln_eps;
    fs = (log(s) - mc_ln_s_min) * mc_inv_dln_s;
    ie = (int)fe;
    is = (int)fs;
    if (ie < 0) ie = 0;
    if (ie >= MC_TAB_NE - 1) ie = MC_TAB_NE - 2;
    if (is < 0) is = 0;
    if (is >= MC_TAB_NS - 1) is = MC_TAB_NS - 2;
    te = fe - ie;
    ts = fs - is;

    v00 = mc_tab_lnth[ie][is];
    v10 = mc_tab_lnth[ie + 1][is];
    v01 = mc_tab_lnth[ie][is + 1];
    v11 = mc_tab_lnth[ie + 1][is + 1];
    lnth = (1.0 - te) * ((1.0 - ts) * v00 + ts * v01)
         + te         * ((1.0 - ts) * v10 + ts * v11);
    *theta_cm = (lnth > -65.0) ? exp(lnth) : 0.0;
    if (*theta_cm > PI) *theta_cm = PI;

    v00 = mc_tab_tau[ie][is];
    v10 = mc_tab_tau[ie + 1][is];
    v01 = mc_tab_tau[ie][is + 1];
    v11 = mc_tab_tau[ie + 1][is + 1];
    *tau_red = (1.0 - te) * ((1.0 - ts) * v00 + ts * v01)
             + te         * ((1.0 - ts) * v10 + ts * v11);
}

/* ========================================================================
 * Electronic Stopping S_e(E): Amorphous ZBL/LSS + Crystalline Oen-Robinson
 * ======================================================================== */

/* ZBL proton stopping cross-section S_p(E_keV_per_amu) in eV * A^2 / atom */
static double zbl_proton_se(double e_keV_amu, const struct mc_elem *t)
{
    double s_low, s_hi, s_tot;
    if (e_keV_amu <= 1.0e-6) return 0.0;
    if (e_keV_amu < 10.0) {
        /* Low-energy power law: A1 * E^0.45 (continuously matched at 10 keV/amu) */
        double s10_low = t->zbl_a[1] * pow(10.0, 0.45);
        double s10_hi  = (t->zbl_a[2] / 10.0) * log(1.0 + t->zbl_a[3] / 10.0 + t->zbl_a[4] * 10.0);
        double s10 = (s10_low * s10_hi) / (s10_low + s10_hi);
        return 0.1 * s10 * sqrt(e_keV_amu / 10.0);
    }
    s_low = t->zbl_a[1] * pow(e_keV_amu, 0.45);
    s_hi  = (t->zbl_a[2] / e_keV_amu) * log(1.0 + t->zbl_a[3] / e_keV_amu + t->zbl_a[4] * e_keV_amu);
    s_tot = (s_low * s_hi) / (s_low + s_hi);
    return 0.1 * s_tot; /* convert eV/(1e15 atoms/cm^2) -> eV * A^2 */
}

/* Elemental electronic stopping cross-section (eV * A^2 / atom) for ion (Z1, M1)
 * on target element Z2 at energy E_eV.
 * Uses LSS velocity-proportional stopping at low velocity smoothly blended into
 * Brandt-Kitagawa heavy-ion effective charge times ZBL proton stopping at high velocity.
 */
static double elem_se_cross(int Z1, double M1, double E_eV, int Z2, double se_scale)
{
    const struct mc_elem *t = find_elem(Z2);
    double v_v0, s_lss, z1_23, z2_23, xi_e;
    double e_keV_amu, sp, yr, q_bk, zeff2, s_bk, blend;

    if (E_eV <= 0.0) return 0.0;
    v_v0 = sqrt(E_eV / (MC_E0_BOHR_EV * M1));

    /* Low-energy LSS cross-section (eV * A^2):
     * 8 * pi * e^2 * a0 = 191.5008 eV * A^2
     * Note: se_scale carries the Z1-oscillation factor calibrated for silicon/heavier targets;
     * light non-metal atoms (H, C, N, O in SiO2/Si3N4/resist) follow standard LSS/ZBL (scale ~1).
     */
    {
        double eff_scale = (Z2 <= 8) ? (1.0 + 0.15 * (se_scale - 1.0)) : se_scale;
        if (mc_zpow_ready && Z1 > 0 && Z1 < MC_MAX_Z_TAB && Z2 > 0 && Z2 < MC_MAX_Z_TAB) {
            z1_23 = mc_zpow23[Z1];
            z2_23 = mc_zpow23[Z2];
            xi_e  = mc_zpow16[Z1];
        } else {
            z1_23 = pow((double)Z1, 2.0 / 3.0);
            z2_23 = pow((double)Z2, 2.0 / 3.0);
            xi_e  = pow((double)Z1, 1.0 / 6.0);
        }
        {
            double zsum = z1_23 + z2_23;
            s_lss = eff_scale * xi_e * 191.5008 * ((double)Z1 * (double)Z2)
                  / (zsum * sqrt(zsum)) * v_v0;
        }

        /* High-velocity Brandt-Kitagawa / ZBL branch for v > 0.5 * v0 */
        if (v_v0 < 0.5) return s_lss;

        e_keV_amu = (E_eV * 1.0e-3) / M1;
        sp = zbl_proton_se(e_keV_amu, t);
        yr = v_v0 / z1_23;
        q_bk = 1.0 - exp(-0.92 * pow(yr, 0.88));
        if (q_bk < 0.01) q_bk = 0.01;
        zeff2 = (double)Z1 * (double)Z1 * (q_bk * q_bk + 0.35 * q_bk * (1.0 - q_bk));
        s_bk = eff_scale * zeff2 * sp;

        if (v_v0 >= 2.5) return s_bk;
        {
            double u = (v_v0 - 0.5) / 2.0;
            blend = u * u * (3.0 - 2.0 * u);
        }
        return (1.0 - blend) * s_lss + blend * s_bk;
    }
}

/* Amorphous electronic stopping power S_e = dE/dx in eV / A (Bragg's rule) */
double mc_se_amorphous(int Z1, double M1, double E_eV, const struct mc_mat *mat, double se_scale)
{
    double sum = 0.0;
    int i;
    for (i = 0; i < mat->n_comp; i++) {
        sum += mat->elem_f[i] * elem_se_cross(Z1, M1, E_eV, mat->elem_Z[i], se_scale);
    }
    return mat->N_atom * sum;
}

/* Crystalline silicon local (impact-parameter-dependent) electronic energy loss
 * Q_loc(E, p) in eV per binary collision with a Si atom at impact parameter p_A.
 *
 * Normalized over a disk of radius p_max_A so that in random / amorphous Si:
 *   (1 / (pi * p_max^2)) * integral_0^{p_max} 2*pi*p * Q_loc(p) dp
 *     = S_e_am(E) * lambda_eff
 * where lambda_eff = 1 / (N_Si * pi * p_max^2).
 * Thus a random-direction trajectory automatically recovers S_e_am(E) identically.
 */
double mc_se_local_or_fast(double se_am, double au, double N_si,
                           double c_or, double p_A, double p_max_A)
{
    double alpha, ap, denom, q0;
    if (p_A >= p_max_A || se_am <= 0.0) return 0.0;
    alpha = c_or / au;
    ap = alpha * p_max_A;
    denom = 1.0 - (1.0 + ap) * exp(-ap);
    if (denom < 1.0e-12) return 0.0;
    q0 = (se_am * alpha * alpha) / (2.0 * PI * N_si * denom);
    return q0 * exp(-alpha * p_A);
}

double mc_se_local_or(int Z1, double M1, double E_eV, const struct mc_mat *si_mat,
                      const struct mc_xtal_el *xel, double p_A, double p_max_A)
{
    double au, se_am;
    if (p_A >= p_max_A || E_eV <= 0.0) return 0.0;
    au = mc_zbl_au(Z1, 14);
    se_am = mc_se_amorphous(Z1, M1, E_eV, si_mat, xel->se_scale);
    return mc_se_local_or_fast(se_am, au, si_mat->N_atom, xel->c_or, p_A, p_max_A);
}

/* ========================================================================
 * NRT Modified Kinchin-Pease Vacancies & Debye Thermal Vibrations
 * ======================================================================== */

double mc_nrt_vacancies(double T_eV, int Z2, double M2, double Ed_eV)
{
    double eps_L, g_eps, k_d, E_nu;
    if (T_eV < Ed_eV) return 0.0;
    if (T_eV < 2.5 * Ed_eV) return 1.0;

    /* Lindhard damage energy partition (Robinson 1970 fit) for self-recoil (Z2 on Z2) */
    eps_L = T_eV / (86.931 * pow((double)Z2, 7.0 / 3.0));
    g_eps = eps_L + 0.40244 * pow(eps_L, 0.75) + 3.4008 * pow(eps_L, 1.0 / 6.0);
    k_d = 0.1337 * pow((double)Z2, 2.0 / 3.0) / sqrt(M2);
    E_nu = T_eV / (1.0 + k_d * g_eps);
    return (0.8 * E_nu) / (2.0 * Ed_eV);
}

/* 1D RMS Debye thermal displacement amplitude u_1(T) in Angstrom for silicon.
 * Uses the standard Debye integral:
 *   <u_1^2> = (3 * hbar^2 / (M * kB * T_D)) * (1/4 + (T/T_D)^2 * Phi_1(T_D/T))
 * At T = 300 K with T_D = 645 K, M = 28.086 amu: u_1 = 0.0752 A.
 */
double mc_si_debye_u1(double temp_K)
{
    double prefac, x, phi1 = 0.0, u2;
    int i, nq = 64;

    if (temp_K < 0.0) temp_K = 0.0;
    /* 3 * hbar^2 / (M_Si * kB * T_D) in A^2:
     * hbar^2 / (amu * kB) = 48.5087 K * A^2
     */
    prefac = (3.0 * 48.5087) / (28.086 * MC_SI_DEBYE_K);
    if (temp_K < 1.0) {
        /* Zero-point vibration only (or exact static lattice when temp_K == 0) */
        if (temp_K == 0.0) return 0.0;
        return sqrt(prefac * 0.25);
    }
    x = MC_SI_DEBYE_K / temp_K;
    /* Midpoint rule for Phi_1(x) = integral_0^x (t / (exp(t) - 1)) dt */
    for (i = 0; i < nq; i++) {
        double t = x * (i + 0.5) / nq;
        double f = (t < 1.0e-4) ? (1.0 - 0.5 * t) : (t / (exp(t) - 1.0));
        phi1 += f;
    }
    phi1 *= x / nq;
    u2 = prefac * (0.25 + (phi1 / (x * x)));
    return sqrt(u2);
}

/* Rough CSDA range estimate (in A) for sizing 2D side pads and split checkpoints */
double mc_estimate_range_A(int Z1, double M1, double E_eV, const struct mc_mat *mat, double se_scale)
{
    double E = E_eV, R = 0.0, dE;
    int steps = 80, i;
    if (E <= MC_E_STOP_EV) return 20.0;
    dE = (E - MC_E_STOP_EV) / steps;
    for (i = 0; i < steps; i++) {
        double Em = MC_E_STOP_EV + (i + 0.5) * dE;
        double Se = mc_se_amorphous(Z1, M1, Em, mat, se_scale);
        /* Add approximate ZBL nuclear stopping for total CSDA stopping */
        double Sn = 0.0;
        int c;
        for (c = 0; c < mat->n_comp; c++) {
            double au = mc_zbl_au(Z1, mat->elem_Z[c]);
            double eps = (au * mat->elem_M[c] * Em)
                       / (Z1 * mat->elem_Z[c] * MC_E2_4PIEPS0 * (M1 + mat->elem_M[c]));
            double sn_red;
            if (eps <= 30.0) {
                sn_red = log(1.0 + 1.1383 * eps)
                       / (2.0 * (eps + 0.01321 * pow(eps, 0.21226) + 0.19593 * sqrt(eps)));
            } else {
                sn_red = log(eps) / (2.0 * eps);
            }
            /* Convert reduced Sn to eV * A^2 */
            Sn += mat->elem_f[c] * sn_red * (8.462e-15 * 1.0e16 * Z1 * mat->elem_Z[c] * M1)
                / ((M1 + mat->elem_M[c]) * (pow((double)Z1, 0.23) + pow((double)mat->elem_Z[c], 0.23)));
        }
        Sn *= mat->N_atom;
        if (Se + Sn > 1.0e-6) R += dE / (Se + Sn);
    }
    return R;
}

/* ========================================================================
 * 3D Velocity Deflection & Amorphous TRIM Collision Step
 * ======================================================================== */

void mc_deflect_dir(double vx, double vy, double vz,
                    double cos_psi, double sin_psi, double phi,
                    double *nvx, double *nvy, double *nvz)
{
    double cp = cos(phi), sp = sin(phi);
    double ax, ay, az, bx, by, bz, len;

    /* Orthonormal basis (a, b) perpendicular to v */
    if (fabs(vz) < 0.9) {
        ax = -vy; ay = vx; az = 0.0;
    } else {
        ax = 0.0; ay = -vz; az = vy;
    }
    len = sqrt(ax * ax + ay * ay + az * az);
    ax /= len; ay /= len; az /= len;
    /* b = v x a */
    bx = vy * az - vz * ay;
    by = vz * ax - vx * az;
    bz = vx * ay - vy * ax;

    *nvx = cos_psi * vx + sin_psi * (cp * ax + sp * bx);
    *nvy = cos_psi * vy + sin_psi * (cp * ay + sp * by);
    *nvz = cos_psi * vz + sin_psi * (cp * az + sp * bz);

    len = sqrt((*nvx) * (*nvx) + (*nvy) * (*nvy) + (*nvz) * (*nvz));
    if (len > 0.0) {
        *nvx /= len; *nvy /= len; *nvz /= len;
    }
}

void mc_amorphous_step(struct mc_ion_state *st, int Z1, double M1, double se_scale,
                       const struct mc_mat *mat, double max_step_A,
                       struct mc_rng *rng,
                       double *dL_out, double *T_nuc_out, double *dE_el_out,
                       int *hit_Z2_out, double *hit_M2_out, double *hit_Ed_out)
{
    double L, p_max, p, phi, au, eps, s, th_cm, tau_red;
    double sin_h, cos_h, T_nuc, dE_el, mu, cos_psi, sin_psi, denom;
    double nvx, nvy, nvz, Se;
    int Z2, c;
    double M2, Ed2, u;

    /* Free flight path: carry remaining flight distance across fine mesh element
     * boundaries so elements thinner than lambda = N^(-1/3) never skip collisions.
     */
    if (st->rem_flight <= 0.0 || st->rem_flight > mat->lambda) {
        st->rem_flight = mat->lambda;
    }
    L = st->rem_flight;
    p_max = mat->p_max_am;

    /* If we hit a mesh boundary before L, drift to boundary and preserve remaining flight */
    if (L >= max_step_A) {
        Se = mc_se_amorphous(Z1, M1, st->E, mat, se_scale);
        dE_el = Se * max_step_A;
        if (dE_el > st->E) dE_el = st->E;
        st->x += st->vx * max_step_A;
        st->y += st->vy * max_step_A;
        st->z += st->vz * max_step_A;
        st->E -= dE_el;
        st->rem_flight = L - max_step_A;
        if (st->rem_flight < 1.0e-9) st->rem_flight = 0.0;
        *dL_out = max_step_A;
        *T_nuc_out = 0.0;
        *dE_el_out = dE_el;
        *hit_Z2_out = 0;
        *hit_M2_out = 0.0;
        *hit_Ed_out = 0.0;
        return;
    }

    /* Advance remaining flight path L and reset for next collision */
    st->x += st->vx * L;
    st->y += st->vy * L;
    st->z += st->vz * L;
    st->rem_flight = mat->lambda;

    /* Electronic energy loss over flight path L */
    Se = mc_se_amorphous(Z1, M1, st->E, mat, se_scale);
    dE_el = Se * L;

    /* Pick target atom species by stoichiometric fraction */
    if (mat->n_comp == 1) {
        c = 0;
    } else {
        double acc = 0.0;
        u = mc_rng_uniform(rng);
        for (c = 0; c < mat->n_comp - 1; c++) {
            acc += mat->elem_f[c];
            if (u <= acc) break;
        }
    }
    Z2 = mat->elem_Z[c];
    M2 = mat->elem_M[c];
    Ed2 = mat->elem_Ed[c];

    /* Random impact parameter in disk [0, p_max] and azimuth [0, 2*pi) */
    p = p_max * sqrt(mc_rng_uniform(rng));
    phi = 2.0 * PI * mc_rng_uniform(rng);

    au = mc_zbl_au(Z1, Z2);
    eps = (au * M2 * st->E) / (Z1 * Z2 * MC_E2_4PIEPS0 * (M1 + M2));
    s = p / au;
    mc_zbl_scatter(eps, s, &th_cm, &tau_red);

    sin_h = sin(0.5 * th_cm);
    cos_h = cos(0.5 * th_cm);
    T_nuc = (4.0 * M1 * M2 / ((M1 + M2) * (M1 + M2))) * st->E * sin_h * sin_h;

    /* Lab scattering angle psi */
    mu = M1 / M2;
    denom = sqrt(1.0 + mu * mu + 2.0 * mu * (cos_h * cos_h - sin_h * sin_h));
    if (denom > 1.0e-15) {
        cos_psi = (mu + (cos_h * cos_h - sin_h * sin_h)) / denom;
        sin_psi = (2.0 * sin_h * cos_h) / denom;
    } else {
        cos_psi = 0.0;
        sin_psi = 1.0;
    }
    if (cos_psi > 1.0) cos_psi = 1.0;
    if (cos_psi < -1.0) cos_psi = -1.0;

    mc_deflect_dir(st->vx, st->vy, st->vz, cos_psi, sin_psi, phi, &nvx, &nvy, &nvz);
    st->vx = nvx; st->vy = nvy; st->vz = nvz;

    if (T_nuc + dE_el > st->E) {
        double scale = st->E / (T_nuc + dE_el);
        T_nuc *= scale;
        dE_el *= scale;
    }
    st->E -= (T_nuc + dE_el);
    if (st->E < 0.0) st->E = 0.0;

    *dL_out = L;
    *T_nuc_out = T_nuc;
    *dE_el_out = dE_el;
    *hit_Z2_out = Z2;
    *hit_M2_out = M2;
    *hit_Ed_out = Ed2;
}
