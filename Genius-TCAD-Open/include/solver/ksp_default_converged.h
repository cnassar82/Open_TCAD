#ifndef __ksp_default_converged_h__
#define __ksp_default_converged_h__

#include "petscksp.h"

/**
 * PETSc's default KSP convergence rules, with the state they need kept here.
 * KSPConvergedDefault() must get the context made by KSPConvergedDefaultCreate(); the solvers used to pass
 * themselves (this), which PETSc then read as that context (2026-12-17, audit G0.4).
 * Rules: rnorm0 is the residual norm at iteration 0; converged when rnorm <= max(rtol*rnorm0, abstol)
 * (ATOL when below abstol, else RTOL); diverged on NaN/Inf or rnorm >= dtol*rnorm0. The iteration limit is
 * applied by the KSP implementation itself (DIVERGED_ITS). Tolerances are read from the KSP at every call.
 */
class KSPDefaultConvergence
{
public:
  KSPDefaultConvergence() : _rnorm0(0) {}

  void operator()(KSP ksp, PetscInt its, PetscReal rnorm, KSPConvergedReason *reason)
  {
    PetscReal rtol, abstol, dtol;
    PetscInt  maxits;
    KSPGetTolerances(ksp, &rtol, &abstol, &dtol, &maxits);
    *reason = KSP_CONVERGED_ITERATING;
    if(PetscIsInfOrNanReal(rnorm)) { *reason = KSP_DIVERGED_NANORINF; return; }
    if(its == 0) _rnorm0 = rnorm;
    const PetscReal ttol = PetscMax(rtol*_rnorm0, abstol);
    if(rnorm <= ttol) { *reason = rnorm < abstol ? KSP_CONVERGED_ATOL : KSP_CONVERGED_RTOL; return; }
    if(its > 0 && dtol > 0 && rnorm >= dtol*_rnorm0) *reason = KSP_DIVERGED_DTOL;
  }

  /** residual norm at iteration 0 of the last solve */
  PetscReal rnorm0() const { return _rnorm0; }

private:
  PetscReal _rnorm0;
};

#endif
