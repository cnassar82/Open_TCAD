/*
 * mc_mesh.c - Read-only 1D/2D mesh snapshot, ray-walking geometry engine,
 * side-pad boundary extension, vacuum flight/re-entry, and unbiased
 * Voronoi/obtuse control-volume tallying for SUPREM-IV Monte Carlo implants.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "material.h"
#include "implant.h"
#include "mc_impl.h"

/* ========================================================================
 * Voronoi / Obtuse Control-Volume Polygons (exact match to imp_cell.c)
 * ======================================================================== */

static void build_cell_polygons(double p[3][2], const float *area_cm2,
                                double poly[3][5][2], int n[3])
{
    int i, j, k, q, obtuse = -1;
    double s, area[3], dot[3], mid[3][2], ctr[2];

    for (i = 0; i < 3; i++) area[i] = (double)area_cm2[i] * MC_A_PER_CM * MC_A_PER_CM;

    s = 0.5 * fabs((p[1][0] - p[0][0]) * (p[2][1] - p[0][1])
                 - (p[1][1] - p[0][1]) * (p[2][0] - p[0][0]));
    for (i = 0; i < 3; i++) {
        j = (i + 1) % 3; k = (i + 2) % 3;
        dot[i] = (p[j][0] - p[i][0]) * (p[k][0] - p[i][0])
               + (p[j][1] - p[i][1]) * (p[k][1] - p[i][1]);
        if (dot[i] < 0.0) obtuse = i;
        for (q = 0; q < 2; q++) mid[i][q] = 0.5 * (p[j][q] + p[k][q]);
    }
    for (q = 0; q < 2; q++) ctr[q] = (p[0][q] + p[1][q] + p[2][q]) / 3.0;

    if (s <= 0.0 ||
        (fabs(area[0] - s / 3.0) < 1e-5 * s &&
         fabs(area[1] - s / 3.0) < 1e-5 * s &&
         fabs(area[2] - s / 3.0) < 1e-5 * s)) {
        obtuse = -1;
    } else if (obtuse < 0) {
        double w[3], t = 0.0;
        for (i = 0; i < 3; i++) {
            j = (i + 1) % 3; k = (i + 2) % 3;
            w[i] = dot[i] * ((p[j][0] - p[k][0]) * (p[j][0] - p[k][0])
                           + (p[j][1] - p[k][1]) * (p[j][1] - p[k][1]));
            t += w[i];
        }
        if (t > 0.0) {
            for (q = 0; q < 2; q++)
                ctr[q] = (w[0] * p[0][q] + w[1] * p[1][q] + w[2] * p[2][q]) / t;
        }
    }

    if (obtuse < 0) {
        for (i = 0; i < 3; i++) {
            j = (i + 1) % 3; k = (i + 2) % 3;
            for (q = 0; q < 2; q++) {
                poly[i][0][q] = p[i][q];
                poly[i][1][q] = mid[k][q];
                poly[i][2][q] = ctr[q];
                poly[i][3][q] = mid[j][q];
            }
            n[i] = 4;
        }
        return;
    }

    i = obtuse; j = (i + 1) % 3; k = (i + 2) % 3;
    {
        double tj = fmin(1.0, fmax(0.0, 2.0 * area[j] / s));
        double tk = fmin(1.0, fmax(0.0, 2.0 * area[k] / s));
        double fj, fk;
        if (tj + tk > 1.0) { double t = tj + tk; tj /= t; tk /= t; }
        for (q = 0; q < 2; q++) {
            fj = p[j][q] + tj * (p[k][q] - p[j][q]);
            fk = p[k][q] + tk * (p[j][q] - p[k][q]);
            poly[j][0][q] = p[j][q]; poly[j][1][q] = fj;        poly[j][2][q] = mid[k][q];
            poly[k][0][q] = p[k][q]; poly[k][1][q] = mid[j][q]; poly[k][2][q] = fk;
            poly[i][0][q] = p[i][q]; poly[i][1][q] = mid[k][q]; poly[i][2][q] = fj;
            poly[i][3][q] = fk;      poly[i][4][q] = mid[j][q];
        }
        n[j] = n[k] = 3;
        n[i] = 5;
    }
}

/* Point-in-convex-polygon test (handles either CW or CCW polygon winding) */
static int point_in_convex_poly(const double poly[5][2], int n, double x, double y)
{
    int i, pos = 0, neg = 0;
    for (i = 0; i < n; i++) {
        int j = (i + 1) % n;
        double c = (poly[j][0] - poly[i][0]) * (y - poly[i][1])
                 - (poly[j][1] - poly[i][1]) * (x - poly[i][0]);
        if (c > 1.0e-9) pos++;
        else if (c < -1.0e-9) neg++;
        if (pos && neg) return 0;
    }
    return 1;
}

static int point_in_tri(const struct mc_tri *t, double x, double y, double tol)
{
    int k;
    for (k = 0; k < 3; k++) {
        int a = (k + 1) % 3;
        double d = (x - t->vx[a]) * t->enx[k] + (y - t->vy[a]) * t->eny[k];
        if (d > tol) return 0;
    }
    return 1;
}

/* ========================================================================
 * Spatial Grid & Pad Construction
 * ======================================================================== */

static int locate_tri_2d(const struct mc_mesh *m, double x, double y)
{
    const struct mc_grid *g = &m->grid;
    int ix, iy, cell, idx, t;
    double best_d = 1.0e30;
    int best_t = -1;

    if (x < g->xmin - 1.0 || x > g->xmax + 1.0 || y < g->ymin - 1.0 || y > g->ymax + 1.0)
        return -1;

    ix = (int)((x - g->xmin) / g->dx);
    iy = (int)((y - g->ymin) / g->dy);
    if (ix < 0) ix = 0;
    if (ix >= g->nx) ix = g->nx - 1;
    if (iy < 0) iy = 0;
    if (iy >= g->ny) iy = g->ny - 1;
    cell = iy * g->nx + ix;

    for (idx = g->tri_head[cell]; idx < g->tri_head[cell + 1]; idx++) {
        t = g->tri_idx[idx];
        if (point_in_tri(&m->tris[t], x, y, 1.0e-5)) return t;
    }
    /* Tiny tolerance fallback for points right on a vertex/edge */
    for (idx = g->tri_head[cell]; idx < g->tri_head[cell + 1]; idx++) {
        int k;
        double max_out = -1.0e30;
        t = g->tri_idx[idx];
        for (k = 0; k < 3; k++) {
            int a = (k + 1) % 3;
            double d = (x - m->tris[t].vx[a]) * m->tris[t].enx[k]
                     + (y - m->tris[t].vy[a]) * m->tris[t].eny[k];
            if (d > max_out) max_out = d;
        }
        if (max_out < best_d && max_out < 1.0) {
            best_d = max_out;
            best_t = t;
        }
    }
    return best_t;
}

/* Extract a 1D vertical material stack along x = x_probe by intersecting all mesh triangles */
static void extract_vertical_pad(const struct mc_mesh *m, double x_probe, struct mc_pad *pad)
{
    struct pad_span { int mat; double y0, y1; } *spans;
    int ns = 0, t, i, j;

    pad->n = 0;
    /* one span per triangle at most: a fine mesh has far more than a fixed buffer holds */
    spans = (struct pad_span *) malloc((size_t) (m->n_tris > 0 ? m->n_tris : 1) * sizeof(*spans));
    if (!spans) return;
    for (t = 0; t < m->n_tris; t++) {
        const struct mc_tri *tr = &m->tris[t];
        double ys[3];
        int ny = 0, k;
        double xmin_t = fmin(tr->vx[0], fmin(tr->vx[1], tr->vx[2]));
        double xmax_t = fmax(tr->vx[0], fmax(tr->vx[1], tr->vx[2]));
        if (x_probe < xmin_t || x_probe > xmax_t) continue;

        for (k = 0; k < 3; k++) {
            int a = k, b = (k + 1) % 3;
            double xa = tr->vx[a], xb = tr->vx[b];
            double ya = tr->vy[a], yb = tr->vy[b];
            if ((xa <= x_probe && xb > x_probe) || (xb <= x_probe && xa > x_probe)) {
                double frac = (x_probe - xa) / (xb - xa);
                ys[ny++] = ya + frac * (yb - ya);
            }
        }
        if (ny == 2 && fabs(ys[1] - ys[0]) > 1.0e-4) {
            spans[ns].mat = tr->mat;
            spans[ns].y0 = fmin(ys[0], ys[1]);
            spans[ns].y1 = fmax(ys[0], ys[1]);
            ns++;
        }
    }

    /* Sort spans by y0 */
    for (i = 1; i < ns; i++) {
        for (j = i; j > 0 && spans[j].y0 < spans[j - 1].y0; j--) {
            int tm = spans[j].mat; double t0 = spans[j].y0, t1 = spans[j].y1;
            spans[j].mat = spans[j - 1].mat; spans[j].y0 = spans[j - 1].y0; spans[j].y1 = spans[j - 1].y1;
            spans[j - 1].mat = tm; spans[j - 1].y0 = t0; spans[j - 1].y1 = t1;
        }
    }

    /* Merge adjacent spans of the same material */
    for (i = 0; i < ns; i++) {
        if (pad->n > 0 && pad->layers[pad->n - 1].mat == spans[i].mat &&
            spans[i].y0 - pad->layers[pad->n - 1].y_bot < 1.0) {
            if (spans[i].y1 > pad->layers[pad->n - 1].y_bot)
                pad->layers[pad->n - 1].y_bot = spans[i].y1;
            continue;
        }
        if (pad->n >= SURF_MAXL) break;
        pad->layers[pad->n].mat = spans[i].mat;
        pad->layers[pad->n].seg_id = -1;
        pad->layers[pad->n].y_top = spans[i].y0;
        pad->layers[pad->n].y_bot = spans[i].y1;
        pad->n++;
    }
    free(spans);
}

/* Build read-only mesh snapshot from SUPREM-IV globals */
int mc_mesh_build(struct mc_mesh *m)
{
    int i, t, k;
    memset(m, 0, sizeof(*m));
    m->is_1d = (mode == ONED) ? 1 : 0;
    m->n_nodes = nn;
    m->n_tris = ne;

    m->node_vol_cm = (double *)calloc(nn + 1, sizeof(double));
    m->node_mat = (int *)malloc(sizeof(int) * (nn + 1));
    if (!m->node_vol_cm || !m->node_mat) return -1;

    for (i = 0; i < nn; i++) m->node_mat[i] = nd[i]->mater;
    for (t = 0; t < ne; t++) {
        int nv = num_vert(t);
        for (k = 0; k < nv; k++) m->node_vol_cm[tri[t]->nd[k]] += (double)tri[t]->earea[k];
    }

    if (m->is_1d) {
        /* 1D mode: each element is a depth segment along cord[0] (in cm) */
        m->n_segs = ne;
        m->seg_y0 = (double *)malloc(sizeof(double) * (ne + 1));
        m->seg_y1 = (double *)malloc(sizeof(double) * (ne + 1));
        m->seg_nd0 = (int *)malloc(sizeof(int) * (ne + 1));
        m->seg_nd1 = (int *)malloc(sizeof(int) * (ne + 1));
        m->seg_mat = (int *)malloc(sizeof(int) * (ne + 1));
        if (!m->seg_y0 || !m->seg_y1 || !m->seg_nd0 || !m->seg_nd1 || !m->seg_mat) return -1;

        for (t = 0; t < ne; t++) {
            int n0 = tri[t]->nd[0], n1 = tri[t]->nd[1];
            double y0 = (double)pt[pt_nd(n0)]->cord[0] * MC_A_PER_CM;
            double y1 = (double)pt[pt_nd(n1)]->cord[0] * MC_A_PER_CM;
            if (y0 <= y1) {
                m->seg_y0[t] = y0; m->seg_y1[t] = y1;
                m->seg_nd0[t] = n0; m->seg_nd1[t] = n1;
            } else {
                m->seg_y0[t] = y1; m->seg_y1[t] = y0;
                m->seg_nd0[t] = n1; m->seg_nd1[t] = n0;
            }
            m->seg_mat[t] = mat_reg(reg_tri(t));
        }
        /* Insertion sort segments ascending in depth */
        for (i = 1; i < m->n_segs; i++) {
            int j;
            for (j = i; j > 0 && m->seg_y0[j] < m->seg_y0[j - 1]; j--) {
                double ty0 = m->seg_y0[j], ty1 = m->seg_y1[j];
                int tn0 = m->seg_nd0[j], tn1 = m->seg_nd1[j], tm = m->seg_mat[j];
                m->seg_y0[j] = m->seg_y0[j - 1]; m->seg_y1[j] = m->seg_y1[j - 1];
                m->seg_nd0[j] = m->seg_nd0[j - 1]; m->seg_nd1[j] = m->seg_nd1[j - 1];
                m->seg_mat[j] = m->seg_mat[j - 1];
                m->seg_y0[j - 1] = ty0; m->seg_y1[j - 1] = ty1;
                m->seg_nd0[j - 1] = tn0; m->seg_nd1[j - 1] = tn1;
                m->seg_mat[j - 1] = tm;
            }
        }
        m->ymin = (m->n_segs > 0) ? m->seg_y0[0] : 0.0;
        m->ymax = (m->n_segs > 0) ? m->seg_y1[m->n_segs - 1] : 0.0;
        return 0;
    }

    /* 2D mode */
    m->tris = (struct mc_tri *)calloc(ne + 1, sizeof(struct mc_tri));
    if (!m->tris) return -1;

    m->xmin = 1.0e30; m->xmax = -1.0e30;
    m->ymin = 1.0e30; m->ymax = -1.0e30;
    m->n_exp = 0;

    for (t = 0; t < ne; t++) {
        struct mc_tri *tr = &m->tris[t];
        double p[3][2];
        tr->mat = mat_reg(reg_tri(t));
        for (k = 0; k < 3; k++) {
            float *c = pt[pt_nd(tri[t]->nd[k])]->cord;
            tr->nd[k] = tri[t]->nd[k];
            tr->nb[k] = tri[t]->nb[k];
            tr->vx[k] = (double)c[0] * MC_A_PER_CM;
            tr->vy[k] = (double)c[1] * MC_A_PER_CM;
            p[k][0] = tr->vx[k];
            p[k][1] = tr->vy[k];
            if (tr->vx[k] < m->xmin) m->xmin = tr->vx[k];
            if (tr->vx[k] > m->xmax) m->xmax = tr->vx[k];
            if (tr->vy[k] < m->ymin) m->ymin = tr->vy[k];
            if (tr->vy[k] > m->ymax) m->ymax = tr->vy[k];
            if (tr->nb[k] == EXPOSED) m->n_exp++;
        }
        tr->area_A2 = 0.5 * fabs((tr->vx[1] - tr->vx[0]) * (tr->vy[2] - tr->vy[0])
                               - (tr->vy[1] - tr->vy[0]) * (tr->vx[2] - tr->vx[0]));

        /* Outward unit normals for edges k=0..2 (opposite vertex k, connecting a=(k+1)%3 to b=(k+2)%3) */
        for (k = 0; k < 3; k++) {
            int a = (k + 1) % 3, b = (k + 2) % 3;
            double ex = tr->vx[b] - tr->vx[a];
            double ey = tr->vy[b] - tr->vy[a];
            double len = sqrt(ex * ex + ey * ey);
            double nx = (len > 0.0) ? (ey / len) : 0.0;
            double ny = (len > 0.0) ? (-ex / len) : 0.0;
            /* Ensure normal points outward (same side as edge minus opposite vertex k) */
            if ((tr->vx[a] - tr->vx[k]) * nx + (tr->vy[a] - tr->vy[k]) * ny < 0.0) {
                nx = -nx; ny = -ny;
            }
            tr->enx[k] = nx;
            tr->eny[k] = ny;
        }
        build_cell_polygons(p, tri[t]->earea, tr->poly, tr->poly_n);
    }

    /* Exposed surface segments */
    m->exp_segs = (struct mc_exp_seg *)malloc(sizeof(struct mc_exp_seg) * (m->n_exp + 1));
    if (!m->exp_segs) return -1;
    {
        int ei = 0;
        for (t = 0; t < ne; t++) {
            struct mc_tri *tr = &m->tris[t];
            for (k = 0; k < 3; k++) {
                if (tr->nb[k] == EXPOSED) {
                    int a = (k + 1) % 3, b = (k + 2) % 3;
                    m->exp_segs[ei].x0 = tr->vx[a];
                    m->exp_segs[ei].y0 = tr->vy[a];
                    m->exp_segs[ei].x1 = tr->vx[b];
                    m->exp_segs[ei].y1 = tr->vy[b];
                    m->exp_segs[ei].nx = tr->enx[k];
                    m->exp_segs[ei].ny = tr->eny[k];
                    m->exp_segs[ei].tri_id = t;
                    m->exp_segs[ei].edge_k = k;
                    ei++;
                }
            }
        }
    }

    /* Extract left and right side-pad 1D vertical layer stacks */
    {
        double w = m->xmax - m->xmin;
        double eps_x = fmin(10.0, 1.0e-4 * w); /* 1 nm or 0.01% of width inside wall */
        if (eps_x < 1.0e-3) eps_x = 1.0e-3;
        extract_vertical_pad(m, m->xmin + eps_x, &m->pad_left);
        extract_vertical_pad(m, m->xmax - eps_x, &m->pad_right);
        m->y_top_left  = (m->pad_left.n > 0)  ? m->pad_left.layers[0].y_top  : m->ymin;
        m->y_top_right = (m->pad_right.n > 0) ? m->pad_right.layers[0].y_top : m->ymin;
    }

    /* Build uniform spatial hash grid over mesh bbox */
    {
        struct mc_grid *g = &m->grid;
        int nx = 48, ny = 48, ncells, total_t = 0, total_e = 0, c, e;
        int *cnt;
        g->nx = nx; g->ny = ny;
        g->xmin = m->xmin - 1.0; g->xmax = m->xmax + 1.0;
        g->ymin = m->ymin - 1.0; g->ymax = m->ymax + 1.0;
        g->dx = (g->xmax - g->xmin) / nx;
        g->dy = (g->ymax - g->ymin) / ny;
        if (g->dx < 1.0) g->dx = 1.0;
        if (g->dy < 1.0) g->dy = 1.0;
        ncells = nx * ny;

        g->tri_head = (int *)calloc(ncells + 1, sizeof(int));
        g->exp_head = (int *)calloc(ncells + 1, sizeof(int));
        cnt = (int *)calloc(ncells, sizeof(int));
        if (!g->tri_head || !g->exp_head || !cnt) { free(cnt); return -1; }

        /* Pass 1: count triangles per cell */
        for (t = 0; t < ne; t++) {
            struct mc_tri *tr = &m->tris[t];
            int x0 = (int)((fmin(tr->vx[0], fmin(tr->vx[1], tr->vx[2])) - g->xmin) / g->dx);
            int x1 = (int)((fmax(tr->vx[0], fmax(tr->vx[1], tr->vx[2])) - g->xmin) / g->dx);
            int y0 = (int)((fmin(tr->vy[0], fmin(tr->vy[1], tr->vy[2])) - g->ymin) / g->dy);
            int y1 = (int)((fmax(tr->vy[0], fmax(tr->vy[1], tr->vy[2])) - g->ymin) / g->dy);
            int ix, iy;
            if (x0 < 0) x0 = 0;
            if (x1 >= nx) x1 = nx - 1;
            if (y0 < 0) y0 = 0;
            if (y1 >= ny) y1 = ny - 1;
            for (iy = y0; iy <= y1; iy++)
                for (ix = x0; ix <= x1; ix++)
                    cnt[iy * nx + ix]++;
        }
        for (c = 0; c < ncells; c++) {
            g->tri_head[c] = total_t;
            total_t += cnt[c];
            cnt[c] = g->tri_head[c];
        }
        g->tri_head[ncells] = total_t;
        g->tri_idx = (int *)malloc(sizeof(int) * (total_t + 1));
        if (!g->tri_idx) { free(cnt); return -1; }

        for (t = 0; t < ne; t++) {
            struct mc_tri *tr = &m->tris[t];
            int x0 = (int)((fmin(tr->vx[0], fmin(tr->vx[1], tr->vx[2])) - g->xmin) / g->dx);
            int x1 = (int)((fmax(tr->vx[0], fmax(tr->vx[1], tr->vx[2])) - g->xmin) / g->dx);
            int y0 = (int)((fmin(tr->vy[0], fmin(tr->vy[1], tr->vy[2])) - g->ymin) / g->dy);
            int y1 = (int)((fmax(tr->vy[0], fmax(tr->vy[1], tr->vy[2])) - g->ymin) / g->dy);
            int ix, iy;
            if (x0 < 0) x0 = 0;
            if (x1 >= nx) x1 = nx - 1;
            if (y0 < 0) y0 = 0;
            if (y1 >= ny) y1 = ny - 1;
            for (iy = y0; iy <= y1; iy++)
                for (ix = x0; ix <= x1; ix++)
                    g->tri_idx[cnt[iy * nx + ix]++] = t;
        }

        /* Exposed segments grid */
        memset(cnt, 0, sizeof(int) * ncells);
        for (e = 0; e < m->n_exp; e++) {
            struct mc_exp_seg *es = &m->exp_segs[e];
            int x0 = (int)((fmin(es->x0, es->x1) - g->xmin) / g->dx);
            int x1 = (int)((fmax(es->x0, es->x1) - g->xmin) / g->dx);
            int y0 = (int)((fmin(es->y0, es->y1) - g->ymin) / g->dy);
            int y1 = (int)((fmax(es->y0, es->y1) - g->ymin) / g->dy);
            int ix, iy;
            if (x0 < 0) x0 = 0;
            if (x1 >= nx) x1 = nx - 1;
            if (y0 < 0) y0 = 0;
            if (y1 >= ny) y1 = ny - 1;
            for (iy = y0; iy <= y1; iy++)
                for (ix = x0; ix <= x1; ix++)
                    cnt[iy * nx + ix]++;
        }
        for (c = 0; c < ncells; c++) {
            g->exp_head[c] = total_e;
            total_e += cnt[c];
            cnt[c] = g->exp_head[c];
        }
        g->exp_head[ncells] = total_e;
        g->exp_idx = (int *)malloc(sizeof(int) * (total_e + 1));
        if (!g->exp_idx) { free(cnt); return -1; }

        for (e = 0; e < m->n_exp; e++) {
            struct mc_exp_seg *es = &m->exp_segs[e];
            int x0 = (int)((fmin(es->x0, es->x1) - g->xmin) / g->dx);
            int x1 = (int)((fmax(es->x0, es->x1) - g->xmin) / g->dx);
            int y0 = (int)((fmin(es->y0, es->y1) - g->ymin) / g->dy);
            int y1 = (int)((fmax(es->y0, es->y1) - g->ymin) / g->dy);
            int ix, iy;
            if (x0 < 0) x0 = 0;
            if (x1 >= nx) x1 = nx - 1;
            if (y0 < 0) y0 = 0;
            if (y1 >= ny) y1 = ny - 1;
            for (iy = y0; iy <= y1; iy++)
                for (ix = x0; ix <= x1; ix++)
                    g->exp_idx[cnt[iy * nx + ix]++] = e;
        }
        free(cnt);
    }

    return 0;
}

void mc_mesh_free(struct mc_mesh *m)
{
    free(m->node_vol_cm);
    free(m->node_mat);
    free(m->seg_y0);
    free(m->seg_y1);
    free(m->seg_nd0);
    free(m->seg_nd1);
    free(m->seg_mat);
    free(m->tris);
    free(m->exp_segs);
    free(m->grid.tri_head);
    free(m->grid.tri_idx);
    free(m->grid.exp_head);
    free(m->grid.exp_idx);
    memset(m, 0, sizeof(*m));
}

/* ========================================================================
 * Ray-Surface Intersection (Launch & Vacuum Re-Entry)
 * ======================================================================== */

/* Intersect ray (ox, oy) + t * (dx, dy) (t > t_min) against all exposed segments
 * (entering from vacuum side, dx*nx + dy*ny < 0) and left/right pad top surfaces.
 * Returns 1 if hit, 0 if escapes to vacuum.
 */
static int trace_vacuum_ray(const struct mc_mesh *m, double ox, double oy,
                            double dx, double dy, double t_min,
                            double x_pad_min, double x_pad_max,
                            double *xh, double *yh, int *tri_id,
                            int *pad_side, int *pad_layer)
{
    double best_t = 1.0e30;
    int best_tri = -1, best_ps = 0, best_pl = -1;
    int e;

    /* 1. Exposed mesh segments (typically 50 - 500 segments; fast linear scan with bbox) */
    for (e = 0; e < m->n_exp; e++) {
        const struct mc_exp_seg *es = &m->exp_segs[e];
        double vn = dx * es->nx + dy * es->ny;
        double sx, sy, denom, qx, qy, t, u;
        if (vn >= -1.0e-12) continue; /* ray moving away from or parallel to solid */
        sx = es->x1 - es->x0;
        sy = es->y1 - es->y0;
        denom = dx * sy - dy * sx;
        if (fabs(denom) < 1.0e-18) continue;
        qx = es->x0 - ox;
        qy = es->y0 - oy;
        t = (qx * sy - qy * sx) / denom;
        if (t <= t_min || t >= best_t) continue;
        u = (qx * dy - qy * dx) / denom;
        if (u < -1.0e-9 || u > 1.0 + 1.0e-9) continue;
        best_t = t;
        best_tri = es->tri_id;
        best_ps = 0;
        best_pl = -1;
    }

    /* 2. Left pad top surface (x in [x_pad_min, m->xmin], y = y_top_left, downward entry dy > 0) */
    if (dy > 1.0e-12 && m->pad_left.n > 0) {
        double t = (m->y_top_left - oy) / dy;
        if (t > t_min && t < best_t) {
            double x = ox + t * dx;
            if (x >= x_pad_min && x <= m->xmin) {
                best_t = t;
                best_tri = -1;
                best_ps = -1;
                best_pl = 0;
            }
        }
    }

    /* 3. Right pad top surface (x in [m->xmax, x_pad_max], y = y_top_right, downward entry dy > 0) */
    if (dy > 1.0e-12 && m->pad_right.n > 0) {
        double t = (m->y_top_right - oy) / dy;
        if (t > t_min && t < best_t) {
            double x = ox + t * dx;
            if (x >= m->xmax && x <= x_pad_max) {
                best_t = t;
                best_tri = -1;
                best_ps = 1;
                best_pl = 0;
            }
        }
    }

    if (best_tri < 0 && best_ps == 0) return 0;

    *xh = ox + best_t * dx;
    *yh = oy + best_t * dy;
    *tri_id = best_tri;
    *pad_side = best_ps;
    *pad_layer = best_pl;
    return 1;
}

int mc_mesh_launch_2d(const struct mc_mesh *m, double x_launch,
                      double dx, double dy, double pad_w,
                      double *xe, double *ye, int *tri_id, int *pad_side, int *pad_layer)
{
    double y_launch = m->ymin - 100.0;
    /* Account for horizontal shift between y_launch and the actual surface */
    double x_pad_min = m->xmin - pad_w - fabs(dx / (dy > 1e-6 ? dy : 1e-6)) * (m->ymax - y_launch);
    double x_pad_max = m->xmax + pad_w + fabs(dx / (dy > 1e-6 ? dy : 1e-6)) * (m->ymax - y_launch);
    int hit = trace_vacuum_ray(m, x_launch, y_launch, dx, dy, 0.0,
                               x_pad_min, x_pad_max, xe, ye, tri_id, pad_side, pad_layer);
    if (!hit) return 0;
    /* Nudge slightly inside the hit element / pad layer */
    *xe += 1.0e-4 * dx;
    *ye += 1.0e-4 * dy;
    return 1;
}

/* ========================================================================
 * Distance to Element / Layer Boundary & Boundary Crossing
 * ======================================================================== */

/* Returns distance along 3D unit velocity (vx, vy, vz) to the next boundary (in A).
 * Sets *exit_edge:
 *   1D: 0 = top (y0), 1 = bottom (y1)
 *   2D mesh: 0..2 = triangle edge k
 *   2D pad : 0 = layer top, 1 = layer bottom, 2 = mesh wall, 3 = outer pad wall
 */
double mc_mesh_dist_to_boundary(const struct mc_mesh *m, const struct mc_ion_state *st,
                                int *exit_edge)
{
    if (m->is_1d) {
        int s = st->tri_id;
        *exit_edge = -1;
        if (s < 0 || s >= m->n_segs) return 0.0;
        if (st->vy > 1.0e-15) {
            *exit_edge = 1;
            return fmax(0.0, (m->seg_y1[s] - st->y) / st->vy);
        } else if (st->vy < -1.0e-15) {
            *exit_edge = 0;
            return fmax(0.0, (m->seg_y0[s] - st->y) / st->vy);
        }
        return 1.0e20;
    }

    if (st->pad_side != 0) {
        const struct mc_pad *pad = (st->pad_side < 0) ? &m->pad_left : &m->pad_right;
        const struct mc_layer *lay = &pad->layers[st->pad_layer];
        double best = 1.0e20;
        *exit_edge = -1;
        if (st->vy < -1.0e-15) {
            double d = fmax(0.0, (lay->y_top - st->y) / st->vy);
            if (d < best) { best = d; *exit_edge = 0; }
        } else if (st->vy > 1.0e-15) {
            double d = fmax(0.0, (lay->y_bot - st->y) / st->vy);
            if (d < best) { best = d; *exit_edge = 1; }
        }
        if (st->pad_side < 0 && st->vx > 1.0e-15) {
            double d = fmax(0.0, (m->xmin - st->x) / st->vx);
            if (d < best) { best = d; *exit_edge = 2; }
        } else if (st->pad_side > 0 && st->vx < -1.0e-15) {
            double d = fmax(0.0, (m->xmax - st->x) / st->vx);
            if (d < best) { best = d; *exit_edge = 2; }
        }
        return best;
    }

    /* 2D triangle */
    {
        const struct mc_tri *tr = &m->tris[st->tri_id];
        double best = 1.0e20;
        int k;
        *exit_edge = -1;
        for (k = 0; k < 3; k++) {
            double vn = st->vx * tr->enx[k] + st->vy * tr->eny[k];
            if (vn > 1.0e-15) {
                int a = (k + 1) % 3;
                double h = (tr->vx[a] - st->x) * tr->enx[k] + (tr->vy[a] - st->y) * tr->eny[k];
                double d = (h > 0.0) ? (h / vn) : 0.0;
                if (d < best) {
                    best = d;
                    *exit_edge = k;
                }
            }
        }
        return best;
    }
}

static int find_pad_layer(const struct mc_pad *pad, double y)
{
    int i;
    for (i = 0; i < pad->n; i++) {
        if (y >= pad->layers[i].y_top - 1.0e-2 && y <= pad->layers[i].y_bot + 1.0e-2)
            return i;
    }
    return -1;
}

/* Cross the boundary at exit_edge.
 * Returns:
 *   1 = still alive inside solid (tri_id / pad updated)
 *  -1 = escaped / backscattered out exposed surface
 *   0 = exited wafer backside or outer pad cutoff
 */
int mc_mesh_cross_boundary(const struct mc_mesh *m, struct mc_ion_state *st,
                           int exit_edge, double x_pad_min, double x_pad_max)
{
    double eps = 1.0e-3; /* 0.001 A nudge across boundary */

    if (exit_edge < 0) return 0;

    if (m->is_1d) {
        int old_mat = m->seg_mat[st->tri_id];
        if (exit_edge == 0) {
            if (st->tri_id <= 0) return -1; /* backscattered out top surface */
            st->tri_id--;
            st->y = m->seg_y1[st->tri_id] - eps;
        } else {
            if (st->tri_id >= m->n_segs - 1) return 0; /* exited backside */
            st->tri_id++;
            st->y = m->seg_y0[st->tri_id] + eps;
        }
        if (m->seg_mat[st->tri_id] != old_mat) mc_xtal_reset_prev(st);
        return 1;
    }

    if (st->pad_side != 0) {
        const struct mc_pad *pad = (st->pad_side < 0) ? &m->pad_left : &m->pad_right;
        int old_mat = pad->layers[st->pad_layer].mat;
        if (st->x < x_pad_min || st->x > x_pad_max) return 0;

        if (exit_edge == 0) {
            /* Moving up across layer top */
            if (st->pad_layer <= 0) {
                /* Exited pad top into vacuum: check if vacuum ray hits mesh (e.g. gate sidewall) */
                double xh, yh;
                int nt, nps, npl;
                if (trace_vacuum_ray(m, st->x, st->y, st->vx, st->vy, 1.0e-3,
                                     x_pad_min, x_pad_max, &xh, &yh, &nt, &nps, &npl)) {
                    double d_vac = hypot(xh - st->x, yh - st->y);
                    st->x = xh + eps * st->vx;
                    st->y = yh + eps * st->vy;
                    st->z += d_vac * st->vz;
                    st->tri_id = nt;
                    st->pad_side = nps;
                    st->pad_layer = npl;
                    mc_xtal_reset_prev(st);
                    return 1;
                }
                return 0;
            }
            st->pad_layer--;
            st->y = pad->layers[st->pad_layer].y_bot - eps;
            if (pad->layers[st->pad_layer].mat != old_mat) mc_xtal_reset_prev(st);
            return 1;
        } else if (exit_edge == 1) {
            /* Moving down across layer bottom */
            if (st->pad_layer >= pad->n - 1) return 0; /* exited backside */
            st->pad_layer++;
            st->y = pad->layers[st->pad_layer].y_top + eps;
            if (pad->layers[st->pad_layer].mat != old_mat) mc_xtal_reset_prev(st);
            return 1;
        } else if (exit_edge == 2) {
            /* Re-entering 2D mesh across x_min or x_max */
            double nx = (st->pad_side < 0) ? (m->xmin + 1.0e-2) : (m->xmax - 1.0e-2);
            int nt = locate_tri_2d(m, nx, st->y);
            if (nt < 0) return 0;
            st->x = nx;
            st->tri_id = nt;
            st->pad_side = 0;
            st->pad_layer = -1;
            if (m->tris[nt].mat != old_mat) mc_xtal_reset_prev(st);
            return 1;
        }
        return 0;
    }

    /* 2D mesh triangle crossing */
    {
        const struct mc_tri *tr = &m->tris[st->tri_id];
        int nb = tr->nb[exit_edge];
        int old_mat = tr->mat;

        if (nb >= 0) {
            /* Interior neighbor triangle */
            st->x += eps * st->vx;
            st->y += eps * st->vy;
            st->z += eps * st->vz;
            st->tri_id = nb;
            if (m->tris[nb].mat != old_mat) mc_xtal_reset_prev(st);
            return 1;
        } else if (nb == BACKEDG) {
            return 0; /* exited wafer bottom */
        } else if (nb == EXPOSED) {
            /* Exited exposed surface into vacuum: trace straight line for re-entry */
            double xh, yh;
            int nt, nps, npl;
            if (trace_vacuum_ray(m, st->x, st->y, st->vx, st->vy, 1.0e-2,
                                 x_pad_min, x_pad_max, &xh, &yh, &nt, &nps, &npl)) {
                double d_vac = hypot(xh - st->x, yh - st->y);
                st->x = xh + eps * st->vx;
                st->y = yh + eps * st->vy;
                st->z += d_vac * st->vz;
                st->tri_id = nt;
                st->pad_side = nps;
                st->pad_layer = npl;
                mc_xtal_reset_prev(st);
                return 1;
            }
            return -1; /* backscattered / escaped from exposed surface */
        } else {
            /* Reflecting side wall (BC_OFFSET): enter left or right side pad */
            double mid_x = 0.5 * (m->xmin + m->xmax);
            int ps = (st->x <= mid_x) ? -1 : 1;
            const struct mc_pad *pad = (ps < 0) ? &m->pad_left : &m->pad_right;
            int pl = find_pad_layer(pad, st->y);
            if (pl < 0) return 0;
            st->x = (ps < 0) ? (m->xmin - 1.0e-2) : (m->xmax + 1.0e-2);
            st->tri_id = -1;
            st->pad_side = ps;
            st->pad_layer = pl;
            if (pad->layers[pl].mat != old_mat) mc_xtal_reset_prev(st);
            return 1;
        }
    }
}

/* ========================================================================
 * Local Damage Query & Unbiased Control-Volume Tallying
 * ======================================================================== */

double mc_mesh_local_damage(const struct mc_mesh *m, const struct mc_ion_state *st,
                            const double *dam_node)
{
    if (!dam_node) return 0.0;
    if (m->is_1d) {
        int s = st->tri_id;
        double y0, y1, f;
        if (s < 0 || s >= m->n_segs) return 0.0;
        y0 = m->seg_y0[s]; y1 = m->seg_y1[s];
        f = (y1 > y0) ? ((st->y - y0) / (y1 - y0)) : 0.5;
        if (f < 0.0) f = 0.0;
        if (f > 1.0) f = 1.0;
        return (1.0 - f) * dam_node[m->seg_nd0[s]] + f * dam_node[m->seg_nd1[s]];
    }
    if (st->pad_side != 0) {
        /* Side pad: sample damage from nearest boundary triangle at same depth */
        double bx = (st->pad_side < 0) ? (m->xmin + 1.0) : (m->xmax - 1.0);
        int t = locate_tri_2d(m, bx, st->y);
        if (t < 0) return 0.0;
        return (dam_node[m->tris[t].nd[0]] + dam_node[m->tris[t].nd[1]] + dam_node[m->tris[t].nd[2]]) / 3.0;
    }
    if (st->tri_id >= 0 && st->tri_id < m->n_tris) {
        const struct mc_tri *tr = &m->tris[st->tri_id];
        /* Barycentric interpolation of nodal damage */
        double x0 = tr->vx[0], y0 = tr->vy[0];
        double x1 = tr->vx[1], y1 = tr->vy[1];
        double x2 = tr->vx[2], y2 = tr->vy[2];
        double det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2);
        if (fabs(det) > 1.0e-18) {
            double l0 = ((y1 - y2) * (st->x - x2) + (x2 - x1) * (st->y - y2)) / det;
            double l1 = ((y2 - y0) * (st->x - x2) + (x0 - x2) * (st->y - y2)) / det;
            double l2 = 1.0 - l0 - l1;
            if (l0 < 0.0) l0 = 0.0;
            if (l1 < 0.0) l1 = 0.0;
            if (l2 < 0.0) l2 = 0.0;
            return l0 * dam_node[tr->nd[0]] + l1 * dam_node[tr->nd[1]] + l2 * dam_node[tr->nd[2]];
        }
        return (dam_node[tr->nd[0]] + dam_node[tr->nd[1]] + dam_node[tr->nd[2]]) / 3.0;
    }
    return 0.0;
}

void mc_mesh_tally_point(const struct mc_mesh *m, int tri_id, double x, double y,
                         double weight, double *gain)
{
    if (tri_id < 0 || weight == 0.0) return;

    if (m->is_1d) {
        double mid;
        if (tri_id >= m->n_segs) return;
        mid = 0.5 * (m->seg_y0[tri_id] + m->seg_y1[tri_id]);
        if (y <= mid) gain[m->seg_nd0[tri_id]] += weight;
        else          gain[m->seg_nd1[tri_id]] += weight;
        return;
    }

    if (tri_id >= m->n_tris) return;
    {
        const struct mc_tri *tr = &m->tris[tri_id];
        int j, best = 0;
        double best_d2 = 1.0e30;

        /* Exact Voronoi / obtuse control-volume ownership */
        for (j = 0; j < 3; j++) {
            if (point_in_convex_poly(tr->poly[j], tr->poly_n[j], x, y)) {
                gain[tr->nd[j]] += weight;
                return;
            }
        }
        /* Fallback for point lying strictly on an interior polygon seam: nearest vertex */
        for (j = 0; j < 3; j++) {
            double dx = x - tr->vx[j], dy = y - tr->vy[j];
            double d2 = dx * dx + dy * dy;
            if (d2 < best_d2) { best_d2 = d2; best = j; }
        }
        gain[tr->nd[best]] += weight;
    }
}
