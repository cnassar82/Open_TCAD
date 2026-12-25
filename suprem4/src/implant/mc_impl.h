/*
 * mc_impl.h - internal structures and interfaces for the SUPREM-IV
 * Binary Collision Approximation (BCA) Monte Carlo ion implant engine.
 *
 * Units inside the MC engine:
 *   length   : Angstrom (1 cm = 1e8 A, 1 um = 1e4 A)
 *   energy   : eV       (1 keV = 1e3 eV)
 *   mass     : amu
 *   density  : atoms / A^3  (1e24 atoms/cm^3 = 1 atom/A^3)
 */
#ifndef SUPREM_MC_IMPL_H
#define SUPREM_MC_IMPL_H

#include <stddef.h>
/* Callers must include constant.h, material.h, and implant.h before mc_impl.h
 * (legacy SUPREM-IV headers do not carry include guards). */

#define MC_A_PER_CM      1.0e8
#define MC_A_PER_UM      1.0e4
#define MC_E2_4PIEPS0    14.399645  /* e^2 / (4 pi eps0) in eV * A */
#define MC_BOHR_A        0.52917721 /* Bohr radius in A */
#define MC_E0_BOHR_EV    24975.0    /* proton energy (eV) at Bohr velocity v0 */
#define MC_SI_A0         5.431      /* silicon diamond-cubic lattice constant (A) */
#define MC_SI_ED_EV      15.0       /* silicon displacement energy (eV) */
#define MC_SI_DEBYE_K    543.0      /* silicon Debye-Waller temperature for channeling (Gemmell 1974) */
#define MC_SI_DENSITY    0.0499403  /* 8 / (5.431^3) atoms/A^3 = 4.994e22 cm^-3 */
#define MC_E_STOP_EV     15.0       /* trajectory stopping energy cutoff (eV) */
#define MC_MAX_COMP      4          /* max distinct element species in a material */
#define MC_MAX_PREV      8          /* recently collided crystal sites excluded */
#define MC_MAX_SIMUL     6          /* max simultaneous crystal collision partners */

typedef unsigned long long mc_u64;

/* Deterministic xoshiro256** PRNG (thread-local / per-ion) */
struct mc_rng {
    mc_u64 s[4];
};

/* Ion / target element nuclear and stopping properties */
struct mc_elem {
    int Z;
    double M;           /* atomic mass (amu) */
    double Ed;          /* displacement energy (eV) */
    double I_ex;        /* mean excitation energy (eV) for Bethe-Bloch */
    double zbl_a[8];    /* ZBL 1985 proton stopping coefficients A1..A8 (eV * 1e-15 cm^2) */
    double v_fermi;     /* target Fermi velocity / v0 */
};

/* Target material description */
struct mc_mat {
    int sup_mat;                /* SUPREM material code (Si, SiO2, ...) */
    int n_comp;                 /* number of elemental constituents */
    int elem_Z[MC_MAX_COMP];    /* atomic numbers */
    double elem_M[MC_MAX_COMP]; /* atomic masses (amu) */
    double elem_f[MC_MAX_COMP]; /* atomic fractions (sum = 1) */
    double elem_Ed[MC_MAX_COMP];/* displacement energies (eV) */
    double N_atom;              /* total atomic density (atoms / A^3) */
    double lambda;              /* mean atomic spacing N^(-1/3) (A) */
    double p_max_am;            /* max amorphous impact parameter (pi*N*lambda)^(-1/2) (A) */
    int is_si_crystal;          /* 1 if single-crystal Si (subject to amorphous flag) */
};

/* Crystalline electronic stopping parameters for a given ion in Si */
struct mc_xtal_el {
    double x_loc;       /* local (impact-parameter-dependent) fraction in [0, 1] */
    double c_or;        /* Oen-Robinson exponential decay coeff (in units of 1/a_U) */
    double se_scale;    /* fine Z_1 electronic stopping scale vs SRIM-2013 */
};

/* Crystal orientation transform between simulation (x, y, z) and Si cubic axes */
struct mc_xtal_frame {
    /* R_s2c[i][j]: crystal component i of simulation unit vector j */
    double R_s2c[3][3];
    /* R_c2s[i][j]: simulation component i of crystal unit vector j (transpose) */
    double R_c2s[3][3];
    double u1_A;        /* 1D RMS Debye thermal vibration amplitude (A) */
};

/* Recently collided crystal lattice site (cell indices + basis atom 0..7) */
struct mc_site_key {
    int ix, iy, iz;
    int basis;
};

/* Ion trajectory state */
struct mc_ion_state {
    /* position in simulation frame (A); z tracked in 3D */
    double x, y, z;
    /* unit velocity vector in simulation frame */
    double vx, vy, vz;
    /* crystal origin offset (A) in crystal frame so flat surfaces sample full cell */
    double xtal_off[3];
    /* kinetic energy (eV), statistical weight, and remaining amorphous free-flight (A) */
    double E;
    double weight;
    double rem_flight;
    /* current mesh element (-1 if in pad or vacuum), pad side (-1=left, +1=right, 0=mesh) */
    int tri_id;
    int pad_side;
    int pad_layer;
    /* depth-splitting state */
    int split_level;
    /* recently collided crystal sites (ring buffer) */
    struct mc_site_key prev[MC_MAX_PREV];
    int n_prev;
    int prev_head;
};

/* 1D vertical layer stack for a side pad (or 1D wafer) */
struct mc_layer {
    int mat;
    int seg_id;         /* 1D element index (for mode == ONED) or -1 */
    double y_top;       /* A */
    double y_bot;       /* A */
};

struct mc_pad {
    int n;
    struct mc_layer layers[SURF_MAXL];
};

/* Precomputed 2D triangle for fast ray-walking and control-volume tallying */
struct mc_tri {
    double vx[3], vy[3];    /* vertex coordinates (A) */
    int nd[3];              /* SUPREM node indices */
    int nb[3];              /* neighbor triangle index or EXPOSED / BACKEDG / BC_OFFSET */
    int mat;                /* SUPREM material code */
    /* outward unit normals for edges k=0..2 (edge k connects (k+1)%3 -> (k+2)%3) */
    double enx[3], eny[3];
    double area_A2;         /* triangle area (A^2) */
    /* Voronoi/obtuse control-volume polygons (exact match to imp_cell.c) */
    double poly[3][5][2];
    int poly_n[3];
};

/* Exposed surface segment for vacuum ray intersection and beam launch */
struct mc_exp_seg {
    double x0, y0, x1, y1;  /* endpoints (A) */
    double nx, ny;          /* outward normal pointing into vacuum */
    int tri_id;             /* owning triangle */
    int edge_k;             /* edge index 0..2 */
};

/* Uniform spatial grid over the 2D mesh bounding box */
struct mc_grid {
    int nx, ny;
    double xmin, ymin, xmax, ymax;
    double dx, dy;
    int *tri_head;          /* [nx*ny + 1] CSR offsets into tri_idx */
    int *tri_idx;
    int *exp_head;          /* [nx*ny + 1] CSR offsets into exp_idx */
    int *exp_idx;
};

/* Complete read-only mesh snapshot for MC transport */
struct mc_mesh {
    int is_1d;
    int n_nodes;
    int n_tris;
    double *node_vol_cm;    /* SUPREM control volume V_i (cm in 1D, cm^2 in 2D) */
    int *node_mat;          /* material of each node */
    /* 1D representation (when is_1d == 1) */
    int n_segs;
    double *seg_y0;         /* A, sorted ascending */
    double *seg_y1;         /* A */
    int *seg_nd0;
    int *seg_nd1;
    int *seg_mat;
    /* 2D representation (when is_1d == 0) */
    double xmin, xmax, ymin, ymax; /* mesh bbox (A) */
    double y_top_left, y_top_right;/* exposed surface y at left/right walls (A) */
    struct mc_tri *tris;
    int n_exp;
    struct mc_exp_seg *exp_segs;
    struct mc_pad pad_left;
    struct mc_pad pad_right;
    struct mc_grid grid;
};

/* ---------------- PRNG helpers (mc_phys.c) ---------------- */
extern void mc_rng_seed(struct mc_rng *r, mc_u64 seed, mc_u64 stream1, mc_u64 stream2);
extern mc_u64 mc_rng_u64(struct mc_rng *r);
extern double mc_rng_uniform(struct mc_rng *r);
extern double mc_rng_gauss(struct mc_rng *r);

/* ---------------- Physics engine (mc_phys.c) ---------------- */
extern void mc_phys_init(void);
extern int mc_ion_props(int sup_ion, int *Z, double *M, struct mc_xtal_el *xel);
extern int mc_mat_props(int sup_mat, struct mc_mat *out);
extern double mc_zbl_screen(double x);
extern double mc_zbl_au(int Z1, int Z2);
extern void mc_zbl_scatter_exact(double eps, double s, double *theta_cm, double *tau_red);
extern void mc_zbl_scatter(double eps, double s, double *theta_cm, double *tau_red);
extern double mc_se_amorphous(int Z1, double M1, double E_eV, const struct mc_mat *mat,
                              double se_scale);
extern double mc_se_local_or(int Z1, double M1, double E_eV, const struct mc_mat *si_mat,
                             const struct mc_xtal_el *xel, double p_A, double p_max_A);
extern double mc_se_local_or_fast(double se_am, double au, double N_si,
                                  double c_or, double p_A, double p_max_A);
extern double mc_nrt_vacancies(double T_eV, int Z2, double M2, double Ed_eV);
extern double mc_si_debye_u1(double temp_K);
extern double mc_estimate_range_A(int Z1, double M1, double E_eV, const struct mc_mat *mat,
                                  double se_scale);
extern void mc_deflect_dir(double vx, double vy, double vz,
                           double cos_psi, double sin_psi, double phi,
                           double *nvx, double *nvy, double *nvz);
extern void mc_amorphous_step(struct mc_ion_state *st, int Z1, double M1, double se_scale,
                              const struct mc_mat *mat, double max_step_A,
                              struct mc_rng *rng,
                              double *dL_out, double *T_nuc_out, double *dE_el_out,
                              int *hit_Z2_out, double *hit_M2_out, double *hit_Ed_out);

/* ---------------- Crystalline silicon engine (mc_crystal.c) ---------------- */
extern void mc_xtal_init_frame(struct mc_xtal_frame *fr, int orient, double temp_K);
extern void mc_xtal_sim_to_xtal(const struct mc_xtal_frame *fr,
                                const double s[3], double c[3]);
extern void mc_xtal_xtal_to_sim(const struct mc_xtal_frame *fr,
                                const double c[3], double s[3]);
extern void mc_xtal_reset_prev(struct mc_ion_state *st);
extern void mc_xtal_step(struct mc_ion_state *st, int Z1, double M1,
                         const struct mc_xtal_el *xel, const struct mc_mat *si_mat,
                         const struct mc_xtal_frame *fr, double f_am, double max_step_A,
                         struct mc_rng *rng,
                         double *dL_out, double *vac_out, double *dE_el_out);

/* ---------------- Mesh transport & tallying (mc_mesh.c) ---------------- */
extern int mc_mesh_build(struct mc_mesh *m);
extern void mc_mesh_free(struct mc_mesh *m);
extern int mc_mesh_launch_2d(const struct mc_mesh *m, double x_launch,
                             double dx, double dy, double pad_w,
                             double *xe, double *ye, int *tri_id, int *pad_side, int *pad_layer);
extern double mc_mesh_dist_to_boundary(const struct mc_mesh *m, const struct mc_ion_state *st,
                                       int *exit_edge);
extern int mc_mesh_cross_boundary(const struct mc_mesh *m, struct mc_ion_state *st,
                                  int exit_edge, double x_pad_min, double x_pad_max);
extern double mc_mesh_local_damage(const struct mc_mesh *m, const struct mc_ion_state *st,
                                   const double *dam_node);
extern void mc_mesh_tally_point(const struct mc_mesh *m, int tri_id, double x, double y,
                                double weight, double *gain);

#endif /* SUPREM_MC_IMPL_H */
