/*
 * mc_physics.c - Standalone C unit tests for SUPREM-IV Monte Carlo BCA physics
 * (mc_phys.c and mc_crystal.c).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "constant.h"
#include "material.h"
#include "impurity.h"
#include "implant.h"
#include "mc_impl.h"

/* Minimal globals referenced only by headers */
int sub_ornt = Or100;

static int fail = 0;

static void check(int cond, const char *msg)
{
    if (!cond) {
        fprintf(stderr, "FAIL: %s\n", msg);
        fail++;
    } else {
        printf("PASS: %s\n", msg);
    }
}

/* 1. Verify ZBL scattering table vs exact Gauss-Mehler quadrature & monotonicity */
static void test_zbl_scattering(void)
{
    double eps_list[] = { 1e-4, 1e-2, 0.1, 1.0, 10.0, 100.0, 1000.0 };
    double s_list[]   = { 0.01, 0.1, 0.5, 1.5, 4.0, 10.0, 20.0 };
    double max_rel = 0.0;
    int ie, is;

    mc_phys_init();

    for (ie = 0; ie < 7; ie++) {
        double prev_th = 10.0;
        for (is = 0; is < 7; is++) {
            double th_ex, tau_ex, th_tb, tau_tb, rel;
            mc_zbl_scatter_exact(eps_list[ie], s_list[is], &th_ex, &tau_ex);
            mc_zbl_scatter(eps_list[ie], s_list[is], &th_tb, &tau_tb);
            if (th_ex > 1e-6) {
                rel = fabs(th_tb - th_ex) / th_ex;
                if (rel > max_rel) max_rel = rel;
            }
            if (!(th_ex <= prev_th + 1e-12)) {
                fprintf(stderr, "non-monotone theta at eps=%g s=%g: %g > %g\n",
                        eps_list[ie], s_list[is], th_ex, prev_th);
                fail++;
            }
            prev_th = th_ex;
        }
    }
    printf("  ZBL table max relative error vs exact 8-pt Gauss-Mehler: %.4f%%\n", max_rel * 100.0);
    check(max_rel < 0.01, "ZBL lookup table agrees with exact quadrature within 1%");

    /* Head-on collision must yield theta_cm == PI; low-eps hard-sphere limit gives tau > 0 */
    {
        double th, tau, th_lo, tau_lo;
        mc_zbl_scatter_exact(1.0, 0.0, &th, &tau);
        mc_zbl_scatter_exact(1e-4, 0.0, &th_lo, &tau_lo);
        check(fabs(th - PI) < 1e-12 && fabs(th_lo - PI) < 1e-12 && tau_lo > 0.0,
              "ZBL head-on collision gives theta_cm = pi and hard-sphere tau > 0 at low eps");
    }
}

/* 2. Verify Oen-Robinson local electronic stopping averages to amorphous S_e identically */
static void test_electronic_stopping(void)
{
    struct mc_mat si;
    struct mc_xtal_el xel;
    int Z1;
    double M1, E_eV = 35000.0, p_max = 2.35;
    double se_am, avg_q = 0.0, expected_q;
    int k, npts = 2000;

    mc_mat_props(Si, &si);
    mc_ion_props(B, &Z1, &M1, &xel);
    se_am = mc_se_amorphous(Z1, M1, E_eV, &si, xel.se_scale);

    /* Numerical integral: (1/(pi*p_max^2)) * int_0^{p_max} 2*pi*p * Q_loc(p) dp */
    for (k = 0; k < npts; k++) {
        double p = p_max * (k + 0.5) / npts;
        double q = mc_se_local_or(Z1, M1, E_eV, &si, &xel, p, p_max);
        avg_q += 2.0 * p * q * (p_max / npts) / (p_max * p_max);
    }
    expected_q = se_am / (si.N_atom * PI * p_max * p_max);
    printf("  B 35 keV Se_am = %.3f eV/A; random-avg Q_loc = %.5f vs exact %.5f eV\n",
           se_am, avg_q, expected_q);
    check(fabs(avg_q - expected_q) / expected_q < 1e-3,
          "Oen-Robinson local electronic stopping random-average equals amorphous S_e");

    /* Channeled ion (large p) must have much lower local electronic loss than close collision (p=0) */
    {
        double q_close = mc_se_local_or(Z1, M1, E_eV, &si, &xel, 0.1, p_max);
        double q_chan  = mc_se_local_or(Z1, M1, E_eV, &si, &xel, 1.8, p_max);
        check(q_chan < 0.2 * q_close, "Oen-Robinson local stopping drops sharply in open channel");
    }
}

/* 3. Verify crystal orientation orthogonality and exact <100> / <110> axial symmetry at T=0 */
static void test_crystal_symmetry(void)
{
    int orients[3] = { Or100, Or110, Or111 };
    int oi;

    for (oi = 0; oi < 3; oi++) {
        struct mc_xtal_frame fr;
        int i, j, k;
        double max_err = 0.0;
        mc_xtal_init_frame(&fr, orients[oi], 300.0);
        for (i = 0; i < 3; i++) {
            for (j = 0; j < 3; j++) {
                double dot = 0.0;
                for (k = 0; k < 3; k++) dot += fr.R_s2c[k][i] * fr.R_s2c[k][j];
                if (fabs(dot - (i == j ? 1.0 : 0.0)) > max_err)
                    max_err = fabs(dot - (i == j ? 1.0 : 0.0));
            }
        }
        check(max_err < 1e-12, "crystal orientation matrix is orthonormal");
    }

    /* Check Debye u1 at 300 K is near published 0.075 A */
    {
        double u1 = mc_si_debye_u1(300.0);
        printf("  Si Debye 1D RMS u1(300 K) = %.4f A\n", u1);
        check(u1 > 0.070 && u1 < 0.082, "Si Debye thermal vibration amplitude at 300 K is ~0.075 A");
    }

    /* On-axis <100> ion at T = 0 K starting at channel center (0, 0.25*a0, 0.75*a0):
     * Must stay centered along [100] with zero transverse deflection due to simultaneous collisions!
     */
    {
        struct mc_xtal_frame fr;
        struct mc_mat si;
        struct mc_xtal_el xel;
        struct mc_ion_state st;
        struct mc_rng rng;
        int Z1, step;
        double M1, max_trans = 0.0;

        mc_mat_props(Si, &si);
        mc_ion_props(B, &Z1, &M1, &xel);
        mc_xtal_init_frame(&fr, Or100, 0.0);
        mc_rng_seed(&rng, 42ULL, 1ULL, 1ULL);

        memset(&st, 0, sizeof(st));
        st.x = 0.0; st.y = 0.0; st.z = 0.0;
        st.vx = 0.0; st.vy = 1.0; st.vz = 0.0; /* pure [100] */
        /* Channel center in [100] projection: (y_c, z_c) = (0.50*a0, 0.25*a0)
         * symmetrically surrounded by 4 atomic rows at distance 0.25*a0 = 1.358 A */
        st.xtal_off[0] = 0.0;
        st.xtal_off[1] = 0.50 * MC_SI_A0;
        st.xtal_off[2] = 0.25 * MC_SI_A0;
        st.E = 35000.0;

        for (step = 0; step < 50; step++) {
            double dL, vac, dE;
            mc_xtal_step(&st, Z1, M1, &xel, &si, &fr, 0.0, 1e6, &rng, &dL, &vac, &dE);
            if (fabs(st.vx) > max_trans) max_trans = fabs(st.vx);
            if (fabs(st.vz) > max_trans) max_trans = fabs(st.vz);
        }
        printf("  50 steps on-axis <100> T=0K: max transverse velocity = %.3e, depth = %.1f A\n",
               max_trans, st.y);
        /* Diamond-cubic <100> has a 4_1 screw axis (1 atom every a0/4 = 1.358 A rotating 90 deg),
         * so a channeled ion undergoes a tiny stable corkscrew oscillation (< 0.1 deg) */
        check(max_trans < 2e-3 && fabs(st.y - 50.0 * 0.25 * MC_SI_A0) < 5.0,
              "<100> axial channel maintains stable 4_1 screw channeling at T=0 K");
    }

    /* On-axis <110> hexagonal channel center at T = 0 K:
     * Along [011]/sqrt(2), center (x_c, y_c, z_c) = (0.375, 0.5, 0.0)*a0 has mirror symmetry
     * in x_c -> simultaneous collision pairs cancel transverse kicks in x_c identically!
     */
    {
        struct mc_xtal_frame fr;
        struct mc_mat si;
        struct mc_xtal_el xel;
        struct mc_ion_state st;
        struct mc_rng rng;
        int Z1, step;
        double M1, max_trans = 0.0;

        mc_mat_props(Si, &si);
        mc_ion_props(B, &Z1, &M1, &xel);
        mc_xtal_init_frame(&fr, Or110, 0.0);
        mc_rng_seed(&rng, 42ULL, 2ULL, 1ULL);

        memset(&st, 0, sizeof(st));
        st.vx = 0.0; st.vy = 1.0; st.vz = 0.0; /* pure [011] */
        /* Exact <110> hexagonal channel center: (x_c, y_c - z_c) = (0.625, 0.0) */
        st.xtal_off[0] = 0.625 * MC_SI_A0;
        st.xtal_off[1] = 0.000 * MC_SI_A0;
        st.xtal_off[2] = 0.000 * MC_SI_A0;
        st.E = 35000.0;

        for (step = 0; step < 50; step++) {
            double dL, vac, dE;
            mc_xtal_step(&st, Z1, M1, &xel, &si, &fr, 0.0, 1e6, &rng, &dL, &vac, &dE);
            if (fabs(st.vx) > max_trans) max_trans = fabs(st.vx);
            if (fabs(st.vz) > max_trans) max_trans = fabs(st.vz);
        }
        printf("  50 steps on-axis <110> T=0K: max transverse velocity = %.3e, depth = %.1f A\n",
               max_trans, st.y);
        check(max_trans < 2e-3 && st.y > 80.0,
              "<110> axial hexagonal channel preserves channeling symmetry at T=0 K");
    }
}

/* 4. Verify NRT Kinchin-Pease thresholds & monotonic growth */
static void test_nrt(void)
{
    double v0 = mc_nrt_vacancies(10.0, 14, 28.086, 15.0);
    double v1 = mc_nrt_vacancies(25.0, 14, 28.086, 15.0);
    double v2 = mc_nrt_vacancies(1000.0, 14, 28.086, 15.0);
    double v3 = mc_nrt_vacancies(10000.0, 14, 28.086, 15.0);
    printf("  NRT vacancies in Si: T=10eV -> %.2f, 25eV -> %.2f, 1keV -> %.2f, 10keV -> %.2f\n",
           v0, v1, v2, v3);
    check(v0 == 0.0 && v1 == 1.0 && v2 > 15.0 && v2 < 30.0 && v3 > v2,
          "NRT modified Kinchin-Pease thresholds and cascade yield are physically accurate");
}

int main(void)
{
    test_zbl_scattering();
    test_electronic_stopping();
    test_crystal_symmetry();
    test_nrt();
    if (fail) {
        fprintf(stderr, "FAILED %d check(s)\n", fail);
        return 1;
    }
    printf("ALL MC PHYSICS UNIT TESTS PASSED\n");
    return 0;
}
