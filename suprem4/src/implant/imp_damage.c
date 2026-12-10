/* Implant damage for amorphization and solid-phase epitaxial regrowth (2026-12-09).
 *
 * Table: $DAMFILE, else $SUP4DAMDATA, else "sup4gs.dam" beside sup4gs.imp.  Built by
 * tools/srim_tables.py damage from SRIM-2013 full-cascade runs (Kinchin-Pease vacancy
 * profiles, displacement energy 15 eV in Si).  Rows
 *     ion mat E(keV) vac/ion Rp(um) dRp(um) gamma beta lateral(um)
 * give the vacancies created per ion and the Pearson moments of their depth profile;
 * BF2 rows are the boron plus the two fluorine of the molecule.  Lines
 *     eff ion f
 * give the fraction of the vacancies that survive dynamic annealing at room temperature
 * (calibrated so that the room-temperature critical amorphization doses of the literature
 * reach amorph.thr at the damage peak, see the table header).
 *
 * The damage field DAM is f x vacancies (cm-3); silicon above amorph.thr (material card,
 * default 1.15e22 = 25 % of the lattice density) is amorphous.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "constant.h"
#include "global.h"
#include "impurity.h"
#include "material.h"
#include "sysdep.h"
#include "implant.h"

#define NO_ION (-999)
#define DMAXR 4096
#define DNMAT 5			/* Si SiO2 Si3N4 Resist Mo */

struct drow { int ion, tm; double e, vac, rp, sig, gam, beta, lat; };
static struct drow R[DMAXR];
static int nrec = -1;
static struct { int ion; double f; } EFF[32];
static int neff = 0;
static char path_used[512];

static int ion_code(const char *s)
{
    if (!strcmp(s, "B")) return B;
    if (!strcmp(s, "BF2")) return BF2;
    if (!strcmp(s, "P")) return P;
    if (!strcmp(s, "As")) return As;
    if (!strcmp(s, "Sb")) return Sb;
    if (!strcmp(s, "F")) return FLUORINE;
    if (!strcmp(s, "Si")) return iSi;
    if (!strcmp(s, "Ge")) return iGe;
    return NO_ION;
}

static int tmat_code(const char *s)
{
    static const char *names[DNMAT] = {"Si", "SiO2", "Si3N4", "Resist", "Mo"};
    int k;
    for (k = 0; k < DNMAT; k++) if (!strcmp(s, names[k])) return k;
    return -1;
}

/* the table material of a SUPREM material, and its density (g/cm3) for the fallback: a material
 * without rows takes the silicon rows with lengths scaled by the density ratio */
static int tmat_of(int mat, double *rho)
{
    switch (mat) {
    case Si: case Poly: *rho = 2.33; return 0;
    case SiO2: case OxNi: *rho = 2.27; return 1;
    case SiNi: *rho = 3.10; return 2;
    case PhRs: *rho = 1.10; return 3;
    case Mo: *rho = 10.22; return 4;
    case Al: *rho = 2.70; return -1;
    case Ti: *rho = 4.51; return -1;
    case TiSi2: *rho = 4.04; return -1;
    case GaAs: *rho = 5.32; return -1;
    default: *rho = 2.33; return -1;
    }
}

const char *dam_table_name(void) { return path_used[0] ? path_used : "sup4gs.dam"; }

static void load(void)
{
    char buf[512], line[512], ion[16], mat[16];
    const char *f = getenv("DAMFILE");
    FILE *fp;
    nrec = 0;
    if (!f) f = getenv("SUP4DAMDATA");
    if (!f) {
        char *slash;
        snprintf(buf, sizeof buf, "%s", IMP_FILE ? IMP_FILE : "sup4gs.imp");
        slash = strrchr(buf, '/');
        if (slash) snprintf(slash + 1, sizeof buf - (size_t)(slash + 1 - buf), "sup4gs.dam");
        else snprintf(buf, sizeof buf, "sup4gs.dam");
        f = buf;
    }
    snprintf(path_used, sizeof path_used, "%s", f);
    if (!(fp = fopen(f, "r"))) return;
    while (fgets(line, sizeof line, fp)) {
        struct drow r;
        double ef;
        if (line[0] == '#') continue;
        if (sscanf(line, "eff %15s %lf", ion, &ef) == 2) {
            if (neff < 32 && ion_code(ion) != NO_ION) { EFF[neff].ion = ion_code(ion); EFF[neff].f = ef; neff++; }
            continue;
        }
        if (nrec >= DMAXR) break;
        if (sscanf(line, "%15s %15s %lf %lf %lf %lf %lf %lf %lf", ion, mat, &r.e, &r.vac, &r.rp, &r.sig,
                   &r.gam, &r.beta, &r.lat) != 9) continue;
        if ((r.ion = ion_code(ion)) == NO_ION || (r.tm = tmat_code(mat)) < 0) continue;
        R[nrec++] = r;
    }
    fclose(fp);
}

/* dynamic-annealing survival fraction of ion (1 when the table has none) */
double dam_eff(int ion)
{
    int k;
    if (nrec < 0) load();
    for (k = 0; k < neff; k++) if (EFF[k].ion == ion) return EFF[k].f;
    return 1.0;
}

/* vacancies per ion and the damage moments of ion in SUPREM material mat at energy (keV),
 * interpolated linearly in log energy between the table rows; 0 on success */
int dam_lookup(int ion, int mat, double e, double *vac, double *rp, double *sig, double *gam,
               double *beta, double *lat)
{
    const struct drow *lo = NULL, *hi = NULL;
    double s = 1.0, w, rho;
    int i, pass, tm = tmat_of(mat, &rho);
    if (nrec < 0) load();
    for (pass = 0; pass < 2 && !lo && !hi; pass++) {
        if (pass == 1) { tm = 0; s = 2.33 / rho; }   /* no rows for this material: silicon, scaled */
        if (tm < 0) continue;
        for (i = 0; i < nrec; i++) {
            const struct drow *r = &R[i];
            if (r->ion != ion || r->tm != tm) continue;
            if (r->e <= e && (!lo || r->e > lo->e)) lo = r;
            if (r->e >= e && (!hi || r->e < hi->e)) hi = r;
        }
    }
    if (!lo && !hi) return -1;
    if (!lo) lo = hi;           /* below the table: the lowest row, vacancies scaled by energy */
    if (!hi) hi = lo;
    w = (hi->e > lo->e) ? (log(e) - log(lo->e)) / (log(hi->e) - log(lo->e)) : 0.0;
    *vac = lo->vac + w * (hi->vac - lo->vac);
    if (e < lo->e || e > hi->e) *vac *= e / lo->e;
    *rp = s * (lo->rp + w * (hi->rp - lo->rp));
    *sig = s * (lo->sig + w * (hi->sig - lo->sig));
    *gam = lo->gam + w * (hi->gam - lo->gam);
    *beta = lo->beta + w * (hi->beta - lo->beta);
    *lat = s * (lo->lat + w * (hi->lat - lo->lat));
    return 0;
}
