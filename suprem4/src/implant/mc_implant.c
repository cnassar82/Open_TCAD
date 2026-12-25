/*
 * mc_implant.c - Top-level driver for SUPREM-IV Binary Collision Approximation
 * (BCA) Monte Carlo ion implantation (both amorphous and crystalline silicon).
 *
 * Handles:
 *   - 1D and 2D multi-material mesh transport via mc_mesh.c
 *   - Crystalline Si channeling (mc_crystal.c) & amorphous TRIM (mc_phys.c)
 *   - Molecular BF2 dissociation into 1 B + 2 F fragments
 *   - Fluorine / Ge / Si pre-amorphization (PAI) & dynamic dose-dependent
 *     damage accumulation into SUPREM's DAM field (coupled to sper.c)
 *   - Multi-rotation symmetric implants (mult.rot)
 *   - OpenMP parallelism with deterministic per-ion PRNG streams
 *   - Depth-based trajectory splitting (mc.split) for low-noise deep tails
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#ifdef _OPENMP
#include <omp.h>
#endif
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "impurity.h"
#include "material.h"
#include "implant.h"
#include "mc_impl.h"

#define MC_MAX_STEPS      200000
#define MC_MAX_SPLIT_LVL  3
#define MC_STACK_CAP      16

struct mc_frag {
    int sup_ion;
    int Z1;
    double M1;
    double E_eV;
    struct mc_xtal_el xel;
    int tally_dopant;
};

/* Current material of an ion inside 1D mesh, 2D mesh, or 2D side pad */
static int current_material(const struct mc_mesh *m, const struct mc_ion_state *st)
{
    if (m->is_1d) {
        if (st->tri_id < 0 || st->tri_id >= m->n_segs) return -1;
        return m->seg_mat[st->tri_id];
    }
    if (st->pad_side != 0) {
        const struct mc_pad *pad = (st->pad_side < 0) ? &m->pad_left : &m->pad_right;
        if (st->pad_layer < 0 || st->pad_layer >= pad->n) return -1;
        return pad->layers[st->pad_layer].mat;
    }
    if (st->tri_id < 0 || st->tri_id >= m->n_tris) return -1;
    return m->tris[st->tri_id].mat;
}

/* Track one fragment (plus any split children) until all copies stop or escape. */
static void track_fragment(const struct mc_mesh *mesh,
                           const struct mc_mat mats[MAXMAT],
                           const struct mc_xtal_frame *xfr,
                           const struct mc_frag *frag,
                           const struct mc_opts *opts,
                           const double *dam_cur,
                           double amorph_thr_val,
                           double x_pad_min, double x_pad_max,
                           const double split_y[MC_MAX_SPLIT_LVL],
                           const struct mc_ion_state *init_st,
                           mc_u64 base_seed, mc_u64 ion_tag,
                           double *gain_dop, double *gain_dam, double *gain_iv,
                           double *sum_w_stop, double *sum_wy, double *sum_wy2,
                           double *sum_w_back)
{
    struct mc_ion_state stack[MC_STACK_CAP];
    struct mc_rng rng_stack[MC_STACK_CAP];
    int sp = 0;
    mc_u64 split_ctr = 1ULL;

    stack[0] = *init_st;
    mc_rng_seed(&rng_stack[0], base_seed, ion_tag, 0ULL);
    sp = 1;

    while (sp > 0) {
        struct mc_ion_state st;
        struct mc_rng rng;
        int steps = 0;
        int escaped = 0;

        sp--;
        st = stack[sp];
        rng = rng_stack[sp];

        while (st.E > MC_E_STOP_EV && steps < MC_MAX_STEPS) {
            int mat_id = current_material(mesh, &st);
            const struct mc_mat *mat;
            int exit_edge = -1;
            double dist_b, dL = 0.0, dE_el = 0.0, vac = 0.0;
            double x_old = st.x, y_old = st.y;

            if (mat_id < 0 || mat_id >= MAXMAT) { escaped = 1; break; }
            mat = &mats[mat_id];
            dist_b = mc_mesh_dist_to_boundary(mesh, &st, &exit_edge);

            /* Depth-based trajectory splitting for low-noise deep tails (only inside domain) */
            if (opts->split && frag->tally_dopant && st.pad_side == 0 &&
                st.split_level < MC_MAX_SPLIT_LVL &&
                st.E > 2.5 * MC_E_STOP_EV &&
                st.y > split_y[st.split_level] &&
                sp < MC_STACK_CAP) {
                st.weight *= 0.5;
                st.split_level++;
                stack[sp] = st;
                mc_rng_seed(&rng_stack[sp], base_seed, ion_tag, split_ctr++);
                sp++;
            }

            /* Execute crystalline Si step or amorphous BCA step */
            if (mat->is_si_crystal && !opts->amorphous) {
                double f_am = 0.0;
                if (dam_cur && amorph_thr_val > 0.0) {
                    double loc_dam = mc_mesh_local_damage(mesh, &st, dam_cur);
                    if (loc_dam >= amorph_thr_val) {
                        f_am = 1.0;
                    } else if (loc_dam > 0.0) {
                        /* Poisson defect-overlap probability: Frenkel pairs (I+V) dechannel
                         * ions smoothly before reaching full amorphization threshold */
                        f_am = 1.0 - exp(-2.5 * (loc_dam / amorph_thr_val));
                    }
                }
                mc_xtal_step(&st, frag->Z1, frag->M1, &frag->xel, mat, xfr,
                             f_am, dist_b, &rng, &dL, &vac, &dE_el);
            } else {
                double T_nuc = 0.0, hit_M2 = 0.0, hit_Ed = 0.0;
                int hit_Z2 = 0;
                mc_amorphous_step(&st, frag->Z1, frag->M1, frag->xel.se_scale, mat,
                                  dist_b, &rng, &dL, &T_nuc, &dE_el,
                                  &hit_Z2, &hit_M2, &hit_Ed);
                if (hit_Z2 > 0 && T_nuc >= hit_Ed) {
                    vac = mc_nrt_vacancies(T_nuc, hit_Z2, hit_M2, hit_Ed);
                }
            }

            /* Tally NRT vacancies at collision site inside domain */
            if (vac > 0.0 && st.pad_side == 0 && st.tri_id >= 0) {
                double xc = 0.5 * (x_old + st.x);
                double yc = 0.5 * (y_old + st.y);
                if (gain_dam && mat_id == Si) {
                    mc_mesh_tally_point(mesh, st.tri_id, xc, yc, st.weight * vac, gain_dam);
                }
                if (gain_iv && (mat_id == Si || mat_id == Poly || mat_id == GaAs)) {
                    mc_mesh_tally_point(mesh, st.tri_id, xc, yc, st.weight * vac, gain_iv);
                }
            }

            /* Did we hit the element/layer boundary? */
            if (dL >= dist_b - 1.0e-7 && st.E > MC_E_STOP_EV) {
                int rc = mc_mesh_cross_boundary(mesh, &st, exit_edge, x_pad_min, x_pad_max);
                if (rc <= 0) {
                    escaped = (rc < 0) ? -1 : 1;
                    break;
                }
            }
            steps++;
        }

        if (escaped != 0) {
            if (escaped < 0 && frag->tally_dopant && st.pad_side == 0) {
                *sum_w_back += st.weight;
            }
            continue;
        }

        /* Ion stopped inside solid: tally dopant if inside the 1D/2D mesh domain */
        if (frag->tally_dopant && st.pad_side == 0 && st.tri_id >= 0) {
            if (gain_dop) {
                mc_mesh_tally_point(mesh, st.tri_id, st.x, st.y, st.weight, gain_dop);
            }
            *sum_w_stop += st.weight;
            *sum_wy     += st.weight * (st.y - mesh->ymin);
            *sum_wy2    += st.weight * (st.y - mesh->ymin) * (st.y - mesh->ymin);
        }
    }
}

/* ========================================================================
 * Main SUPREM-IV Monte Carlo Implant Driver
 * ======================================================================== */

int do_mc_implant(int ion, double dose, double energy, const struct mc_opts *opts,
                  int sol, int isol, int vsol)
{
    extern double amorph_thr;
    struct mc_mesh mesh;
    struct mc_mat mats[MAXMAT];
    struct mc_xtal_frame xfr;
    struct mc_frag frags[3];
    int n_frags = 0, f, m_id, i, b, n_batch, n_threads = 1;
    int lion = (ion == I) ? iSi : ion;
    double eff = 0.0;
    double *gain_dop = NULL;
    double *gain_dam = NULL;
    double *gain_iv  = NULL;
    double *dam_cur  = NULL;
    double R_est_A, pad_w = 0.0, x_pad_min = 0.0, x_pad_max = 0.0, W_tot = 0.0;
    double tilt_rad, base_rot_rad, w_per_ion;
    double tot_w_stop = 0.0, tot_wy = 0.0, tot_wy2 = 0.0, tot_w_back = 0.0;
    double tot_w_launch = 0.0;
    double split_y[MC_MAX_SPLIT_LVL];
    int mult_rot = (opts->mult_rot > 1) ? opts->mult_rot : 1;
    int want_dam = 0;

    if (energy <= 0.0) {
        fprintf(stderr, "ERROR: montecarlo implant requires positive energy\n");
        return -1;
    }
    if (dose <= 0.0) return 0;

    mc_phys_init();
    for (m_id = 0; m_id < MAXMAT; m_id++) mc_mat_props(m_id, &mats[m_id]);
    mc_xtal_init_frame(&xfr, sub_ornt, opts->temp_K);

    /* Configure ion fragments (handles BF2 molecular dissociation into B + 2 F) */
    if (ion == BF2) {
        double mB = 10.811, mF = 18.998, mTot = 10.811 + 2.0 * 18.998;
        frags[0].sup_ion = B;
        mc_ion_props(B, &frags[0].Z1, &frags[0].M1, &frags[0].xel);
        frags[0].E_eV = energy * 1000.0 * (mB / mTot);
        frags[0].tally_dopant = 1;

        frags[1].sup_ion = FLUORINE;
        mc_ion_props(FLUORINE, &frags[1].Z1, &frags[1].M1, &frags[1].xel);
        frags[1].E_eV = energy * 1000.0 * (mF / mTot);
        frags[1].tally_dopant = 0;

        frags[2] = frags[1];
        n_frags = 3;
    } else if (ion == FLUORINE) {
        frags[0].sup_ion = FLUORINE;
        mc_ion_props(FLUORINE, &frags[0].Z1, &frags[0].M1, &frags[0].xel);
        frags[0].E_eV = energy * 1000.0;
        frags[0].tally_dopant = 0;
        n_frags = 1;
    } else {
        frags[0].sup_ion = ion;
        if (mc_ion_props(ion, &frags[0].Z1, &frags[0].M1, &frags[0].xel) != 0) {
            fprintf(stderr, "ERROR: montecarlo implant: unsupported ion code %d\n", ion);
            return -1;
        }
        frags[0].E_eV = energy * 1000.0;
        frags[0].tally_dopant = (sol >= 0) ? 1 : 0;
        n_frags = 1;
    }

    if (mc_mesh_build(&mesh) != 0) {
        fprintf(stderr, "ERROR: montecarlo implant: failed to build mesh snapshot\n");
        mc_mesh_free(&mesh);
        return -1;
    }

    /* Damage / amorphization coupling (shared with sup4gs.dam & sper.c) */
    eff = dam_eff(lion) * opts->dam_factor;
    want_dam = (amorph_thr > 0.0 && eff > 0.0) ? 1 : 0;

    gain_dop = (double *)calloc(mesh.n_nodes + 1, sizeof(double));
    gain_dam = (double *)calloc(mesh.n_nodes + 1, sizeof(double));
    if (opts->calc_iv && isol >= 0 && vsol >= 0)
        gain_iv = (double *)calloc(mesh.n_nodes + 1, sizeof(double));
    dam_cur = (double *)calloc(mesh.n_nodes + 1, sizeof(double));
    if (!gain_dop || !gain_dam || !dam_cur || (opts->calc_iv && !gain_iv)) {
        fprintf(stderr, "ERROR: montecarlo implant: out of memory\n");
        free(gain_dop); free(gain_dam); free(gain_iv); free(dam_cur);
        mc_mesh_free(&mesh);
        return -1;
    }

    /* Load any pre-existing silicon damage (e.g. from prior Ge/Si/F PAI implant) */
    if (imptosol[DAM] >= 0) {
        int ds = imptosol[DAM];
        for (i = 0; i < mesh.n_nodes; i++) {
            if (mesh.node_mat[i] == Si && nd[i]->sol[ds] > 0.0)
                dam_cur[i] = nd[i]->sol[ds];
        }
    }

    /* Estimate amorphous CSDA range in Si for side-pad width & split checkpoints */
    R_est_A = mc_estimate_range_A(frags[0].Z1, frags[0].M1, frags[0].E_eV,
                                  &mats[Si], frags[0].xel.se_scale);
    if (R_est_A < 50.0) R_est_A = 50.0;

    tilt_rad = opts->tilt_deg * PI / 180.0;
    base_rot_rad = opts->rot_deg * PI / 180.0;

    if (!mesh.is_1d) {
        double r_pad = opts->amorphous ? R_est_A : (3.5 * R_est_A);
        /* Include horizontal beam shift from y_launch (above tallest feature) down to pad tops */
        double dy_top = fmax(mesh.y_top_left, mesh.y_top_right) - (mesh.ymin - 100.0);
        double tilt_shift = (cos(tilt_rad) > 1.0e-3) ? (dy_top * fabs(tan(tilt_rad))) : 0.0;
        pad_w = r_pad * fabs(sin(tilt_rad)) + 1.5 * R_est_A + tilt_shift;
        if (pad_w < 200.0) pad_w = 200.0;
        x_pad_min = mesh.xmin - pad_w;
        x_pad_max = mesh.xmax + pad_w;
        W_tot = x_pad_max - x_pad_min;
        w_per_ion = dose * (W_tot / MC_A_PER_CM) / (double)opts->n_ions;
    } else {
        w_per_ion = dose / (double)opts->n_ions;
    }

    /* Depth checkpoints for unbiased trajectory splitting in deep tails (max 2^3 = 8x) */
    for (i = 0; i < MC_MAX_SPLIT_LVL; i++) {
        double scale = opts->amorphous ? (1.7 + 0.75 * (double)i) : (2.1 + 1.15 * (double)i);
        split_y[i] = mesh.ymin + R_est_A * scale;
    }

    /* Decide sequential batch count and geometric dose schedule for dynamic damage.
     * Geometric spacing starts with a small initial dose (~1.5% of total) so high-dose
     * implants (1e15-1e16 cm-2) smoothly build up dechanneling from the earliest 1e14 cm-2
     * instead of putting 1/12 of the dose into pristine crystal.
     */
    n_batch = 1;
    if (!opts->amorphous && opts->dyn_damage && want_dam && opts->n_ions >= 200) {
        double est_vac = 0.0;
        for (f = 0; f < n_frags; f++) est_vac += frags[f].E_eV / 45.0;
        if (dose * eff * est_vac / (R_est_A / MC_A_PER_CM) >= 0.01 * amorph_thr) {
            n_batch = 12;
            if (opts->n_ions < 1200) n_batch = 6;
        }
    }

#ifdef _OPENMP
    n_threads = omp_get_max_threads();
    if (n_threads < 1) n_threads = 1;
#else
    n_threads = 1;
#endif

    /* Allocate thread-local tally buffers for clean parallel reduction */
    {
        size_t stride = (size_t)mesh.n_nodes + 1;
        double batch_frac[16];
        double *tl_dop = (double *)malloc(sizeof(double) * stride * (size_t)n_threads);
        double *tl_dam = (double *)malloc(sizeof(double) * stride * (size_t)n_threads);
        double *tl_iv  = gain_iv ? (double *)malloc(sizeof(double) * stride * (size_t)n_threads) : NULL;
        if (!tl_dop || !tl_dam || (gain_iv && !tl_iv)) {
            fprintf(stderr, "ERROR: montecarlo implant: out of memory for thread buffers\n");
            free(tl_dop); free(tl_dam); free(tl_iv);
            free(gain_dop); free(gain_dam); free(gain_iv); free(dam_cur);
            mc_mesh_free(&mesh);
            return -1;
        }

        /* Geometric dose fractions for batches (sum = 1.0) so early batches are small */
        {
            double r_geo = 1.45, sum_g = 0.0, g_val = 1.0;
            for (b = 0; b < n_batch; b++) {
                batch_frac[b] = (n_batch == 1) ? 1.0 : g_val;
                sum_g += batch_frac[b];
                g_val *= r_geo;
            }
            for (b = 0; b < n_batch; b++) batch_frac[b] /= sum_g;
        }

        for (b = 0; b < n_batch; b++) {
            int i_start = (int)((long long)b * opts->n_ions / n_batch);
            int i_end   = (int)((long long)(b + 1) * opts->n_ions / n_batch);
            int n_b = i_end - i_start;
            /* Equal statistical resolution per batch, weighted by geometric dose fraction */
            double w_batch_ion = (n_b > 0) ? (w_per_ion * (double)opts->n_ions * batch_frac[b] / (double)n_b) : 0.0;
            double b_w_stop = 0.0, b_wy = 0.0, b_wy2 = 0.0, b_w_back = 0.0, b_w_launch = 0.0;
            int t_id;

            if (n_b <= 0) continue;
            memset(tl_dop, 0, sizeof(double) * stride * (size_t)n_threads);
            memset(tl_dam, 0, sizeof(double) * stride * (size_t)n_threads);
            if (tl_iv) memset(tl_iv, 0, sizeof(double) * stride * (size_t)n_threads);

#ifdef _OPENMP
#pragma omp parallel for schedule(dynamic, 64) \
    reduction(+:b_w_stop, b_wy, b_wy2, b_w_back, b_w_launch)
#endif
            for (i = 0; i < n_b; i++) {
                int tid = 0;
                int ion_idx = i_start + i;
                struct mc_rng launch_rng;
                double rot_rad, dx, dy, dz;
                double x0 = 0.0, y0 = 0.0;
                int tri0 = 0, ps0 = 0, pl0 = -1;
                double xoff[3];
                int fi;
                double *my_dop, *my_dam, *my_iv;

#ifdef _OPENMP
                tid = omp_get_thread_num();
#endif
                my_dop = tl_dop + (size_t)tid * stride;
                my_dam = tl_dam + (size_t)tid * stride;
                my_iv  = tl_iv  ? (tl_iv + (size_t)tid * stride) : NULL;

                mc_rng_seed(&launch_rng, (mc_u64)opts->seed, (mc_u64)ion_idx + 1ULL, 0xA5A5A5A5ULL);

                /* Multi-rotation azimuth selection */
                rot_rad = base_rot_rad;
                if (mult_rot > 1) {
                    int r_idx = ion_idx % mult_rot;
                    rot_rad = base_rot_rad + (double)r_idx * (2.0 * PI / (double)mult_rot);
                }

                /* Beam unit vector matching SUPREM surf.c / implant_tilt.md sign convention:
                 * angle > 0, rotation = 0 travels toward (-sin(theta), +cos(theta), 0)
                 */
                dx = -sin(tilt_rad) * cos(rot_rad);
                dy =  cos(tilt_rad);
                dz =  sin(tilt_rad) * sin(rot_rad);

                /* Random crystal unit-cell phase per ion so flat surfaces sample full cell */
                xoff[0] = mc_rng_uniform(&launch_rng) * MC_SI_A0;
                xoff[1] = mc_rng_uniform(&launch_rng) * MC_SI_A0;
                xoff[2] = mc_rng_uniform(&launch_rng) * MC_SI_A0;

                if (mesh.is_1d) {
                    x0 = 0.0;
                    y0 = mesh.ymin + 1.0e-3;
                    tri0 = 0;
                    ps0 = 0;
                    pl0 = -1;
                } else {
                    /* Stratified lateral launch across [x_pad_min, x_pad_max] */
                    double u_lat = ((double)i + mc_rng_uniform(&launch_rng)) / (double)n_b;
                    double x_launch = x_pad_min + W_tot * u_lat;
                    if (!mc_mesh_launch_2d(&mesh, x_launch, dx, dy, pad_w,
                                           &x0, &y0, &tri0, &ps0, &pl0)) {
                        continue;
                    }
                }

                if (ps0 == 0) b_w_launch += w_batch_ion;

                for (fi = 0; fi < n_frags; fi++) {
                    struct mc_ion_state st0;
                    mc_u64 tag = ((mc_u64)ion_idx * 4ULL) + (mc_u64)fi + 1ULL;
                    memset(&st0, 0, sizeof(st0));
                    st0.x = x0; st0.y = y0; st0.z = 0.0;
                    st0.vx = dx; st0.vy = dy; st0.vz = dz;
                    st0.xtal_off[0] = xoff[0];
                    st0.xtal_off[1] = xoff[1];
                    st0.xtal_off[2] = xoff[2];
                    st0.E = frags[fi].E_eV;
                    st0.weight = w_batch_ion;
                    st0.tri_id = tri0;
                    st0.pad_side = ps0;
                    st0.pad_layer = pl0;
                    st0.split_level = 0;
                    st0.n_prev = 0;
                    st0.prev_head = 0;

                    track_fragment(&mesh, mats, &xfr, &frags[fi], opts,
                                   (opts->dyn_damage || imptosol[DAM] >= 0) ? dam_cur : NULL,
                                   amorph_thr, x_pad_min, x_pad_max, split_y,
                                   &st0, (mc_u64)opts->seed, tag,
                                   (sol >= 0) ? my_dop : NULL,
                                   want_dam ? my_dam : NULL,
                                   my_iv,
                                   &b_w_stop, &b_wy, &b_wy2, &b_w_back);
                }
            }

            /* Deterministic reduction across threads 0..n_threads-1 */
            for (t_id = 0; t_id < n_threads; t_id++) {
                const double *my_dop = tl_dop + (size_t)t_id * stride;
                const double *my_dam = tl_dam + (size_t)t_id * stride;
                const double *my_iv  = tl_iv  ? (tl_iv + (size_t)t_id * stride) : NULL;
                for (i = 0; i < mesh.n_nodes; i++) {
                    gain_dop[i] += my_dop[i];
                    gain_dam[i] += my_dam[i];
                    if (gain_iv) gain_iv[i] += my_iv[i];
                }
            }

            /* Update dynamic local damage field dam_cur between batches.
             * Quantize to 1e-7 of amorph_thr so 1e-15 OpenMP floating-point reduction
             * order differences never trigger chaotic trajectory divergence across threads. */
            if (want_dam && n_batch > 1) {
                int ds = imptosol[DAM];
                for (i = 0; i < mesh.n_nodes; i++) {
                    if (mesh.node_mat[i] == Si && mesh.node_vol_cm[i] > 0.0) {
                        double base = (ds >= 0 && nd[i]->sol[ds] > 0.0) ? nd[i]->sol[ds] : 0.0;
                        double raw = base + eff * (gain_dam[i] / mesh.node_vol_cm[i]);
                        double q = floor((raw / amorph_thr) * 1.0e7 + 0.5) * 1.0e-7;
                        dam_cur[i] = q * amorph_thr;
                    }
                }
            }

            tot_w_stop   += b_w_stop;
            tot_wy       += b_wy;
            tot_wy2      += b_wy2;
            tot_w_back   += b_w_back;
            tot_w_launch += b_w_launch;
        }

        free(tl_dop);
        free(tl_dam);
        free(tl_iv);
    }

    /* Store dopant concentration into SUPREM solution array */
    if (sol >= 0) {
        for (i = 0; i < mesh.n_nodes; i++) {
            if (mesh.node_vol_cm[i] > 0.0) {
                nd[i]->sol[sol] += gain_dop[i] / mesh.node_vol_cm[i];
            }
        }
    }

    /* Store MC damage into DAM (silicon only) */
    {
        int n_am = 0;
        if (want_dam) {
            int ds;
            if (imptosol[DAM] == -1) add_impurity(DAM, 0.0, -1);
            ds = imptosol[DAM];
            for (i = 0; i < mesh.n_nodes; i++) {
                if (mesh.node_mat[i] == Si) {
                    if (mesh.node_vol_cm[i] > 0.0)
                        nd[i]->sol[ds] += eff * (gain_dam[i] / mesh.node_vol_cm[i]);
                    if (nd[i]->sol[ds] >= amorph_thr) n_am++;
                } else {
                    nd[i]->sol[ds] = 0.0;
                }
            }
        }
        /* Store raw Frenkel-pair vacancies/interstitials if `damage` card flag was set */
        if (gain_iv && isol >= 0 && vsol >= 0) {
            for (i = 0; i < mesh.n_nodes; i++) {
                if (mesh.node_vol_cm[i] > 0.0 &&
                    (mesh.node_mat[i] == Si || mesh.node_mat[i] == Poly || mesh.node_mat[i] == GaAs)) {
                    double civ = gain_iv[i] / mesh.node_vol_cm[i];
                    nd[i]->sol[isol] += civ;
                    nd[i]->sol[vsol] += civ;
                }
            }
        }

        /* Diagnostic summary */
        {
            double rp_um = (tot_w_stop > 0.0) ? ((tot_wy / tot_w_stop) / MC_A_PER_UM) : 0.0;
            double var_um2 = (tot_w_stop > 0.0)
                           ? ((tot_wy2 / tot_w_stop) / (MC_A_PER_UM * MC_A_PER_UM) - rp_um * rp_um)
                           : 0.0;
            double drp_um = (var_um2 > 0.0) ? sqrt(var_um2) : 0.0;
            double bsc_pct = (tot_w_launch > 0.0) ? (100.0 * tot_w_back / tot_w_launch) : 0.0;
            const char *orient_s = (sub_ornt == Or110) ? "110" : (sub_ornt == Or111) ? "111" : "100";
            printf("Monte Carlo BCA implant (%s Si<%s>, %d ions, %d batch%s, %d thread%s): "
                   "tilt %g deg, rot %g deg; Rp=%.4g um, dRp=%.4g um, backscattered=%.2f%%",
                   opts->amorphous ? "amorphous" : "crystalline",
                   orient_s, opts->n_ions, n_batch, n_batch == 1 ? "" : "es",
                   n_threads, n_threads == 1 ? "" : "s",
                   opts->tilt_deg, opts->rot_deg, rp_um, drp_um, bsc_pct);
            if (want_dam) {
                printf("; %d Si nodes amorphous (amorph.thr %.3g cm-3)", n_am, amorph_thr);
            }
            printf("\n");
        }
    }

    free(gain_dop);
    free(gain_dam);
    free(gain_iv);
    free(dam_cur);
    mc_mesh_free(&mesh);
    return 0;
}
