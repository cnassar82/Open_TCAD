/********************************************************************************/
/*     888888    888888888   88     888  88888   888      888    88888888       */
/*   8       8   8           8 8     8     8      8        8    8               */
/*  8            8           8  8    8     8      8        8    8               */
/*  8            888888888   8   8   8     8      8        8     8888888        */
/*  8      8888  8           8    8  8     8      8        8            8       */
/*   8       8   8           8     8 8     8      8        8            8       */
/*     888888    888888888  888     88   88888     88888888     88888888        */
/*                                                                              */
/*       A Three-Dimensional General Purpose Semiconductor Simulator.           */
/*                                                                              */
/*                                                                              */
/*  Copyright (C) 2007-2008                                                     */
/*  Cogenda Pte Ltd                                                             */
/*                                                                              */
/*  Please contact Cogenda Pte Ltd for license information                      */
/*                                                                              */
/*  Author: Gong Ding   gdiso@ustc.edu                                          */
/*                                                                              */
/********************************************************************************/

//  $Id: ddm_solver.h,v 1.4 2008/07/09 05:58:16 gdiso Exp $

#ifndef __ddm_solver_h__
#define __ddm_solver_h__

#include "fvm_flex_nonlinear_solver.h"

// van Dort QM state, owned by one solver instance (2026-12-02, audit G1)
struct DDMVanDortState;

/**
 * the common method for device drift-diffusion method solver
 */
class DDMSolverBase : public FVM_FlexNonlinearSolver
{
public:
  /**
   * constructor
   */
  DDMSolverBase(SimulationSystem & system);

  /**
   * destructor
   */
  virtual ~DDMSolverBase();

  /**
   * do equilibrium state simulation
   */
  virtual int solve_equ();

  /**
   * compute steady-state
   */
  virtual int solve_steadystate();

  /**
   * do dcsweep, can be both voltage scan or current scan
   */
  virtual int solve_dcsweep();

  /**
   * do op
   */
  virtual int solve_op();

  /**
   * do transient simulation
   */
  virtual int solve_transient();

  /**
   * IV curve automatically trace
   */
  virtual int solve_iv_trace();

  /**
   * do nonlinear solve with pseudo time step
   */
  virtual int snes_solve_pseudo_time_step();

  /**
   * virtual function, create the solver
   */
  virtual int create_solver();

  /**
   * do post-process after each solve action
   */
  virtual int post_solve_process();

  /**
   * virtual function, destroy the solver
   */
  virtual int destroy_solver();
  
  /**
   * do snes solve!
   */
  virtual void snes_solve();

  /**
   * load previous state into solution vector, empty here
   */
  virtual int diverged_recovery()=0;

  /**
   * @return true iff heat sink exist
   */
  virtual bool heat_sink() const;

  /**
   * compute the common mode voltage of all the electrode,
   * should subtract this value before simulation
   * and add it back after simulation
   */
  virtual PetscReal common_model_voltage() const;

  /**
   * test if BDF2 can be used for next time step
   * NOTE: we should make sure carrier density always positive.
   * consider model problem du/dt=-\lambda u
   *
   * BDF1 can be written as u^n - u^(n-1) =  -\lambda dt u^n
   * that (1 + \lambda dt) u^n = u^(n-1)
   * thus u^n is always positive if u^n-1 is positive
   *
   * BDF2 can be written as \alpha u^n - \beta u^(n-1) + \gamma u^(n-2) =  -\lambda u^n
   * that (\alpha + \lambda)u^n = \beta u^(n-1) - \gamma u^(n-2)
   * to force u^n>0, we need to ensure \beta u^(n-1) - \gamma u^(n-2) > 0
   */
  virtual bool BDF2_positive_defined() const=0;

  /**
   * compute the norm of local truncate error (LTE)
   * each derived DDM solver should override it.
   */
  virtual PetscReal LTE_norm()=0;


  /**
   * extra nonzero pattern for nonlocal term
   */
  virtual void set_extra_matrix_nonzero_pattern();

  /**
   * force carrier density to be positive during projection
   */
  virtual void projection_positive_density_check(Vec , Vec )  {}

  /**
   * DC sweep predictor for the carrier densities: replace the polynomial projection of n and p by the same
   * projection of ln n, ln p (weights w1, w2, w3 of the saved solutions xs1..xs3, summing to 1); the linear
   * projection of the densities overshoots or turns negative across turn-on (2026-12-17, audit G1.4)
   */
  virtual void projection_log_density(Vec , Vec , Vec , Vec , PetscScalar , PetscScalar , PetscScalar )  {}

  /**
   * compute the abs and relative error norm of the solution
   * each derived DDM solver should override it.
   */
  virtual void error_norm()=0;


  /**
   * virtual function for convergence test of pseudo time step method
   */
  virtual bool pseudo_time_step_convergence_test()=0;


  /**
   * PETSC SNES can have an individual prefix
   */
  virtual std::string snes_prefix() const { return "ddm_"; }

  /**
   * snes monitor, do nothing
   */
  virtual void petsc_snes_monitor(PetscInt , PetscReal ) {}

  /**
   * sens convergence criteria for dd solvers
   */
  virtual void petsc_snes_convergence_test(PetscInt its, PetscReal xnorm, PetscReal pnorm, PetscReal fnorm, SNESConvergedReason *reason);

  /**
   * ksp convergence criteria for dd solvers
   */
  virtual void petsc_ksp_convergence_test(PetscInt its, PetscReal rnorm, KSPConvergedReason* reason);

  /**
   * after each linear solve: decide whether a failed solve may still give Newton its step (audit G0.5)
   */
  void ksp_post_solve();

  /**
   * put ksp_post_solve back in the KSP's post-solve slot if SNESSetUp took it, chaining to the one it installed
   */
  void hook_ksp_post_solve();

  /// the post-solve PETSc installed (KSPPostSolve_SNESEW when ksp.ew is on), run before ksp_post_solve
  PetscErrorCode (*ksp_post_chain)(KSP, Vec, Vec, void *);
  void * ksp_post_chain_ctx;

  /**
   * van Dort shifts saved with each converged DC sweep point, and their projection to the next point with the
   * weights of the solution projection, so the outer loop rarely needs a second solve (2026-12-17)
   */
  void vandort_history_push();
  void vandort_predict(PetscScalar w1, PetscScalar w2, PetscScalar w3, int order);

protected:

  /**
   * van Dort QM band-gap widening state of this solver: built at the first snes_solve, released (band
   * offsets restored, node pointers dropped) in destroy_solver / the destructor, so nothing outlives the
   * solver or a mesh change (2026-12-02, audit G1)
   */
  DDMVanDortState * _vandort;

  /**
   * restore the band offsets changed by van Dort and free its state; idempotent (2026-12-02, audit G1)
   */
  void vandort_release();

  /**
   * the global privious solution vector at n step
   */
  Vec            x_n;

  /**
   * the global privious solution vector at n-1 step
   */
  Vec            x_n1;

  /**
   * the global privious solution vector at n-2 step
   */
  Vec            x_n2;

  /**
   * predict solution vector
   */
  Vec            xp;

  /**
   * local truncation error vector;
   */
  Vec            LTE;



  // extra KSP solver for Trace mode

  /**
   * vec for dI/dx, I is the current of trace electrode
   */
  Vec          pdI_pdx;

  /**
   * vec for df(x)/dV, V is the app. voltage of trace electrode
   */
  Vec          pdF_pdV;

  /**
   * vec for dx/dV. J dx/dV = df(x)/dV, J=df(x)/dx is the Jacobian matrix
   */
  Vec          pdx_pdV;

  /**
   * dI/dV = dI/dx * dx/dV
   */
  PetscScalar  dI_dV;

  /**
   * ksp solver for Trace mode
   */
  KSP          kspc;

  /**
   * PC for Trace mode
   */
  PC           pcc;

  /**
   * create ksp solver for trace mode
   */
  void solve_iv_trace_begin();

  /**
   * destroy ksp solver for trace mode
   */
  void solve_iv_trace_end();

  /**
   * virtual function for set electrode dI/dV, each ddm solver should re-implement this function
   */
  virtual void set_trace_electrode(BoundaryCondition *)
  { genius_error(); }

  /**
   * x norm of potential
   */
  PetscScalar potential_norm;

  /**
   * x norm of electron density
   */
  PetscScalar electron_norm;

  /**
   * x norm of hole density
   */
  PetscScalar hole_norm;

  /**
   * x norm of lattice temperature
   */
  PetscScalar temperature_norm;

  /**
   * x norm of electron temperature
   */
  PetscScalar elec_temperature_norm;

  /**
   * x norm of hole temperature
   */
  PetscScalar hole_temperature_norm;

  /**
   * x norm of electron quantum potential
   */
  PetscScalar elec_quantum_norm;

  /**
   * x norm of hole quantum potential
   */
  PetscScalar hole_quantum_norm;




  /**
   * f norm of poisson's equation
   */
  PetscScalar poisson_norm;

  /**
   * f norm of electron continuity equation
   */
  PetscScalar elec_continuity_norm;

  /**
   * f norm of hole continuity equation
   */
  PetscScalar hole_continuity_norm;

  /**
   * f norm of lattice temperature equation
   */
  PetscScalar heat_equation_norm;

  /**
   * f norm of electron energy balance equation
   */
  PetscScalar elec_energy_equation_norm;

  /**
   * f norm of hole energy balance equation
   */
  PetscScalar hole_energy_equation_norm;

  /**
   * f norm of electron quantum potential equation
   */
  PetscScalar elec_quantum_equation_norm;

  /**
   * f norm of hole quantum potential equation
   */
  PetscScalar hole_quantum_equation_norm;

  /**
   * f norm of electron IV equation
   */
  PetscScalar electrode_norm;

  /**
   * nonlinear function norm
   */
  PetscScalar function_norm;

  /**
   * relative tolerance of the current linear solve: SolverSpecify::ksp_rtol,
   * or the Eisenstat-Walker value PETSc sets before each solve when ksp.ew is on
   */
  PetscReal ksp_rtol_solve;

  /**
   * update norm (Lg(dx) column) of the last Newton step; ksp.ew applies only below ksp.ew.gate
   */
  PetscReal last_pnorm;

  /**
   * nonlinear norm of each functions
   * listed as f(psi), f(n), f(p), f(T), f(ne), f(pe), f(bc)
   */
  std::vector<PetscReal> functions_norm;

  /**
   * nonlinear iteration
   */
  PetscInt nonlinear_iteration;

};

#endif //#define __ddm_solver_h__
