/* Runtime algorithm options and their validated defaults.
 *
 * These algorithms were introduced as opt-in SUPREM4_* environment switches
 * and are now the default: they complete the fresh RIT 0.5 um CMOS NMOS/PMOS
 * flows through metal1 with every checkpoint audit passing (see
 * doc/rit_cmos_full_flow_repair_20261119.md) and pass the geometry/etch
 * regression battery at least as well as the legacy paths.
 *
 * suprem_option(name) returns the effective value of an option:
 *   - the environment value, when set to anything but a disabling word;
 *   - NULL when set to "0", "off", "no", "false", "legacy" or "" (the legacy
 *     algorithm is then used; presence-tested switches are disabled too);
 *   - otherwise the validated default below (NULL if the option has none).
 * Diagnostic and trace switches are not listed and keep plain getenv().
 */
#ifndef SUPREM_OPTIONS_H
#define SUPREM_OPTIONS_H
#include <stdlib.h>
#include <string.h>

static const char *suprem_option(const char *name)
{
    static const char *const defaults[][2]={
        {"SUPREM4_PROCESS_SURFACE","1"},
#ifdef SUPREM_DOMAIN_OFFSET
        /* Requires the Clipper2 deposition backend (--domain-offset). */
        {"SUPREM4_DEPOSITION_GEOMETRY","domain"},
#endif
        {"SUPREM4_MATERIAL_DOMAINS","oxide"},
        {"SUPREM4_MESH_PATCH_REMOVAL","1"},
        {"SUPREM4_FE_OXIDANT_P1","1"},
        {"SUPREM4_FE_BBAR_P1","1"},
        {"SUPREM4_FE_LINEAR_TRACE","1"},
        {"SUPREM4_NATIVE_JOIN_CAP","1"},
        {"SUPREM4_CHARGED_FLUX","sg"},
        /* Minimum element layers across dielectric films before each
         * non-oxidizing diffusion (dbase/thin_film.c).  4: the discrete P
         * leakage through the RIT gate oxide is 2e7 cm-2 (8 layers: 4e5),
         * 0.03 % of the channel boron, at a quarter of the 8-layer elements
         * (gate cell, 2026-11-28). */
        {"SUPREM4_THIN_FILM_LAYERS","4"},
        /* Vertical-model oxidation: interface motion per step / local oxide thickness
         * (diffuse/solve_time.c oxide_relative_dt). */
        {"SUPREM4_OXIDE_REL_STEP","0.05"},
        /* Native oxide through the deposit path when the geometry core is on (diffuse.c). */
        {"SUPREM4_NATIVE_DEPOSIT","1"},
        /* Flow Newton: accept on residual once the line search is held (finel/FEsolve.c). */
        {"SUPREM4_FE_EARLY_ACCEPT","1"},
        /* Automatic core regrid after initialize and long diffusions (oxide/geometry_core.c). */
        {"SUPREM4_AUTO_REGRID","1"},
        /* Flow Newton warm-start iteration budget (finel/FEsolve.c). */
        {"SUPREM4_FE_WARM_ITER","12"},
        /* Etch as a polygon operation in the geometry core (oxide/geometry_core.c). */
        {"SUPREM4_POLYGON_ETCH","1"},
        /* Deposit to a given top line = conformal deposit + polygon etch above the line (refine/deposit.c). */
        {"SUPREM4_PLANAR_DEPOSIT","1"},
        /* Deposit as a polygon operation in the geometry core (refine/deposit.c). */
        {"SUPREM4_POLYGON_DEPOSIT","1"},
        /* Native oxide no thinner than this (um) with the geometry core (diffuse.c). */
        {"SUPREM4_NATIVE_MIN_UM","0.002"},
        /* Inert anneals below this temperature (C) are skipped as negligible (diffuse/diffuse.c).
         * 700 (2026-11-30, was 600): the activation model sets the active level from the solid
         * solubility of each step's temperature, so a final 650 C silicide RTA (15 s) 'deactivated'
         * a P+ source/drain from 1.9e20 to 2e19; neither diffusion nor deactivation is significant in
         * such steps.  Silicide growth still runs (it precedes the skip). */
        {"SUPREM4_MIN_DIFFUSION_TEMP","700"},
    };
    static const char *const disabling[]={"0","off","no","false","legacy",""};
    const char *value=getenv(name);
    size_t i;
    if(value) {
        for(i=0;i<sizeof(disabling)/sizeof(disabling[0]);i++)
            if(!strcmp(value,disabling[i]))return NULL;
        return value;
    }
    for(i=0;i<sizeof(defaults)/sizeof(defaults[0]);i++)
        if(!strcmp(name,defaults[i][0]))return defaults[i][1];
    return NULL;
}
#endif
