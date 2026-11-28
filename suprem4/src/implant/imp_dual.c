/*
 * imp_dual.c : dual-Pearson implant tables.
 *
 * A dual-Pearson profile is the sum of two Pearson-IV components,
 *     C(x) = D * [ r * P1(x) + (1 - r) * P2(x) ],
 * P1 the main (random / amorphous-like) component and P2 the channeling
 * tail of a crystalline target; r is the fraction of the dose in P1.
 * Both components depend on ion, energy, dose (channeling decreases as the
 * implant amorphizes the crystal) and tilt.
 *
 * Table file: $DUALFILE, else the file named by the SUP4DUALDATA variable,
 * else "sup4gs.dual" beside the single-Pearson table (sup4gs.imp).
 * One record per line, '#' starts a comment:
 *
 *   ion  material  tilt_deg  rotation_deg  energy_keV  dose_cm2
 *        Rp1 dRp1 gamma1 beta1  Rp2 dRp2 gamma2 beta2  ratio  lat1 lat2
 *
 *   ion      B, BF2, P, As, Sb, In (BF2: moments of the boron)
 *   material Si (only crystalline silicon has a channeling component)
 *   moments  um along the beam direction (SUPREM rotates the profile by
 *            the implant `angle`); lat = lateral straggle, um
 *   ratio    fraction of the dose in component 1, 0 < ratio <= 1
 *
 * Rotation (twist) of a (100) wafer folds into 0..45 deg (90-deg period,
 * mirror symmetric).  Channeling is not monotonic in rotation, so the
 * records at the tabulated rotation nearest the requested one are used (no
 * interpolation); the rotation used is reported.
 *
 * Interpolation: for each tabulated tilt, linear in log(dose) between the
 * records of an energy (clamped to the tabulated doses: channeling
 * saturates at both ends), then linear in log(energy) (no extrapolation:
 * an energy outside the table is an error); then linear in tilt (clamped).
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
#include "sysdep.h"

#define NV 11                    /* values per record after the key */
#define MAXREC 20000

struct rec { int ion; double tilt, rot, e, dose, v[NV]; };

static struct rec *R = NULL;
static int nrec = -1;            /* -1: not loaded yet */
static char loaded_from[512];

#define NO_ION (-999)              /* BF2 is -1 in SUPREM: never use < 0 as "unknown" */
static int ion_code(const char *s)
{
    if (!strcmp(s, "B")) return B;
    if (!strcmp(s, "BF2")) return BF2;
    if (!strcmp(s, "P")) return P;
    if (!strcmp(s, "As")) return As;
    if (!strcmp(s, "Sb")) return Sb;
    return NO_ION;
}

static double fold_rot(double r)
{
    r = fmod(fabs(r), 90.0);
    return r > 45.0 ? 90.0 - r : r;
}

static double use_rot;           /* tabulated rotation selected for this lookup */

static const char *table_path(char *buf, size_t n)
{
    const char *f = getenv("DUALFILE");
    if (!f) f = getenv("SUP4DUALDATA");
    if (f) return f;
    /* default: beside the single-Pearson table */
    snprintf(buf, n, "%s", IMP_FILE ? IMP_FILE : "sup4gs.imp");
    char *slash = strrchr(buf, '/');
    if (slash) snprintf(slash + 1, n - (size_t)(slash + 1 - buf), "sup4gs.dual");
    else snprintf(buf, n, "sup4gs.dual");
    return buf;
}

static int load(void)
{
    char pathbuf[512], line[1024], ion[16], mat[16];
    const char *path;
    FILE *fp;
    if (nrec >= 0) return nrec;
    nrec = 0;
    path = table_path(pathbuf, sizeof pathbuf);
    snprintf(loaded_from, sizeof loaded_from, "%s", path);
    if (!(fp = fopen(path, "r"))) return 0;
    R = malloc(sizeof(struct rec) * MAXREC);
    if (!R) { fclose(fp); return 0; }
    while (fgets(line, sizeof line, fp) && nrec < MAXREC) {
        struct rec r;
        char *h = strchr(line, '#');
        if (h) *h = 0;
        if (sscanf(line, "%15s %15s %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf",
                   ion, mat, &r.tilt, &r.rot, &r.e, &r.dose, &r.v[0], &r.v[1], &r.v[2], &r.v[3],
                   &r.v[4], &r.v[5], &r.v[6], &r.v[7], &r.v[8], &r.v[9], &r.v[10]) != 17)
            continue;
        r.rot = fold_rot(r.rot);
        if (strcmp(mat, "Si") || (r.ion = ion_code(ion)) == NO_ION) continue;
        if (!(r.e > 0) || !(r.dose > 0) || !(r.v[8] > 0) || r.v[8] > 1) continue;
        R[nrec++] = r;
    }
    fclose(fp);
    return nrec;
}

/* values at (ion, tilt exactly t, energy e): interpolate dose within the two
 * bracketing energies, then log-energy.  Returns 0 on success. */
static int at_tilt(int ion, double t, double e, double dose, double *out)
{
    double elo = -1, ehi = -1;
    int i, k, side;
    for (i = 0; i < nrec; i++) {
        if (R[i].ion != ion || R[i].tilt != t || R[i].rot != use_rot) continue;
        if (R[i].e <= e && R[i].e > elo) elo = R[i].e;
        if (R[i].e >= e && (ehi < 0 || R[i].e < ehi)) ehi = R[i].e;
    }
    if (elo < 0 || ehi < 0) return -1;           /* energy outside the table */
    double vals[2][NV];
    for (side = 0; side < 2; side++) {
        double es = side ? ehi : elo, dlo = -1, dhi = -1;
        int ilo = -1, ihi = -1;
        for (i = 0; i < nrec; i++) {
            if (R[i].ion != ion || R[i].tilt != t || R[i].rot != use_rot || R[i].e != es) continue;
            if (R[i].dose <= dose && R[i].dose > dlo) { dlo = R[i].dose; ilo = i; }
            if (R[i].dose >= dose && (dhi < 0 || R[i].dose < dhi)) { dhi = R[i].dose; ihi = i; }
        }
        if (ilo < 0) ilo = ihi;                   /* clamp below / above */
        if (ihi < 0) ihi = ilo;
        double w = (ilo == ihi) ? 0.0 : (log(dose) - log(R[ilo].dose)) / (log(R[ihi].dose) - log(R[ilo].dose));
        for (k = 0; k < NV; k++) vals[side][k] = (1 - w) * R[ilo].v[k] + w * R[ihi].v[k];
    }
    double w = (elo == ehi) ? 0.0 : (log(e) - log(elo)) / (log(ehi) - log(elo));
    for (k = 0; k < NV; k++) out[k] = (1 - w) * vals[0][k] + w * vals[1][k];
    return 0;
}

int dual_lookup(int ion, double energy, double dose, double tilt_deg, double rot_deg, struct dual_rec *d)
{
    double tlo = -1e9, thi = 1e9, vlo[NV], vhi[NV], v[NV], best = 1e9;
    int i, k, have_lo = 0, have_hi = 0;
    if (load() <= 0) return -1;
    tilt_deg = fabs(tilt_deg);
    rot_deg = fold_rot(rot_deg);
    for (i = 0; i < nrec; i++)          /* nearest tabulated rotation of this ion */
        if (R[i].ion == ion && fabs(R[i].rot - rot_deg) < best) { best = fabs(R[i].rot - rot_deg); use_rot = R[i].rot; }
    if (best > 1e8) return -2;
    for (i = 0; i < nrec; i++) {
        if (R[i].ion != ion || R[i].rot != use_rot) continue;
        if (R[i].tilt <= tilt_deg && R[i].tilt > tlo) { tlo = R[i].tilt; have_lo = 1; }
        if (R[i].tilt >= tilt_deg && R[i].tilt < thi) { thi = R[i].tilt; have_hi = 1; }
    }
    if (!have_lo && !have_hi) return -2;          /* ion not tabulated */
    if (!have_lo) tlo = thi;                      /* clamp in tilt */
    if (!have_hi) thi = tlo;
    if (at_tilt(ion, tlo, energy, dose, vlo) || at_tilt(ion, thi, energy, dose, vhi)) return -3;
    double w = (thi == tlo) ? 0.0 : (tilt_deg - tlo) / (thi - tlo);
    for (k = 0; k < NV; k++) v[k] = (1 - w) * vlo[k] + w * vhi[k];
    for (k = 0; k < 2; k++) {
        d->rp[k] = v[4 * k]; d->sig[k] = v[4 * k + 1]; d->gam[k] = v[4 * k + 2]; d->kurt[k] = v[4 * k + 3];
        d->lat[k] = v[9 + k];
    }
    d->ratio = v[8];
    d->rot_used = use_rot;
    return 0;
}

const char *dual_table_name(void)
{
    load();
    return loaded_from;
}
