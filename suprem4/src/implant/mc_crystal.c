/*
 * mc_crystal.c - Diamond-cubic crystalline silicon BCA channeling engine
 * for SUPREM-IV Monte Carlo ion implantation.
 *
 * Features:
 *   - Exact diamond-cubic 8-atom conventional unit cell (a0 = 5.431 A)
 *   - Orthonormal crystal orientation transform matching mater.c (100/110/111)
 *   - Debye 3D Gaussian thermal vibrations at wafer temperature mc.temp
 *   - Simultaneous weak-collision detection and vectorial momentum summation
 *     (preserves axial <100>, <110>, <111> and planar channel symmetry)
 *   - Robinson-Torrens asymptote shift from reduced time integral tau
 *   - Impact-parameter-dependent Oen-Robinson + non-local electronic stopping
 *   - Dynamic damage / local amorphization switch (f_am = DAM / amorph_thr)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "material.h"
#include "implant.h"
#include "mc_impl.h"

/* 8-atom diamond-cubic basis coordinates pre-multiplied by a0 = 5.431 A */
static const double SI_BASIS_A0[8][3] = {
    { 0.00000, 0.00000, 0.00000 },
    { 0.00000, 2.71550, 2.71550 },
    { 2.71550, 0.00000, 2.71550 },
    { 2.71550, 2.71550, 0.00000 },
    { 1.35775, 1.35775, 1.35775 },
    { 1.35775, 4.07325, 4.07325 },
    { 4.07325, 1.35775, 4.07325 },
    { 4.07325, 4.07325, 1.35775 }
};

/* Fast 3D Gaussian vector via Marsaglia polar method (2 calls, zero cos/sin) */
static void gauss3(struct mc_rng *rng, double *g0, double *g1, double *g2)
{
    double u, v, s, f;
    do {
        u = 2.0 * mc_rng_uniform(rng) - 1.0;
        v = 2.0 * mc_rng_uniform(rng) - 1.0;
        s = u * u + v * v;
    } while (s >= 1.0 || s < 1.0e-30);
    f = sqrt(-2.0 * log(s) / s);
    *g0 = u * f;
    *g1 = v * f;
    do {
        u = 2.0 * mc_rng_uniform(rng) - 1.0;
        v = 2.0 * mc_rng_uniform(rng) - 1.0;
        s = u * u + v * v;
    } while (s >= 1.0 || s < 1.0e-30);
    *g2 = u * sqrt(-2.0 * log(s) / s);
}

/* Crystalline search constants (Angstroms) */
#define MC_XTAL_PMAX    2.25  /* impact parameter cutoff (> <110> channel radius ~1.99 A) */
#define MC_XTAL_SMAX    3.90  /* forward search horizon (> <110> spacing a0/sqrt(2) = 3.84 A) */
#define MC_XTAL_SMIN    0.05  /* minimum forward projection to consider a new atom */
#define MC_XTAL_SSIM    0.30  /* simultaneous collision longitudinal window */

static void normalize3(double v[3])
{
    double n = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    if (n > 0.0) {
        v[0] /= n; v[1] /= n; v[2] /= n;
    }
}

static void cross3(const double a[3], const double b[3], double c[3])
{
    c[0] = a[1] * b[2] - a[2] * b[1];
    c[1] = a[2] * b[0] - a[0] * b[2];
    c[2] = a[0] * b[1] - a[1] * b[0];
}

/* Build orthonormal simulation <-> crystal rotation matrices matching mater.c:
 *   sim +y (depth into wafer) -> [100], [011], or [111]
 *   sim +x (wafer lateral)    -> [0, 1, -1] / sqrt(2) (standard <110> flat)
 *   sim +z (out of plane)     -> x_xtal x y_xtal
 */
void mc_xtal_init_frame(struct mc_xtal_frame *fr, int orient, double temp_K)
{
    double ex[3], ey[3], ez[3];
    int i, j;

    switch (orient) {
    case Or110:
        ey[0] = 0.0; ey[1] = 1.0; ey[2] = 1.0;
        break;
    case Or111:
        ey[0] = 1.0; ey[1] = 1.0; ey[2] = 1.0;
        break;
    case Or100:
    default:
        ey[0] = 1.0; ey[1] = 0.0; ey[2] = 0.0;
        break;
    }
    ex[0] = 0.0; ex[1] = 1.0; ex[2] = -1.0;
    normalize3(ex);
    normalize3(ey);
    cross3(ex, ey, ez);
    normalize3(ez);

    /* Columns of R_s2c are the crystal vectors of sim +x, +y, +z */
    for (i = 0; i < 3; i++) {
        fr->R_s2c[i][0] = ex[i];
        fr->R_s2c[i][1] = ey[i];
        fr->R_s2c[i][2] = ez[i];
    }
    for (i = 0; i < 3; i++) {
        for (j = 0; j < 3; j++) {
            fr->R_c2s[i][j] = fr->R_s2c[j][i];
        }
    }
    fr->u1_A = mc_si_debye_u1(temp_K);
}

void mc_xtal_sim_to_xtal(const struct mc_xtal_frame *fr, const double s[3], double c[3])
{
    c[0] = fr->R_s2c[0][0] * s[0] + fr->R_s2c[0][1] * s[1] + fr->R_s2c[0][2] * s[2];
    c[1] = fr->R_s2c[1][0] * s[0] + fr->R_s2c[1][1] * s[1] + fr->R_s2c[1][2] * s[2];
    c[2] = fr->R_s2c[2][0] * s[0] + fr->R_s2c[2][1] * s[1] + fr->R_s2c[2][2] * s[2];
}

void mc_xtal_xtal_to_sim(const struct mc_xtal_frame *fr, const double c[3], double s[3])
{
    s[0] = fr->R_c2s[0][0] * c[0] + fr->R_c2s[0][1] * c[1] + fr->R_c2s[0][2] * c[2];
    s[1] = fr->R_c2s[1][0] * c[0] + fr->R_c2s[1][1] * c[1] + fr->R_c2s[1][2] * c[2];
    s[2] = fr->R_c2s[2][0] * c[0] + fr->R_c2s[2][1] * c[1] + fr->R_c2s[2][2] * c[2];
}

void mc_xtal_reset_prev(struct mc_ion_state *st)
{
    st->n_prev = 0;
    st->prev_head = 0;
    st->rem_flight = 0.0;
}

static int is_prev_site(const struct mc_ion_state *st, int ix, int iy, int iz, int basis)
{
    int i;
    for (i = 0; i < st->n_prev; i++) {
        if (st->prev[i].ix == ix && st->prev[i].iy == iy &&
            st->prev[i].iz == iz && st->prev[i].basis == basis)
            return 1;
    }
    return 0;
}

static void push_prev_site(struct mc_ion_state *st, int ix, int iy, int iz, int basis)
{
    st->prev[st->prev_head].ix = ix;
    st->prev[st->prev_head].iy = iy;
    st->prev[st->prev_head].iz = iz;
    st->prev[st->prev_head].basis = basis;
    st->prev_head = (st->prev_head + 1) % MC_MAX_PREV;
    if (st->n_prev < MC_MAX_PREV) st->n_prev++;
}

struct cand_atom {
    int ix, iy, iz, basis;
    double s_proj;          /* forward projection along v_c (A) */
    double p;               /* impact parameter (A) */
    double bx, by, bz;      /* perpendicular vector from ray to atom (A) */
};

/* Execute one crystalline silicon BCA step (or switch to amorphous pocket based on f_am). */
void mc_xtal_step(struct mc_ion_state *st, int Z1, double M1,
                  const struct mc_xtal_el *xel, const struct mc_mat *si_mat,
                  const struct mc_xtal_frame *fr, double f_am, double max_step_A,
                  struct mc_rng *rng,
                  double *dL_out, double *vac_out, double *dE_el_out)
{
    double pos_s[3], dir_s[3], rc[3], vc[3];
    double a0 = MC_SI_A0, inv_a0 = 1.0 / MC_SI_A0;
    double u_rms, pad, pmax2, pre_pmax2;
    double xmin, xmax, ymin, ymax, zmin, zmax;
    int ix0, ix1, iy0, iy1, iz0, iz1;
    int ix, iy, iz, b, n_cand = 0, i, j;
    struct cand_atom cands[32];
    double s_min = 1.0e30;
    int n_sim = 0;
    struct cand_atom sim[MC_MAX_SIMUL];
    double Se_am, dE_nonloc, dE_loc = 0.0, T_tot = 0.0, vac_tot = 0.0;
    double dvx = 0.0, dvy = 0.0, dvz = 0.0;
    double s_turn_sum = 0.0, s_turn, au, M2 = 28.086, mu;
    double th_arr[MC_MAX_SIMUL];
    double eps_base, or_alpha, or_q0 = 0.0;

    *dL_out = 0.0;
    *vac_out = 0.0;
    *dE_el_out = 0.0;

    /* Local amorphous switch: fully amorphized or probabilistic amorphous pocket */
    if (f_am >= 1.0 || (f_am > 0.0 && mc_rng_uniform(rng) < f_am)) {
        double T_nuc = 0.0, dE_el = 0.0, dL = 0.0, hit_M2 = 0.0, hit_Ed = 0.0;
        int hit_Z2 = 0;
        mc_amorphous_step(st, Z1, M1, xel->se_scale, si_mat, max_step_A, rng,
                          &dL, &T_nuc, &dE_el, &hit_Z2, &hit_M2, &hit_Ed);
        mc_xtal_reset_prev(st);
        *dL_out = dL;
        *dE_el_out = dE_el;
        if (hit_Z2 > 0) *vac_out = mc_nrt_vacancies(T_nuc, hit_Z2, hit_M2, hit_Ed);
        return;
    }

    /* Transform simulation position & direction into crystal cubic frame */
    pos_s[0] = st->x; pos_s[1] = st->y; pos_s[2] = st->z;
    dir_s[0] = st->vx; dir_s[1] = st->vy; dir_s[2] = st->vz;
    mc_xtal_sim_to_xtal(fr, pos_s, rc);
    rc[0] += st->xtal_off[0];
    rc[1] += st->xtal_off[1];
    rc[2] += st->xtal_off[2];
    mc_xtal_sim_to_xtal(fr, dir_s, vc);

    /* Thermal vibration + gentle strain broadening from sub-threshold point defects */
    u_rms = fr->u1_A;
    if (f_am > 0.0) u_rms = sqrt(u_rms * u_rms + 0.04 * f_am);

    pad = MC_XTAL_PMAX + 3.2 * u_rms + 0.05;
    pmax2 = MC_XTAL_PMAX * MC_XTAL_PMAX;
    pre_pmax2 = pad * pad;

    /* Tight bounding box of forward search cylinder */
    xmin = (vc[0] > 0.0 ? rc[0] : rc[0] + MC_XTAL_SMAX * vc[0]) - pad;
    xmax = (vc[0] > 0.0 ? rc[0] + MC_XTAL_SMAX * vc[0] : rc[0]) + pad;
    ymin = (vc[1] > 0.0 ? rc[1] : rc[1] + MC_XTAL_SMAX * vc[1]) - pad;
    ymax = (vc[1] > 0.0 ? rc[1] + MC_XTAL_SMAX * vc[1] : rc[1]) + pad;
    zmin = (vc[2] > 0.0 ? rc[2] : rc[2] + MC_XTAL_SMAX * vc[2]) - pad;
    zmax = (vc[2] > 0.0 ? rc[2] + MC_XTAL_SMAX * vc[2] : rc[2]) + pad;

    ix0 = (int)floor(xmin * inv_a0); ix1 = (int)floor(xmax * inv_a0);
    iy0 = (int)floor(ymin * inv_a0); iy1 = (int)floor(ymax * inv_a0);
    iz0 = (int)floor(zmin * inv_a0); iz1 = (int)floor(zmax * inv_a0);

    for (ix = ix0; ix <= ix1; ix++) {
        double rx = ix * a0 - rc[0];
        for (iy = iy0; iy <= iy1; iy++) {
            double ry = iy * a0 - rc[1];
            for (iz = iz0; iz <= iz1; iz++) {
                double rz = iz * a0 - rc[2];
                for (b = 0; b < 8; b++) {
                    double ax0 = rx + SI_BASIS_A0[b][0];
                    double ay0 = ry + SI_BASIS_A0[b][1];
                    double az0 = rz + SI_BASIS_A0[b][2];
                    double s0 = ax0 * vc[0] + ay0 * vc[1] + az0 * vc[2];
                    double bx0, by0, bz0, p02;
                    double ax, ay, az, s_proj, bx, by, bz, p2;

                    if (s0 < -0.35 || s0 > MC_XTAL_SMAX + 0.35) continue;
                    bx0 = ax0 - s0 * vc[0];
                    by0 = ay0 - s0 * vc[1];
                    bz0 = az0 - s0 * vc[2];
                    p02 = bx0 * bx0 + by0 * by0 + bz0 * bz0;
                    if (p02 > pre_pmax2) continue;

                    if (is_prev_site(st, ix, iy, iz, b)) continue;

                    /* Apply 3D Gaussian Debye thermal vibration */
                    if (u_rms > 0.0) {
                        double g0, g1, g2;
                        gauss3(rng, &g0, &g1, &g2);
                        ax = ax0 + u_rms * g0;
                        ay = ay0 + u_rms * g1;
                        az = az0 + u_rms * g2;
                    } else {
                        ax = ax0; ay = ay0; az = az0;
                    }

                    s_proj = ax * vc[0] + ay * vc[1] + az * vc[2];
                    if (s_proj < MC_XTAL_SMIN || s_proj > MC_XTAL_SMAX) continue;
                    bx = ax - s_proj * vc[0];
                    by = ay - s_proj * vc[1];
                    bz = az - s_proj * vc[2];
                    p2 = bx * bx + by * by + bz * bz;
                    if (p2 > pmax2) continue;

                    if (s_proj < s_min) s_min = s_proj;
                    if (n_cand < 32) {
                        cands[n_cand].ix = ix;
                        cands[n_cand].iy = iy;
                        cands[n_cand].iz = iz;
                        cands[n_cand].basis = b;
                        cands[n_cand].s_proj = s_proj;
                        cands[n_cand].p = sqrt(p2);
                        cands[n_cand].bx = bx;
                        cands[n_cand].by = by;
                        cands[n_cand].bz = bz;
                        n_cand++;
                    }
                }
            }
        }
    }

    Se_am = mc_se_amorphous(Z1, M1, st->E, si_mat, xel->se_scale);

    /* If no collision partner within horizon, drift cleanly forward */
    if (n_cand == 0) {
        double drift = (MC_XTAL_SMAX - 0.5 < max_step_A) ? (MC_XTAL_SMAX - 0.5) : max_step_A;
        double dE = (1.0 - xel->x_loc) * Se_am * drift;
        if (dE > st->E) dE = st->E;
        st->x += st->vx * drift;
        st->y += st->vy * drift;
        st->z += st->vz * drift;
        st->E -= dE;
        *dL_out = drift;
        *dE_el_out = dE;
        return;
    }

    /* Select all simultaneous collision partners within MC_XTAL_SSIM of s_min */
    for (i = 0; i < n_cand; i++) {
        if (cands[i].s_proj <= s_min + MC_XTAL_SSIM) {
            if (n_sim < MC_MAX_SIMUL) {
                sim[n_sim++] = cands[i];
            } else {
                /* Keep closest impact parameters if more than MC_MAX_SIMUL */
                int worst = 0;
                for (j = 1; j < MC_MAX_SIMUL; j++) {
                    if (sim[j].p > sim[worst].p) worst = j;
                }
                if (cands[i].p < sim[worst].p) sim[worst] = cands[i];
            }
        }
    }

    /* Check if mesh boundary comes before collision apex */
    au = mc_zbl_au(Z1, 14);
    mu = M2 / M1; /* M2 / M1 for Robinson-Torrens apex formula */
    eps_base = (au * M2 * st->E) / (Z1 * 14.0 * MC_E2_4PIEPS0 * (M1 + M2));

    for (i = 0; i < n_sim; i++) {
        double s_red = sim[i].p / au;
        double th_cm, tau_red, dx1;
        mc_zbl_scatter(eps_base, s_red, &th_cm, &tau_red);
        th_arr[i] = th_cm;
        dx1 = (2.0 * au * tau_red + (mu - 1.0) * sim[i].p * tan(0.5 * th_cm)) / (1.0 + mu);
        if (dx1 < -0.5 * sim[i].s_proj) dx1 = -0.5 * sim[i].s_proj;
        if (dx1 > 0.8 * sim[i].s_proj) dx1 = 0.8 * sim[i].s_proj;
        s_turn_sum += (sim[i].s_proj - dx1);
    }
    s_turn = s_turn_sum / (double)n_sim;
    if (s_turn < 0.05) s_turn = 0.05;
    if (s_turn > s_min) s_turn = s_min;

    /* If boundary is reached before collision apex, drift to boundary without colliding */
    if (s_turn >= max_step_A) {
        double dE = (1.0 - xel->x_loc) * Se_am * max_step_A;
        if (dE > st->E) dE = st->E;
        st->x += st->vx * max_step_A;
        st->y += st->vy * max_step_A;
        st->z += st->vz * max_step_A;
        st->E -= dE;
        *dL_out = max_step_A;
        *dE_el_out = dE;
        return;
    }

    /* Advance to collision apex */
    st->x += st->vx * s_turn;
    st->y += st->vy * s_turn;
    st->z += st->vz * s_turn;

    /* Precompute Oen-Robinson local electronic stopping normalization once per step */
    or_alpha = xel->c_or / au;
    {
        double ap = or_alpha * MC_XTAL_PMAX;
        double denom = 1.0 - (1.0 + ap) * exp(-ap);
        if (denom > 1.0e-12)
            or_q0 = xel->x_loc * (Se_am * or_alpha * or_alpha) / (2.0 * PI * si_mat->N_atom * denom);
    }

    /* Compute nuclear deflections, energy losses, and local electronic losses */
    for (i = 0; i < n_sim; i++) {
        double th_cm = th_arr[i];
        double sin_h, cos_h, T_j, m_ratio, denom, cos_psi, sin_psi, v_rat;
        double ubx, uby, ubz;

        sin_h = sin(0.5 * th_cm);
        cos_h = cos(0.5 * th_cm);
        T_j = (4.0 * M1 * M2 / ((M1 + M2) * (M1 + M2))) * st->E * sin_h * sin_h;
        if (T_j > st->E) T_j = st->E;

        m_ratio = M1 / M2;
        denom = sqrt(1.0 + m_ratio * m_ratio + 2.0 * m_ratio * (cos_h * cos_h - sin_h * sin_h));
        if (denom > 1.0e-15) {
            cos_psi = (m_ratio + (cos_h * cos_h - sin_h * sin_h)) / denom;
            sin_psi = (2.0 * sin_h * cos_h) / denom;
        } else {
            cos_psi = 0.0;
            sin_psi = 1.0;
        }
        if (cos_psi > 1.0) cos_psi = 1.0;
        if (cos_psi < -1.0) cos_psi = -1.0;

        /* Unit vector pointing from ray to atom */
        if (sim[i].p > 1.0e-10) {
            ubx = sim[i].bx / sim[i].p;
            uby = sim[i].by / sim[i].p;
            ubz = sim[i].bz / sim[i].p;
        } else {
            /* Exact head-on: pick random transverse vector */
            double phi = 2.0 * PI * mc_rng_uniform(rng);
            double dummy_x, dummy_y, dummy_z;
            mc_deflect_dir(vc[0], vc[1], vc[2], 0.0, 1.0, phi, &dummy_x, &dummy_y, &dummy_z);
            ubx = dummy_x; uby = dummy_y; ubz = dummy_z;
        }

        v_rat = (st->E > 0.0) ? sqrt(fmax(0.0, 1.0 - T_j / st->E)) : 0.0;
        /* Ion deflects AWAY from target atom (-ub) */
        dvx += (v_rat * cos_psi - 1.0) * vc[0] - v_rat * sin_psi * ubx;
        dvy += (v_rat * cos_psi - 1.0) * vc[1] - v_rat * sin_psi * uby;
        dvz += (v_rat * cos_psi - 1.0) * vc[2] - v_rat * sin_psi * ubz;

        T_tot += T_j;
        vac_tot += mc_nrt_vacancies(T_j, 14, M2, MC_SI_ED_EV);
        dE_loc += or_q0 * exp(-or_alpha * sim[i].p);

        push_prev_site(st, sim[i].ix, sim[i].iy, sim[i].iz, sim[i].basis);
    }

    /* Update direction in crystal frame and transform back to simulation frame */
    {
        double vnew_c[3], vnew_s[3];
        vnew_c[0] = vc[0] + dvx;
        vnew_c[1] = vc[1] + dvy;
        vnew_c[2] = vc[2] + dvz;
        if (vnew_c[0] * vnew_c[0] + vnew_c[1] * vnew_c[1] + vnew_c[2] * vnew_c[2] > 1.0e-18) {
            normalize3(vnew_c);
            mc_xtal_xtal_to_sim(fr, vnew_c, vnew_s);
            normalize3(vnew_s);
            st->vx = vnew_s[0];
            st->vy = vnew_s[1];
            st->vz = vnew_s[2];
        }
    }

    /* Non-local electronic stopping over s_turn + local Oen-Robinson loss */
    dE_nonloc = (1.0 - xel->x_loc) * Se_am * s_turn;
    {
        double dE_el = dE_nonloc + dE_loc;
        if (T_tot + dE_el > st->E) {
            double sc = (T_tot + dE_el > 0.0) ? (st->E / (T_tot + dE_el)) : 0.0;
            T_tot *= sc;
            dE_el *= sc;
        }
        st->E -= (T_tot + dE_el);
        if (st->E < 0.0) st->E = 0.0;
        *dL_out = s_turn;
        *vac_out = vac_tot;
        *dE_el_out = dE_el;
    }
}
