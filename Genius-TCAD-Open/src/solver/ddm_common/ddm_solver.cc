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

//  $Id: ddm_solver.cc,v 1.11 2008/07/09 05:58:16 gdiso Exp $
#include <iomanip>
#include <stack>
#include <deque>
#include <numeric>


#include "solver_specify.h"
#include "physical_unit.h"
#include "electrical_source.h"
#include "resistance_region.h"
#include "simulation_system.h"
#include "field_source.h"
#include "ddm_solver.h"
#include "parallel.h"
#include "MXMLUtil.h"


using PhysicalUnit::A;
using PhysicalUnit::V;
using PhysicalUnit::W;
using PhysicalUnit::C;
using PhysicalUnit::s;
using PhysicalUnit::um;

DDMSolverBase::DDMSolverBase(SimulationSystem & system): FVM_FlexNonlinearSolver(system)
{
  _vandort = 0;    // built at the first snes_solve (2026-12-02, audit G1)
  ksp_rtol_solve = SolverSpecify::ksp_rtol;
  last_pnorm = std::numeric_limits<PetscReal>::max();
  ksp_post_chain = 0;
  ksp_post_chain_ctx = 0;

  // do clear
  potential_norm            = 0.0;
  electron_norm             = 0.0;
  hole_norm                 = 0.0;
  temperature_norm          = 0.0;
  elec_temperature_norm     = 0.0;
  hole_temperature_norm     = 0.0;
  elec_quantum_norm         = 0.0;
  hole_quantum_norm         = 0.0;

  poisson_norm              = 0.0;
  elec_continuity_norm      = 0.0;
  hole_continuity_norm      = 0.0;
  heat_equation_norm        = 0.0;
  elec_energy_equation_norm = 0.0;
  hole_energy_equation_norm = 0.0;
  elec_quantum_equation_norm= 0.0;
  hole_quantum_equation_norm= 0.0;
  electrode_norm            = 0.0;

  function_norm             = 0.0;
  functions_norm.resize(9, 0.0);
  nonlinear_iteration       = 0;
}

// private headers: snes->numLinearSolveFailures, ksp->postsolve/postctx (audit GF1)
#if PETSC_VERSION_GE(3, 6, 0)
  #include <petsc/private/snesimpl.h>
  #include <petsc/private/kspimpl.h>
#elif PETSC_VERSION_LE(3, 2, 0)
  #include "private/snesimpl.h"
  #include "private/kspimpl.h"
#else
  #include "petsc-private/snesimpl.h"
  #include "petsc-private/kspimpl.h"
#endif

namespace
{
  PetscErrorCode __ddm_ksp_post_solve(KSP ksp, Vec b, Vec x, void * ctx)
  {
    DDMSolverBase * solver = static_cast<DDMSolverBase *>(ctx);
    // a post-solve PETSc installed itself (Eisenstat-Walker: KSPPostSolve_SNESEW) runs first
    if(solver->ksp_post_chain)
    {
      PetscErrorCode ierr = solver->ksp_post_chain(ksp, b, x, solver->ksp_post_chain_ctx);
      if(ierr) return ierr;
    }
    solver->ksp_post_solve();
    return 0;
  }

  // start of every Newton iteration, after SNESSetUp: put ksp_post_solve back if PETSc replaced it (audit GF1)
  PetscErrorCode __ddm_snes_update(SNES snes, PetscInt)
  {
    void * ctx = 0;
    SNESGetFunction(snes, PETSC_NULL, PETSC_NULL, &ctx);
    if(ctx) static_cast<DDMSolverBase *>(static_cast<FVM_FlexNonlinearSolver *>(ctx))->hook_ksp_post_solve();
    return 0;
  }
}


void DDMSolverBase::hook_ksp_post_solve()
{
  if(ksp->postsolve == __ddm_ksp_post_solve) return;
  ksp_post_chain = ksp->postsolve;
  ksp_post_chain_ctx = ksp->postctx;
  KSPSetPostSolve(ksp, __ddm_ksp_post_solve, this);
}


int DDMSolverBase::create_solver()
{
  // the Hurkx factor is in the DDML1 and density-gradient equations only: do not solve with the plain local rate instead
  const SolverSpecify::SolverType type = this->solver_type();
  if( type == SolverSpecify::DDML2 || type == SolverSpecify::EBML3 || type == SolverSpecify::HALLDDML1 )
    for(unsigned int n=0; n<_system.n_regions(); n++)
    {
      const SimulationRegion * region = _system.region(n);
      if( region->type() == SemiconductorRegion && region->get_advanced_model()->BandBandHurkx )
      {
        MESSAGE<<"ERROR: Region "<<region->name()<<": BBT=hurkx works with METHOD Type=DDML1 and QDDM only. Use BBT=local with this solver."<<std::endl; RECORD();
        genius_error();
      }
    }

  set_nonlinear_solver_type ( SolverSpecify::NS );
  set_linear_solver_type    ( SolverSpecify::LS );
  set_preconditioner_type   ( SolverSpecify::PC );

  // must setup nonlinear contex here!
  setup_nonlinear_data();

  //NOTE Tolerances here only be set as a reference

  //abstol = 1e-15                  - absolute convergence tolerance
  //rtol   = 1e-10                  - relative convergence tolerance
  //stol   = 1e-9                   - convergence tolerance in terms of the norm of the change in the solution between steps
  SNESSetTolerances(snes, 1e-15, 1e-10, 1e-9, SolverSpecify::MaxIteration, 1000);

  // rtol   = SolverSpecify::ksp_rtol  - the relative convergence tolerance (relative decrease in the residual norm)
  // abstol = 1e-20                    - the absolute convergence tolerance (absolute size of the residual norm)
  // the iteration limit set here (-ksp_max_it overrides it) is kept by petsc_ksp_convergence_test (audit G0.4)
  KSPSetTolerances(ksp, SolverSpecify::ksp_rtol, 1e-20, PETSC_DEFAULT, std::max(200, std::min(1000, static_cast<int>(n_global_dofs/10))) );

  // inexact Newton: PETSc sets each linear solve's rtol (Eisenstat-Walker);
  // petsc_ksp_convergence_test keeps that value instead of ksp_rtol
  SNESKSPSetUseEW(snes, SolverSpecify::ksp_ew ? PETSC_TRUE : PETSC_FALSE);

  // A failed linear solve (GMRES DIVERGED_BREAKDOWN near convergence, DIVERGED_ITS) does not end the Newton
  // solve: Newton takes the best linear iterate as its step and the residual/update convergence test below
  // decides. Only the 3rd failure in one solve counts as divergence and triggers the bias-step recovery.
  // Halving the bias step on the first failure hits the same breakdown again (2026-12-17).
  // Override with -ddm_snes_max_linear_solve_fail (the DDM solvers use the ddm_ options prefix). ksp_post_solve stops at once on failures that give no usable
  // step (audit G0.5).
  SNESSetMaxLinearSolveFailures(snes, 3);
  // PETSc puts its Eisenstat-Walker post-solve in the KSP's single post-solve slot: 3.24 when SNESGetKSP creates
  // the KSP (before this point), older versions in SNESSetUp. Chain to it instead of replacing it, here and at
  // the start of every Newton iteration (audit GF1).
  ksp_post_chain = 0;
  ksp_post_chain_ctx = 0;
  hook_ksp_post_solve();
  SNESSetUpdate(snes, __ddm_snes_update);

  // user can do further adjusment from command line
  SNESSetFromOptions (snes);

  return FVM_FlexNonlinearSolver::create_solver();
}



void DDMSolverBase::set_extra_matrix_nonzero_pattern()
{
#if 0
  if(_system.get_bcs()!=NULL)
  {
    for(unsigned int n=0; n<_system.get_bcs()->n_bcs(); ++n )
    {
      const BoundaryCondition * bc = _system.get_bcs()->get_bc(n);
      std::map<FVM_Node *, std::pair<unsigned int, unsigned int> > node_extra_dofs;
      bc->DDM_extra_dofs(node_extra_dofs);

      std::map<FVM_Node *, std::pair<unsigned int, unsigned int> >::const_iterator it = node_extra_dofs.begin();
      for(; it != node_extra_dofs.begin(); it++)
      {
        const FVM_Node * fvm_node = it->first;
        const SimulationRegion * region = _system.region(fvm_node->subdomain_id());
        std::pair<unsigned int, unsigned int> dofs = it->second;

        unsigned int local_offset = fvm_node->local_offset();
        unsigned int local_node_dofs = this->node_dofs( region );

        for(unsigned int i=0; i<local_node_dofs; ++i)
        {
          n_nz[local_offset + i] += dofs.first;
          n_oz[local_offset + i] += dofs.second;
        }
      }
    }
  }
#endif
}


int DDMSolverBase::post_solve_process()
{
  mxml_node_t *eSolution = new_dom_solution_elem();
  const BoundaryConditionCollector * bcs = get_system().get_bcs();

  if ( Genius::processor_id() == 0)
  {
    mxml_node_t *eLabel = mxmlNewElement(eSolution, "label");
    switch (SolverSpecify::Type)
    {
        case SolverSpecify::TRANSIENT:
        {
          mxml_node_t *eTime = mxmlNewElement(eLabel, "time");
          mxmlAdd(eTime, MXML_ADD_AFTER, NULL, MXMLQVariant::makeQVFloat(SolverSpecify::clock / PhysicalUnit::s));
          break;
        }
        case SolverSpecify::DCSWEEP:
        case SolverSpecify::TRACE:
        {
          if( this->solver_type() == SolverSpecify::DDML1 ||
              this->solver_type() == SolverSpecify::DDML2 ||
              this->solver_type() == SolverSpecify::EBML3 )
          {
            if (!SolverSpecify::Electrode_VScan.empty())
            {
              mxml_node_t *eVolt = mxmlNewElement(eLabel, "voltage");
              std::string bcLabel = SolverSpecify::Electrode_VScan[0];
              std::vector<BoundaryCondition *> bc_scan = bcs->get_bcs_by_electrode_label(bcLabel);
              if(!bc_scan.empty())
              {
                double volt = bc_scan[0]->ext_circuit()->Vapp()/PhysicalUnit::V;
                mxmlAdd(eVolt, MXML_ADD_AFTER, NULL, MXMLQVariant::makeQVFloat(volt));
              }
            }
            else if (!SolverSpecify::Electrode_IScan.empty())
            {
              mxml_node_t *eCurr = mxmlNewElement(eLabel, "current");
              std::string bcLabel = SolverSpecify::Electrode_IScan[0];
              std::vector<BoundaryCondition *> bc_scan = bcs->get_bcs_by_electrode_label(bcLabel);
              if(!bc_scan.empty())
              {
                double curr = bc_scan[0]->ext_circuit()->Iapp()/PhysicalUnit::A;
                mxmlAdd(eCurr, MXML_ADD_AFTER, NULL, MXMLQVariant::makeQVFloat(curr));
              }
            }
          }
          break;
        }
        default:
        mxmlAdd(eLabel, MXML_ADD_AFTER, NULL, MXMLQVariant::makeQVString("solution"));
    }

    mxml_node_t *eTerm = bcs->get_dom_terminal_info();
    if (eTerm)
      mxmlAdd(eSolution, MXML_ADD_AFTER, NULL, eTerm);
  }

  return FVM_FlexNonlinearSolver::post_solve_process();
}

int DDMSolverBase::destroy_solver()
{
  // clear nonlinear matrix/vector
  clear_nonlinear_data();

#if defined(HAVE_FENV_H)
  feclearexcept(FE_INVALID);
#endif

  // restore the van Dort band offsets and drop its node pointers with the solver (2026-12-02, audit G1)
  vandort_release();

  return FVM_FlexNonlinearSolver::destroy_solver();
}



bool DDMSolverBase::heat_sink() const
{
  bool sink = false;

  if(_system.get_bcs()!=NULL)
  {
    for(unsigned int n=0; n<_system.get_bcs()->n_bcs(); ++n )
    {
      const BoundaryCondition * bc = _system.get_bcs()->get_bc(n);
      if( bc->boundary_type() == BOUNDARY && bc->has_scalar("heat.transfer") && bc->scalar("heat.transfer") > 0.0 )
        sink = true;
    }
  }

  return sink;
}


PetscReal DDMSolverBase::common_model_voltage() const
{
  PetscReal Vcomm=0.0;
  unsigned int n = 0;

  if(Genius::is_last_processor())
  {
    for(unsigned int b=0; b<_system.get_bcs()->n_bcs(); b++)
    {
      BoundaryCondition * bc = _system.get_bcs()->get_bc(b);
      if(bc->is_electrode())
      {
        //get voltage from petsc solution vector x
        PetscInt    ix = bc->global_offset();
        PetscScalar V;
        VecGetValues(x, 1, &ix, &V);
        Vcomm += V;
        n++;
      }
    }

    if(n) Vcomm /= n;
  }

  Parallel::broadcast(Vcomm, Genius::last_processor_id());
  return Vcomm;
}



#if PETSC_VERSION_LE(3,1,0)
#define SNES_DIVERGED_LINE_SEARCH SNES_DIVERGED_LS_FAILURE
#endif

/* ----------------------------------------------------------------------------
 * van Dort quantum-confinement band-gap widening (Solid-State Electron. 37, 411 (1994)), Open_TCAD addition.
 *   dEg = 13/9 beta (eps_si/(4 q kT))^(1/3) |Es|^(2/3) G(d),  G(d) = 2 exp(-a^2)/(1+exp(-2 a^2)),  a = d/lambda
 * Es: silicon-side normal field at the nearest semiconductor/insulator interface, d: distance to it.
 * Ec is raised and Ev lowered by dEg/2 (so Ec - Ev = Eg + dEg, matching ni_qm = ni exp(-dEg/(2 kT))), through the
 * per-node band offsets dEcStrain/dEvStrain that the drift-diffusion fluxes already use.  The shift is updated
 * self-consistently in an outer loop around each converged Newton solve (it changes slowly with the field).
 * Enabled with GENIUS_VANDORT=1; GENIUS_VANDORT_BETA (eV cm, 4.1e-8), GENIUS_VANDORT_LAMBDA (cm, 2.5e-7),
 * GENIUS_VANDORT_TOL (eV, 1e-3), GENIUS_VANDORT_MAXIT (8), GENIUS_VANDORT_MATERIALS (comma list, default "Si").
 * After the first update at a bias point the update is under-relaxed by 0.5: nodes next to heavily doped corners
 * otherwise wander at the ~1 meV level of Newton's relative convergence.
 *
 * (2026-12-02, audit G1) changes:
 *  - Es is the Si-side normal field E.n of the Si elements whose side lies on the insulator interface (side-length
 *    weighted at each interface node).  The former node least-squares gradient summed only the Si neighbours while
 *    its normal matrix also contained the oxide ghost neighbours, i.e. (A_si + A_ox)^-1 A_si grad(psi): |Es| was
 *    underestimated (mesh dependent, up to ~2x).  GENIUS_VANDORT_FIELD=lsq restores the old estimate for A/B checks.
 *  - d is the point-to-segment distance to the interface sides; Es is interpolated along the nearest side.
 *  - |Es|^(2/3) -> (Es^2 + E0^2)^(1/3), GENIUS_VANDORT_E0 (V/cm, 1e2): finite slope at flat band; at E0 the
 *    zero-field shift is K E0^(2/3) ~ 0.5 meV (< TOL), negligible above 1e4 V/cm.
 *  - the hard |net doping| > GENIUS_VANDORT_NMAX (1e19 cm-3) cut is a smooth taper 1/(1 + (N/NMAX)^4)
 *    (1e-4 change at NMAX/10, 1/2 at NMAX; nodes with taper < 1e-6 are not stored).
 *  - kT from the system temperature T_external (was 300 K).
 *  - if the outer loop reaches MAXIT without |change| < TOL, a "van Dort NOT CONVERGED" message is written and
 *    counted (summary at solver end); GENIUS_VANDORT_STRICT=1 also marks the solve SNES_DIVERGED_MAX_IT so the
 *    bias step is cut like any other divergence.
 *  - the state belongs to the solver (DDMSolverBase::_vandort), is released with band offsets restored in
 *    destroy_solver/~DDMSolverBase (no FVM_Node pointers survive a solver or a mesh change), and the shifts are
 *    reset to the last accepted bias point when snes_solve ends diverged (consistent with diverged_recovery()).
 *    Shifts of the previous solver are reused as a starting guess only (keyed by region and node id, same system
 *    and node count); the first update of every bias point replaces them in full (relax 1).
 *  - not done: dEc/dEv are not in the Newton Jacobian (non-local coupling through the surface field; the outer
 *    fixed point is kept).
 */
#include <set>
#include <cstdlib>
#include "simulation_region.h"
#include "semiconductor_region.h"

struct DDMVanDortState
{
  // sa/sb: mesh node ids of the nearest interface side point (the side may live on another processor)
  struct Node { FVM_Node * node; unsigned int sa; unsigned int sb; double t; double G; double base_c; double base_v; double shift; };
  // faces of the elements this processor owns (their field is computed here)
  struct Face { const Elem * elem; double n[3]; double w; std::vector<FVM_Node *> fnodes; };
  // every processor's faces, same order on all processors (2026-12-17, MPI): weight and node ids
  struct GFace { double w; std::vector<unsigned int> ids; };
  bool on; bool lsq; int strict; double beta, lambda, tol, e0, kT; int maxit; double where_x, where_y;
  unsigned int unconverged, solves;
  std::vector<Node> nodes;
  std::vector<Face> faces;
  std::vector<GFace> gfaces;
  // converged shifts of the last three DC sweep points (s.nodes order), newest first (2026-12-17)
  std::vector<double> hist[3];
  unsigned int n_hist = 0;
  // [begin, end) of each region's own sides in faces; gfaces holds the regions in the same order, each region's
  // sides gathered over all processors, so update must gather En region by region too (2026-12-17, audit G0.1)
  std::vector<std::pair<unsigned int, unsigned int> > franges;
  std::vector<FVM_Node *> surf;
  DDMVanDortState(): on(false), lsq(false), strict(0), beta(4.1e-8), lambda(2.5e-7), tol(1e-3), e0(1e2), kT(0.025852), maxit(8),
    where_x(0), where_y(0), unconverged(0), solves(0) {}
};

namespace
{
  // starting guess carried from one solver to the next (values only, no pointers) (2026-12-02, audit G1)
  struct VanDortWarm
  {
    const void * sys; unsigned int n_nodes;
    std::map<std::pair<unsigned int, unsigned int>, double> shift;
    VanDortWarm(): sys(0), n_nodes(0) {}
  };
  VanDortWarm & vandort_warm() { static VanDortWarm w; return w; }

  double env_or(const char * k, double d) { const char * v = getenv(k); return v ? atof(v) : d; }

  unsigned int count_nodes(SimulationSystem & system)
  {
    unsigned int n = 0;
    for(unsigned int r = 0; r < system.n_regions(); ++r) n += system.region(r)->n_node();
    return n;
  }

  DDMVanDortState * vandort_init(SimulationSystem & system)
  {
    DDMVanDortState * sp = new DDMVanDortState;
    DDMVanDortState & s = *sp;
    const char * on = getenv("GENIUS_VANDORT");
    s.on = on && atoi(on) != 0;
    if(!s.on) return sp;
    s.beta = env_or("GENIUS_VANDORT_BETA", 4.1e-8);
    s.lambda = env_or("GENIUS_VANDORT_LAMBDA", 2.5e-7);
    s.tol = env_or("GENIUS_VANDORT_TOL", 1e-3);
    s.maxit = (int)env_or("GENIUS_VANDORT_MAXIT", 8);
    s.e0 = env_or("GENIUS_VANDORT_E0", 1e2);
    s.strict = (int)env_or("GENIUS_VANDORT_STRICT", 0);
    s.lsq = getenv("GENIUS_VANDORT_FIELD") && std::string(getenv("GENIUS_VANDORT_FIELD")) == "lsq";
    if(s.lsq && Genius::n_processors() > 1)
    {
      MESSAGE << "van Dort QM: GENIUS_VANDORT_FIELD=lsq is serial only; using the Si-side normal field\n";
      RECORD();
      s.lsq = false;
    }
    s.kT = PhysicalUnit::kb * system.T_external() / PhysicalUnit::eV;
    std::string mats = getenv("GENIUS_VANDORT_MATERIALS") ? getenv("GENIUS_VANDORT_MATERIALS") : "Si";
    std::set<std::string> matset;
    for(std::string::size_type a = 0, b; a <= mats.size(); a = b + 1)
    { b = mats.find(',', a); if(b == std::string::npos) b = mats.size(); if(b > a) matset.insert(mats.substr(a, b - a)); }

    VanDortWarm & warm = vandort_warm();
    const bool use_warm = warm.sys == (const void *)&system && warm.n_nodes == count_nodes(system);

    const double cm = PhysicalUnit::cm;
    const double dmax = 5.0 * s.lambda * cm;
    // (2026-12-02) confinement matters only where the surface can deplete/invert; in degenerate S/D the corner
    // fields at silicide/spacer edges made the outer loop oscillate between neighbouring nodes (m62 CMOS161 PMOS
    // L = 2 um).  (2026-12-02, audit G1) smooth taper 1/(1+(N/NMAX)^4) instead of the hard cut at NMAX.
    const double nmax = env_or("GENIUS_VANDORT_NMAX", 1e19) * std::pow(cm, -3);
    unsigned int nreg = 0, nskip = 0, nwarm = 0;
    for(unsigned int r = 0; r < system.n_regions(); ++r)
    {
      SimulationRegion * region = system.region(r);
      if(region->type() != SemiconductorRegion || !matset.count(region->material())) continue;
      const SemiconductorSimulationRegion * sregion = dynamic_cast<const SemiconductorSimulationRegion *>(region);
      if(!sregion) continue;
      ++nreg;

      // interface sides of the Si elements (2026-12-02, audit G1)
      const unsigned int f0 = s.faces.size();
      std::set<FVM_Node *> surfset;
      for(SimulationRegion::const_element_iterator it = sregion->elements_begin(); it != sregion->elements_end(); ++it)
      {
        const Elem * elem = *it;
        // owned elements only: each side is counted once over all processors (2026-12-17, MPI)
        if(!elem->on_processor() || !sregion->is_elem_on_insulator_interface(elem)) continue;
        std::vector<unsigned int> sides;
        std::vector<SimulationRegion *> iregions;
        sregion->elem_on_insulator_interface(elem, sides, iregions);
        for(unsigned int k = 0; k < sides.size(); ++k)
        {
          DDMVanDortState::Face f;
          f.elem = elem;
          Point nrm = - elem->outside_unit_normal(sides[k]);     // into the semiconductor
          f.n[0] = nrm(0); f.n[1] = nrm(1); f.n[2] = nrm(2);
          AutoPtr<Elem> side = elem->build_side(sides[k], false);
          f.w = side->volume();
          for(unsigned int nd = 0; nd < elem->n_nodes(); ++nd)
            if(elem->is_node_on_side(nd, sides[k])) f.fnodes.push_back(elem->get_fvm_node(nd));
          if(f.fnodes.empty() || !(f.w > 0)) continue;
          for(unsigned int i = 0; i < f.fnodes.size(); ++i) surfset.insert(f.fnodes[i]);
          s.faces.push_back(f);
        }
      }
      s.surf.insert(s.surf.end(), surfset.begin(), surfset.end());
      s.franges.push_back(std::make_pair(f0, (unsigned int)s.faces.size()));

      // gather the sides of all processors: record = w, n_nodes, 4 ids, 4 x 3 coordinates (2026-12-17, MPI)
      const unsigned int REC = 2 + 4 + 12;
      std::vector<double> rec;
      for(unsigned int k = f0; k < s.faces.size(); ++k)
      {
        const DDMVanDortState::Face & f = s.faces[k];
        genius_assert(f.fnodes.size() <= 4);
        std::vector<double> r(REC, 0.0);
        r[0] = f.w; r[1] = f.fnodes.size();
        for(unsigned int i = 0; i < f.fnodes.size(); ++i)
        {
          const Node & q = *f.fnodes[i]->root_node();
          r[2 + i] = q.id();
          r[6 + 3*i] = q(0); r[7 + 3*i] = q(1); r[8 + 3*i] = q(2);
        }
        rec.insert(rec.end(), r.begin(), r.end());
      }
      Parallel::allgather(rec);
      const unsigned int g0 = s.gfaces.size();
      std::vector<std::vector<Point> > gpts;
      for(unsigned int k = 0; k + REC <= rec.size(); k += REC)
      {
        DDMVanDortState::GFace g;
        g.w = rec[k];
        std::vector<Point> pts;
        for(unsigned int i = 0; i < (unsigned int)rec[k+1]; ++i)
        {
          g.ids.push_back((unsigned int)rec[k+2+i]);
          pts.push_back(Point(rec[k+6+3*i], rec[k+7+3*i], rec[k+8+3*i]));
        }
        s.gfaces.push_back(g);
        gpts.push_back(pts);
      }

      for(SimulationRegion::local_node_iterator it = region->on_local_nodes_begin(); it != region->on_local_nodes_end(); ++it)
      {
        const Node & p = *(*it)->root_node();
        // nearest point on the interface sides: point-to-segment for 2-node sides, vertices otherwise
        const unsigned int none = invalid_uint;
        unsigned int sa = none, sb = none; double st = 0, bd = dmax;
        for(unsigned int k = g0; k < s.gfaces.size(); ++k)
        {
          const std::vector<unsigned int> & fn = s.gfaces[k].ids;
          const std::vector<Point> & fp = gpts[k - g0];
          if(fn.size() == 2)
          {
            const Point & a = fp[0]; const Point & b = fp[1];
            double ab[3] = { b(0)-a(0), b(1)-a(1), b(2)-a(2) }, ap[3] = { p(0)-a(0), p(1)-a(1), p(2)-a(2) };
            double l2 = ab[0]*ab[0] + ab[1]*ab[1] + ab[2]*ab[2];
            double t = l2 > 0 ? (ap[0]*ab[0] + ap[1]*ab[1] + ap[2]*ab[2]) / l2 : 0.0;
            t = std::max(0.0, std::min(1.0, t));
            double dx = ap[0] - t*ab[0], dy = ap[1] - t*ab[1], dz = ap[2] - t*ab[2];
            double d = std::sqrt(dx*dx + dy*dy + dz*dz);
            if(d < bd) { bd = d; sa = fn[0]; sb = fn[1]; st = t; }
          }
          else
          {
            for(unsigned int i = 0; i < fn.size(); ++i)
            {
              const Point & q = fp[i];
              double d = std::sqrt((p(0)-q(0))*(p(0)-q(0)) + (p(1)-q(1))*(p(1)-q(1)) + (p(2)-q(2))*(p(2)-q(2)));
              if(d < bd) { bd = d; sa = sb = fn[i]; st = 0.0; }
            }
          }
        }
        if(sa == none) continue;
        double nr = std::abs((*it)->node_data()->Net_doping()) / nmax;
        double taper = 1.0 / (1.0 + nr*nr*nr*nr);
        if(taper < 1e-6) { if((*it)->on_processor()) ++nskip; continue; }
        double a2 = (bd / (s.lambda * cm)) * (bd / (s.lambda * cm));
        DDMVanDortState::Node v;
        v.node = *it; v.sa = sa; v.sb = sb; v.t = st;
        v.G = taper * 2.0 * std::exp(-a2) / (1.0 + std::exp(-2.0 * a2));
        v.base_c = (*it)->node_data()->dEcStrain(); v.base_v = (*it)->node_data()->dEvStrain(); v.shift = 0.0;
        if(use_warm)
        {
          std::map<std::pair<unsigned int, unsigned int>, double>::const_iterator w =
            warm.shift.find(std::make_pair(r, (*it)->root_node()->id()));
          if(w != warm.shift.end())
          {
            v.shift = w->second; if((*it)->on_processor()) ++nwarm;
            v.node->node_data()->dEcStrain() = v.base_c + v.shift * PhysicalUnit::eV;
            v.node->node_data()->dEvStrain() = v.base_v - v.shift * PhysicalUnit::eV;
          }
        }
        s.nodes.push_back(v);
      }
    }
    // counts over all processors (owned nodes only) (2026-12-17, MPI)
    unsigned int n_surf = 0, n_qm = 0;
    for(unsigned int k = 0; k < s.surf.size(); ++k) if(s.surf[k]->on_processor()) ++n_surf;
    for(unsigned int k = 0; k < s.nodes.size(); ++k) if(s.nodes[k].node->on_processor()) ++n_qm;
    Parallel::sum(n_surf); Parallel::sum(n_qm); Parallel::sum(nskip); Parallel::sum(nwarm);
    MESSAGE << "van Dort QM: " << nreg << " region(s), " << n_surf << " interface nodes, " << s.gfaces.size()
            << " interface sides, " << n_qm << " nodes within " << 5.0 * s.lambda * 1e7 << " nm (" << nskip
            << " degenerate skipped, doping taper NMAX " << nmax / std::pow(cm, -3) << " cm-3), beta " << s.beta
            << " eV cm, lambda " << s.lambda * 1e7 << " nm, E0 " << s.e0 << " V/cm, kT " << s.kT << " eV, field "
            << (s.lsq ? "lsq (legacy)" : "Si-side normal") << ", " << nwarm << " warm-started\n";
    RECORD();
    return sp;
  }

  // update the shifts from the solution in x; returns the largest change (eV)
  double vandort_update(DDMVanDortState & s, Vec x, Vec lx, VecScatter scatter, double relax)
  {
    VecScatterBegin(scatter, x, lx, INSERT_VALUES, SCATTER_FORWARD);
    VecScatterEnd  (scatter, x, lx, INSERT_VALUES, SCATTER_FORWARD);
    PetscScalar * lxx;
    VecGetArray(lx, &lxx);
    const double Vcm = PhysicalUnit::V / PhysicalUnit::cm;
    std::map<unsigned int, double> field;     // V/cm, by mesh node id
    if(s.lsq)
    {
      // legacy node least-squares gradient (underestimates |Es|, kept only for A/B comparison)
      std::map<FVM_Node *, double> saved;
      for(unsigned int k = 0; k < s.surf.size(); ++k)
      {
        FVM_Node * n = s.surf[k];
        if(!saved.count(n)) { saved[n] = n->node_data()->psi(); n->node_data()->psi() = lxx[n->local_offset()]; }
        for(FVM_Node::fvm_neighbor_node_iterator it = n->neighbor_node_begin(); it != n->neighbor_node_end(); ++it)
        {
          FVM_Node * m = it->first;
          if(!saved.count(m)) { saved[m] = m->node_data()->psi(); m->node_data()->psi() = lxx[m->local_offset()]; }
        }
      }
      for(unsigned int k = 0; k < s.surf.size(); ++k)
        field[s.surf[k]->root_node()->id()] = s.surf[k]->gradient(POTENTIAL, false).size() / Vcm;
      for(std::map<FVM_Node *, double>::iterator it = saved.begin(); it != saved.end(); ++it)
        it->first->node_data()->psi() = it->second;
    }
    else
    {
      // Si-side normal field E.n of the interface elements, side-length weighted per node (2026-12-02, audit G1).
      // Each processor evaluates the sides of its own elements; the values are gathered in the order of
      // s.gfaces (2026-12-17, MPI).
      std::vector<double> En;
      for(unsigned int r = 0; r < s.franges.size(); ++r)
      {
        std::vector<double> Er;
        for(unsigned int k = s.franges[r].first; k < s.franges[r].second; ++k)
        {
          const DDMVanDortState::Face & f = s.faces[k];
          std::vector<PetscScalar> psi(f.elem->n_nodes());
          for(unsigned int nd = 0; nd < f.elem->n_nodes(); ++nd) psi[nd] = lxx[f.elem->get_fvm_node(nd)->local_offset()];
          VectorValue<PetscScalar> E = - f.elem->gradient(psi);
          Er.push_back(E(0)*f.n[0] + E(1)*f.n[1] + E(2)*f.n[2]);
        }
        Parallel::allgather(Er);    // same per-region order as the gfaces gather in vandort_init
        En.insert(En.end(), Er.begin(), Er.end());
      }
      genius_assert(En.size() == s.gfaces.size());
      std::map<unsigned int, std::pair<double, double> > acc;
      for(unsigned int k = 0; k < s.gfaces.size(); ++k)
      {
        const DDMVanDortState::GFace & g = s.gfaces[k];
        for(unsigned int i = 0; i < g.ids.size(); ++i)
        { std::pair<double, double> & a = acc[g.ids[i]]; a.first += g.w * En[k]; a.second += g.w; }
      }
      for(std::map<unsigned int, std::pair<double, double> >::iterator it = acc.begin(); it != acc.end(); ++it)
        field[it->first] = std::fabs(it->second.first / it->second.second) / Vcm;
    }
    VecRestoreArray(lx, &lxx);

    const double eps_si = 11.7 * 8.854187817e-14, q = 1.602176634e-19;   // F/cm, C
    const double K = 13.0 / 9.0 * s.beta * std::pow(eps_si / (q * 4.0 * s.kT), 1.0 / 3.0);      // eV (V/cm)^(-2/3)
    double dmax = 0;
    for(unsigned int k = 0; k < s.nodes.size(); ++k)
    {
      DDMVanDortState::Node & v = s.nodes[k];
      double Es = (1.0 - v.t) * field[v.sa] + v.t * field[v.sb];
      // Split total bandgap widening dEg symmetrically across Ec (+dEg/2) and Ev (-dEg/2)
      // so Ec - Ev = Eg + dEg, matching van Dort (1994) ni_qm = ni * exp(-dEg/(2 kT)).
      double shift = 0.5 * K * std::pow(Es*Es + s.e0*s.e0, 1.0 / 3.0) * v.G;    // eV (dEg/2 per band edge)
      shift = v.shift + relax * (shift - v.shift);
      if(std::fabs(shift - v.shift) > dmax)
      {
        dmax = std::fabs(shift - v.shift);
        s.where_x = (*v.node->root_node())(0) / PhysicalUnit::um; s.where_y = (*v.node->root_node())(1) / PhysicalUnit::um;
      }
      v.shift = shift;
      v.node->node_data()->dEcStrain() = v.base_c + shift * PhysicalUnit::eV;
      v.node->node_data()->dEvStrain() = v.base_v - shift * PhysicalUnit::eV;
    }
    // every processor must take the same outer-loop decision (2026-12-17, MPI)
    if(Genius::n_processors() > 1)
    {
      std::vector<double> w(3);
      w[0] = dmax; w[1] = s.where_x; w[2] = s.where_y;
      Parallel::allgather(w);
      for(unsigned int k = 0; k + 2 < w.size(); k += 3)
        if(w[k] >= dmax) { dmax = w[k]; s.where_x = w[k+1]; s.where_y = w[k+2]; }
    }
    return dmax;
  }

  void vandort_set_shifts(DDMVanDortState & s, const std::vector<double> & shifts)
  {
    for(unsigned int k = 0; k < s.nodes.size() && k < shifts.size(); ++k)
    {
      DDMVanDortState::Node & v = s.nodes[k];
      v.shift = shifts[k];
      v.node->node_data()->dEcStrain() = v.base_c + v.shift * PhysicalUnit::eV;
      v.node->node_data()->dEvStrain() = v.base_v - v.shift * PhysicalUnit::eV;
    }
  }
}


void DDMSolverBase::ksp_post_solve()
{
  KSPConvergedReason r;
  KSPGetConvergedReason(ksp, &r);
  if(r >= 0) return;
  // NaN/Inf already stops SNES (SNESCheckKSPSolve). A breakdown or the iteration limit leaves the best Krylov
  // iterate, a usable inexact step if it reduced the linear residual; anything else (PC failure, indefinite
  // PC/matrix, DTOL, ...) or no reduction gives no usable step: count it as the last allowed failure.
  PetscReal rn = 0;
  KSPGetResidualNorm(ksp, &rn);
  const bool usable = (r == KSP_DIVERGED_BREAKDOWN || r == KSP_DIVERGED_ITS) && rn < ksp_default_convergence.rnorm0();
  if(r == KSP_DIVERGED_NANORINF) return;
  if(usable)
  {
    MESSAGE << "------> linear solver " << KSPConvergedReasons[r] << " (residual " << ksp_default_convergence.rnorm0()
            << " -> " << rn << "): step taken\n";
  }
  else
  {
    PetscInt maxf;
    SNESGetMaxLinearSolveFailures(snes, &maxf);
    snes->numLinearSolveFailures = std::max(snes->numLinearSolveFailures, maxf - 1);
    MESSAGE << "------> linear solver " << KSPConvergedReasons[r] << " (residual " << ksp_default_convergence.rnorm0()
            << " -> " << rn << "): no usable step\n";
  }
  RECORD();
}


DDMSolverBase::~DDMSolverBase()
{
  vandort_release();
}


void DDMSolverBase::vandort_history_push()
{
  if(!_vandort || !_vandort->on) return;
  DDMVanDortState & s = *_vandort;
  s.hist[2].swap(s.hist[1]);
  s.hist[1].swap(s.hist[0]);
  s.hist[0].resize(s.nodes.size());
  for(unsigned int k = 0; k < s.nodes.size(); ++k) s.hist[0][k] = s.nodes[k].shift;
  s.n_hist = std::min(3u, s.n_hist + 1);
}


void DDMSolverBase::vandort_predict(PetscScalar w1, PetscScalar w2, PetscScalar w3, int order)
{
  if(!_vandort || !_vandort->on) return;
  DDMVanDortState & s = *_vandort;
  if((int)s.n_hist < order + 1) return;
  for(unsigned int i = 0; i <= (unsigned int)order; ++i)
    if(s.hist[i].size() != s.nodes.size()) return;
  std::vector<double> sh(s.nodes.size());
  for(unsigned int k = 0; k < s.nodes.size(); ++k)
  {
    double v = w1 * s.hist[0][k] + w2 * s.hist[1][k] + (order > 1 ? w3 * s.hist[2][k] : 0.0);
    sh[k] = std::max(0.0, v);
  }
  vandort_set_shifts(s, sh);
}


void DDMSolverBase::vandort_release()
{
  if(!_vandort) return;
  DDMVanDortState & s = *_vandort;
  if(s.on)
  {
    // keep the shifts as the next solver's starting guess, then restore the band offsets (2026-12-02, audit G1)
    VanDortWarm & warm = vandort_warm();
    warm.sys = (const void *)&_system;
    warm.n_nodes = count_nodes(_system);
    warm.shift.clear();
    std::map<const FVM_Node *, unsigned int> region_of;
    for(unsigned int r = 0; r < _system.n_regions(); ++r)
    {
      SimulationRegion * region = _system.region(r);
      for(SimulationRegion::local_node_iterator it = region->on_local_nodes_begin(); it != region->on_local_nodes_end(); ++it)
        region_of[*it] = r;
    }
    for(unsigned int k = 0; k < s.nodes.size(); ++k)
    {
      DDMVanDortState::Node & v = s.nodes[k];
      warm.shift[std::make_pair(region_of[v.node], v.node->root_node()->id())] = v.shift;
      v.node->node_data()->dEcStrain() = v.base_c;
      v.node->node_data()->dEvStrain() = v.base_v;
    }
    MESSAGE << "van Dort QM: " << s.solves << " outer loop(s), " << s.unconverged << " ended at MAXIT without reaching TOL"
            << (s.unconverged ? "  [van Dort NOT CONVERGED at some bias points]" : "") << "\n";
    RECORD();
  }
  delete _vandort;
  _vandort = 0;
}


void DDMSolverBase::snes_solve()
{
  START_LOG("snes_solve()", "DDMSolverBase");

  // van Dort state of this solver (2026-12-02, audit G1); shifts at entry = last accepted bias point
  if(!_vandort) _vandort = vandort_init(_system);
  std::vector<double> vandort_entry;
  if(_vandort->on)
    for(unsigned int k = 0; k < _vandort->nodes.size(); ++k) vandort_entry.push_back(_vandort->nodes[k].shift);

#if defined(HAVE_FENV_H)
  feclearexcept (FE_ALL_EXCEPT);
#endif
  // do snes solve
  SNESSolve ( snes, PETSC_NULL, x );

  // get the converged reason
  SNESConvergedReason reason;
  SNESGetConvergedReason ( snes,&reason );

  // if Line search failed, disable Line search
  if ( reason == SNES_DIVERGED_LINE_SEARCH || reason == SNES_DIVERGED_LOCAL_MIN )
  {
    MESSAGE <<"------> nonlinear solver " << SNESConvergedReasons[reason] <<". Disable Line Search.\n\n\n";
    RECORD();
#if PETSC_VERSION_GE(3,3,0)
    // remember the line search type and restore it after this bias point (was disabled for the rest of the
    // sweep after one failure) (2026-12-02, audit G5)
    SNESLineSearchType ls_type = 0;
    SNESLineSearchGetType(snesls, &ls_type);
    std::string ls_saved = ls_type ? ls_type : "";
    SNESLineSearchSetType(snesls, SNESLINESEARCHBASIC);
#else
    SNESLineSearchSet(snesls, SNESLineSearchNo,PETSC_NULL);
#endif
    this->diverged_recovery();
    SNESSolve ( snes, PETSC_NULL, x );
#if PETSC_VERSION_GE(3,3,0)
    if(!ls_saved.empty() && ls_saved != SNESLINESEARCHBASIC)
    {
      SNESLineSearchSetType(snesls, ls_saved.c_str());
      MESSAGE <<"------> line search " << ls_saved << " restored for the next solve.\n";
      RECORD();
    }
#endif
  }

  // van Dort: re-solve until the confinement shift is consistent with the field (outer fixed point)
  if(_vandort->on)
  {
    DDMVanDortState & vs = *_vandort;
    SNESGetConvergedReason ( snes,&reason );
    bool converged = false;
    int it = 0;
    if(reason > 0) ++vs.solves;
    for(; it < vs.maxit && reason > 0; ++it)
    {
      double d = vandort_update(vs, x, lx, scatter, it == 0 ? 1.0 : 0.5);
      MESSAGE << "------> van Dort update " << it << ": max shift change " << d * 1e3 << " meV at ("
              << vs.where_x << ", " << vs.where_y << ") um\n";
      RECORD();
      if(d < vs.tol) { converged = true; break; }
      SNESSolve ( snes, PETSC_NULL, x );
      SNESGetConvergedReason ( snes,&reason );
    }
    // (2026-12-02, audit G1) do not accept an unconverged outer loop silently
    if(reason > 0 && !converged)
    {
      ++vs.unconverged;
      MESSAGE << "------> van Dort NOT CONVERGED: " << vs.maxit << " outer iterations without max shift change < "
              << vs.tol * 1e3 << " meV" << (vs.strict ? "; GENIUS_VANDORT_STRICT: solve marked SNES_DIVERGED_MAX_IT" : "; accepted (set GENIUS_VANDORT_STRICT=1 to reject)") << "\n";
      RECORD();
      if(vs.strict)
      {
        SNESSetConvergedReason(snes, SNES_DIVERGED_MAX_IT);
        reason = SNES_DIVERGED_MAX_IT;
      }
    }
    // diverged: the caller restores the previous solution (diverged_recovery), so restore its shifts too
    if(reason <= 0) vandort_set_shifts(vs, vandort_entry);
  }

#if defined(HAVE_FENV_H)
  feclearexcept (FE_ALL_EXCEPT);
#endif

  STOP_LOG("snes_solve()", "DDMSolverBase");
}


/* ----------------------------------------------------------------------------
 * compute equilibrium state
 * all the stimulate source(s) are set to zero. time step set to inf
 */
int DDMSolverBase::solve_equ()
{
  MESSAGE<<"Compute equilibrium\n";
  RECORD();

  // set electrode with transient time 0 value of stimulate source(s)
  _system.get_electrical_source()->update ( 0 );
  // set all the electrode to ground
  _system.get_bcs()->all_electrode_ground();

  // not time dependent
  SolverSpecify::tran_histroy = false;
  SolverSpecify::TimeDependent = false;
  SolverSpecify::dt = 1e100;
  SolverSpecify::clock = 0.0;

  // call pre_solve_process
  this->pre_solve_process();

  // here call Petsc to solve the nonlinear equations
  snes_solve();

  // get the converged reason
  SNESConvergedReason reason;
  SNESGetConvergedReason ( snes, &reason );

  // linear solver iteration
  PetscInt lits;
  SNESGetLinearSolveIterations(snes, &lits);

  // print convergence/divergence reason
  {
    MESSAGE
    <<"--------------------------------------------------------------------------------\n"
    <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
    RECORD();
  }

  // ok, converged
  if(reason >0)
  {
    // call post_solve_process
    this->post_solve_process();
    return 0;
  }

  // not converged
  return 1;
}



/* ----------------------------------------------------------------------------
 * compute steadystate
 * all the stimulate source(s) are set with transient time 0 value. time step set to inf
 */
int DDMSolverBase::solve_steadystate()
{
  MESSAGE<<"Compute steady-state\n";
  RECORD();

  // set electrode with transient time 0 value of stimulate source(s)
  _system.get_electrical_source()->update ( 0 );
  _system.get_field_source()->update ( 0 );

  // not time dependent
  SolverSpecify::tran_histroy = false;
  SolverSpecify::TimeDependent = false;
  SolverSpecify::dt = 1e100;
  SolverSpecify::clock = 0.0;

  if(SolverSpecify::PseudoTimeMethod)
    return snes_solve_pseudo_time_step();

  // call pre_solve_process
  this->pre_solve_process();

  // here call Petsc to solve the nonlinear equations
  snes_solve();

  // get the converged reason
  SNESConvergedReason reason;
  SNESGetConvergedReason ( snes, &reason );

  // linear solver iteration
  PetscInt lits;
  SNESGetLinearSolveIterations(snes, &lits);

  // print convergence/divergence reason
  {
    MESSAGE <<"--------------------------------------------------------------------------------\n"
            <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
    RECORD();
  }

  // ok, converged
  if(reason >0)
  {
    // call post_solve_process
    this->post_solve_process();
    return 0;
  }

  // not converged
  return 1;

}



/* ----------------------------------------------------------------------------
 * compute dcsweep, sweep V or I for one electrode and get the device IV curve.
 * stimulate source(s) for other electrode are set with transient time 0 value.
 * time step set to inf
 */
int DDMSolverBase::solve_dcsweep()
{
  int ierr = 0;

  // set electrode with transient time 0 value of stimulate source(s)
  _system.get_electrical_source()->update ( 0 );

  // not time dependent
  SolverSpecify::TimeDependent = false;
  SolverSpecify::dt = 1e100;
  SolverSpecify::clock = 0.0;


  // output DC Scan information
  if ( SolverSpecify::Electrode_VScan.size() )
  {

    MESSAGE
    <<"DC voltage scan from "  <<SolverSpecify::VStart/PhysicalUnit::V
    <<" step "                 <<SolverSpecify::VStep/PhysicalUnit::V
    <<" to "                   <<SolverSpecify::VStop/PhysicalUnit::V
    <<'\n';
    RECORD();
  }
  else
  {
    MESSAGE
    <<"DC current scan from " << SolverSpecify::IStart/PhysicalUnit::A
    <<" step "                << SolverSpecify::IStep/PhysicalUnit::A
    <<" to "                  << SolverSpecify::IStop/PhysicalUnit::A
    <<'\n';
    RECORD();
  }


  PetscInt total_lits = 0;

  // voltage scan
  if ( SolverSpecify::Electrode_VScan.size() )
  {
    // the current vscan voltage
    PetscScalar Vscan = SolverSpecify::VStart;

    // the current vscan step
    PetscScalar VStep = SolverSpecify::VStep;

    // saved solutions and vscan values for solution projection.
    Vec xs1, xs2, xs3;
    // log-density and van Dort shift projection (2026-12-17, audit G1.4); GENIUS_PREDICT_LEGACY=1: densities
    // projected linearly, shifts not projected
    const bool predict_log = !(getenv("GENIUS_PREDICT_LEGACY") && atoi(getenv("GENIUS_PREDICT_LEGACY")));
    PetscScalar Vs1=Vscan, Vs2=Vscan, Vs3=Vscan;
    std::stack<PetscScalar> V_retry;
    VecDuplicate ( x,&xs1 );
    VecDuplicate ( x,&xs2 );
    VecDuplicate ( x,&xs3 );

    // main loop
    for ( SolverSpecify::DC_Cycles=0;  (Vscan*SolverSpecify::VStep) <= SolverSpecify::VStop*SolverSpecify::VStep* ( 1.0+1e-7 ); )
    {
      // show current vscan value
      MESSAGE << "DC Scan: V("  << SolverSpecify::Electrode_VScan[0];
      for ( unsigned int i=1; i<SolverSpecify::Electrode_VScan.size(); i++ )
        MESSAGE << ", "  << SolverSpecify::Electrode_VScan[i];
      MESSAGE << ") = "  << Vscan/PhysicalUnit::V  <<" V" << '\n'
      <<"--------------------------------------------------------------------------------\n";
      RECORD();

      // set current vscan voltage to corresponding electrode
      _system.get_electrical_source()->assign_voltage_to ( SolverSpecify::Electrode_VScan, Vscan );
      _system.get_field_source()->update ( 0, SolverSpecify::SourceCoupled );
      SolverSpecify::Electrode_VScan_Voltage = Vscan;

      // call pre_solve_process
      if ( SolverSpecify::DC_Cycles == 0 )
        this->pre_solve_process();
      else
        this->pre_solve_process ( false );

      // here call Petsc to solve the nonlinear equations
      snes_solve();

      // get the converged reason
      SNESConvergedReason reason;
      SNESGetConvergedReason ( snes,&reason );

      // linear solver iteration
      PetscInt lits;
      SNESGetLinearSolveIterations(snes, &lits);
      total_lits += lits;

      if ( reason>0 ) //ok, converged.
      {

        // call post_solve_process
        this->post_solve_process();

        SolverSpecify::DC_Cycles++;

        // save solution for linear/quadratic projection
        Vs3=Vs2;
        Vs2=Vs1;
        Vs1=Vscan;

        VecCopy ( xs2,xs3 );
        VecCopy ( xs1,xs2 );
        VecCopy ( x,xs1 );
        vandort_history_push();

        if ( V_retry.empty() )
        {
          // add vstep to current voltage
          Vscan += VStep;
        }
        else
        {
          // pop
          Vscan = V_retry.top();
          V_retry.pop();
        }

        if ( fabs ( Vscan-SolverSpecify::VStop ) <1e-10 )
          Vscan=SolverSpecify::VStop;

        // if v step small than VStepMax, mult by factor of 1.1
        if ( fabs ( VStep ) < fabs ( SolverSpecify::VStepMax ) )  VStep *= 1.1;


        // however, for last step, we force V equal to VStop
        if ( (Vscan*SolverSpecify::VStep) > SolverSpecify::VStop*SolverSpecify::VStep &&
             (Vscan*SolverSpecify::VStep) < ( SolverSpecify::VStop + VStep - 1e-10*VStep ) *SolverSpecify::VStep
           )
          Vscan = SolverSpecify::VStop;


        MESSAGE
        <<"--------------------------------------------------------------------------------\n"
        <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
        RECORD();
      }
      else // oh, diverged... reduce step and try again
      {

        if(reason == SNES_DIVERGED_LINEAR_SOLVE)
        {
          KSPConvergedReason ksp_reason;
          KSPGetConvergedReason ( ksp, &ksp_reason );
          MESSAGE <<"------> linear solver "<<KSPConvergedReasons[ksp_reason];
        }
        else
          MESSAGE <<"------> nonlinear solver "<<SNESConvergedReasons[reason];

        // failed in the first step, we didn't know how to set the scan bias
        if ( SolverSpecify::DC_Cycles == 0 )
        {
          MESSAGE <<". Failed in the first step.\n\n\n";
          RECORD();
          ierr = 1;
          break;
        }

        if ( V_retry.size() >=8 )
        {
          MESSAGE <<". Too many failed steps, give up tring.\n\n\n";
          RECORD();
          ierr=1;
          break;
        }

        MESSAGE <<", do recovery...\n\n\n"; RECORD();

        // load previous result into solution vector
        this->diverged_recovery();

        // reduce step by a factor of 2
        V_retry.push ( Vscan );
        Vscan= ( Vscan+Vs1 ) /2.0;

      }

      if ( SolverSpecify::Predict )
      {
        PetscScalar hn = Vscan-Vs1;
        PetscScalar hn1 = Vs1-Vs2;
        PetscScalar hn2 = Vs2-Vs3;

        if ( SolverSpecify::DC_Cycles>=3 )
        {
          // quadradic projection
          PetscScalar cn=hn* ( hn+2*hn1+hn2 ) / ( hn1* ( hn1+hn2 ) );
          PetscScalar cn1=-hn* ( hn+hn1+hn2 ) / ( hn1*hn2 );
          PetscScalar cn2=hn* ( hn+hn1 ) / ( hn2* ( hn1+hn2 ) );

          VecAXPY ( x,cn,xs1 );
          VecAXPY ( x,cn1,xs2 );
          VecAXPY ( x,cn2,xs3 );
          if(predict_log) { this->projection_log_density ( x,xs1,xs2,xs3,1.0+cn,cn1,cn2 ); vandort_predict(1.0+cn,cn1,cn2,2); }
          this->projection_positive_density_check ( x,xs1 );
        }
        else if ( SolverSpecify::DC_Cycles>=2 )
        {
          // linear projection
          VecAXPY ( x, hn/hn1,xs1 );
          VecAXPY ( x,-hn/hn1,xs2 );
          if(predict_log) { this->projection_log_density ( x,xs1,xs2,xs3,1.0+hn/hn1,-hn/hn1,0.0 ); vandort_predict(1.0+hn/hn1,-hn/hn1,0.0,1); }
          this->projection_positive_density_check ( x,xs1 );
        }
      }
    }

    VecDestroy ( PetscDestroyObject(xs1) );
    VecDestroy ( PetscDestroyObject(xs2) );
    VecDestroy ( PetscDestroyObject(xs3) );

  }



  // current scan
  if ( SolverSpecify::Electrode_IScan.size() )
  {
    // iscan current
    PetscScalar Iscan = SolverSpecify::IStart;

    // iscan step
    PetscScalar IStep = SolverSpecify::IStep;

    // saved solutions and iscan values for solution projection.
    Vec xs1, xs2, xs3;
    PetscScalar Is1=Iscan, Is2=Iscan, Is3=Iscan;
    std::stack<PetscScalar> I_retry;
    VecDuplicate ( x,&xs1 );
    VecDuplicate ( x,&xs2 );
    VecDuplicate ( x,&xs3 );

    // main loop
    for ( SolverSpecify::DC_Cycles=0;  (Iscan*SolverSpecify::IStep) <= SolverSpecify::IStop*SolverSpecify::IStep* ( 1.0+1e-7 ); )
    {
      // show current iscan value
      MESSAGE << "DC Scan: I("  << SolverSpecify::Electrode_IScan[0];
      for ( unsigned int i=1; i<SolverSpecify::Electrode_IScan.size(); i++ )
        MESSAGE << ", "  << SolverSpecify::Electrode_IScan[i];
      MESSAGE << ") = "  << Iscan/PhysicalUnit::A  <<" A" << '\n'
      <<"--------------------------------------------------------------------------------\n";
      RECORD();

      // set iscan current to corresponding electrode
      _system.get_electrical_source()->assign_current_to ( SolverSpecify::Electrode_IScan, Iscan );
      _system.get_field_source()->update ( 0, SolverSpecify::SourceCoupled );
      SolverSpecify::Electrode_IScan_Current = Iscan;

      // call pre_solve_process
      if ( SolverSpecify::DC_Cycles == 0 )
        this->pre_solve_process();
      else
        this->pre_solve_process ( false );

      snes_solve();
      // get the converged reason
      SNESConvergedReason reason;
      SNESGetConvergedReason ( snes,&reason );

      // linear solver iteration
      PetscInt lits;
      SNESGetLinearSolveIterations(snes, &lits);
      total_lits += lits;

      if ( reason>0 ) //ok, converged.
      {

        // call post_solve_process
        this->post_solve_process();

        SolverSpecify::DC_Cycles++;

        // save solution for linear/quadratic projection
        Is3=Is2;
        Is2=Is1;
        Is1=Iscan;

        VecCopy ( xs2,xs3 );
        VecCopy ( xs1,xs2 );
        VecCopy ( x,xs1 );

        if ( I_retry.empty() )
        {
          // add vstep to current voltage
          Iscan += IStep;
        }
        else
        {
          // pop
          Iscan = I_retry.top();
          I_retry.pop();
        }

        if ( fabs ( Iscan-SolverSpecify::IStop ) <1e-10 )
          Iscan=SolverSpecify::IStop;

        // if I step small than IStepMax, mult by factor of 1.1
        if ( fabs ( IStep ) < fabs ( SolverSpecify::IStepMax ) )  IStep *= 1.1;


        // however, for last step, we force I equal to IStop
        if ( (Iscan*SolverSpecify::IStep) > SolverSpecify::IStop*SolverSpecify::IStep &&
             (Iscan*SolverSpecify::IStep) < ( SolverSpecify::IStop + IStep - 1e-10*IStep ) *SolverSpecify::IStep
           )
          Iscan = SolverSpecify::IStop;

        MESSAGE
        <<"--------------------------------------------------------------------------------\n"
        <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
        RECORD();
      }
      else // oh, diverged... reduce step and try again
      {
        if(reason == SNES_DIVERGED_LINEAR_SOLVE)
        {
          KSPConvergedReason ksp_reason;
          KSPGetConvergedReason ( ksp, &ksp_reason );
          MESSAGE <<"------> linear solver "<<KSPConvergedReasons[ksp_reason];
        }
        else
          MESSAGE <<"------> nonlinear solver "<<SNESConvergedReasons[reason];

        if ( SolverSpecify::DC_Cycles == 0 )
        {
          MESSAGE <<". Failed in the first step.\n\n\n";
          RECORD();
          ierr = 1;
          break;
        }
        if ( I_retry.size() >=8 )
        {
          MESSAGE <<". Too many failed steps, give up tring.\n\n\n";
          RECORD();
          ierr = 1;
          break;
        }

        MESSAGE <<", do recovery...\n\n\n"; RECORD();

        // load previous result into solution vector
        this->diverged_recovery();

        // reduce step by a factor of 2
        I_retry.push ( Iscan );
        Iscan= ( Iscan+Is1 ) /2.0;


      }

      if ( SolverSpecify::Predict )
      {
        PetscScalar hn = Iscan-Is1;
        PetscScalar hn1 = Is1-Is2;
        PetscScalar hn2 = Is2-Is3;

        if ( SolverSpecify::DC_Cycles>=3 )
        {
          // quadradic projection
          PetscScalar cn=hn* ( hn+2*hn1+hn2 ) / ( hn1* ( hn1+hn2 ) );
          PetscScalar cn1=-hn* ( hn+hn1+hn2 ) / ( hn1*hn2 );
          PetscScalar cn2=hn* ( hn+hn1 ) / ( hn2* ( hn1+hn2 ) );

          VecAXPY ( x,cn,xs1 );
          VecAXPY ( x,cn1,xs2 );
          VecAXPY ( x,cn2,xs3 );
          this->projection_positive_density_check ( x,xs1 );
        }
        else if ( SolverSpecify::DC_Cycles>=2 )
        {
          // linear projection
          VecAXPY ( x, hn/hn1,xs1 );
          VecAXPY ( x,-hn/hn1,xs2 );
          this->projection_positive_density_check ( x,xs1 );
        }
      }
    }

    VecDestroy ( PetscDestroyObject(xs1) );
    VecDestroy ( PetscDestroyObject(xs2) );
    VecDestroy ( PetscDestroyObject(xs3) );
  }


  SolverSpecify::tran_histroy = false;

  return ierr;
}


int DDMSolverBase::solve_op()
{
  int ierr = 0;

  // set electrode with transient time 0 value of stimulate source(s)
  _system.get_field_source()->update ( 0 );

  // not time dependent
  SolverSpecify::TimeDependent = false;
  SolverSpecify::dt = 1e100;
  SolverSpecify::clock = 0.0;

  _system.get_electrical_source()->save_bc_source_state();

  const double dtao_init_potential = SolverSpecify::PseudoTimeStepPotential;
  const double dtao_init_carrier =  SolverSpecify::PseudoTimeStepCarrier;
  const double dtao_init_metal =  SolverSpecify::PseudoTimeStepMetal;

  // set sigma to a pseudo value for CMOS device
  if(SolverSpecify::PseudoTimeMethod && SolverSpecify::PseudoTimeCMOS)
  {
    const double sigma = sqrt(SolverSpecify::PseudoTimeCMOSCap/SolverSpecify::PseudoTimeCMOSRes/SolverSpecify::PseudoTimeCMOSTime)/SolverSpecify::PseudoTimeCMOSLambda;

    for(unsigned int n=0; n<_system.n_regions(); n++)
    {
      SimulationRegion * region = _system.region(n);
      if( region->type() == MetalRegion )
      {
        MetalSimulationRegion * resistance_region = dynamic_cast<MetalSimulationRegion *>(region);
        resistance_region->find_low_resistance_solderpad();
        if( !resistance_region->connect_to_low_resistance_solderpad() )
        {
          region->set_conductance(sigma);
        }
      }
    }
  }

  // time step counter
  int t_cycles=0;
  // diverged counter
  int diverged_retry=0;

  const double ramp_steps = _system.get_electrical_source()->steps_by_limiter(SolverSpecify::VStepMax, SolverSpecify::IStepMax, 0.0);
  double step = 1.0;
  double dstep = 1.0;
  // the main loop of transient solver.
  do
  {
    if(SolverSpecify::PseudoTimeMethod)
    {
      MESSAGE <<"Op Step PseudoTime "<< step <<" of "<< static_cast<int>(ramp_steps) << '\n'
              <<"--------------------------------------------------------------------------------\n";
      RECORD();
    }
    else
    {
      MESSAGE <<"Op Step "<< step <<" of "<< static_cast<int>(ramp_steps) << '\n'
          <<"--------------------------------------------------------------------------------\n";
      RECORD();
    }

    //update sources to current step
    _system.get_electrical_source()->rampup(step/ramp_steps, 0.0);

    //we do solve here!

    // call pre_solve_process
    if ( t_cycles == 0 )
      this->pre_solve_process();
    else
      this->pre_solve_process ( false );

    snes_solve();
    // get the converged reason
    SNESConvergedReason reason;
    SNESGetConvergedReason ( snes,&reason );

    // linear solver iteration
    PetscInt lits;
    SNESGetLinearSolveIterations(snes, &lits);

    //nonlinear solution diverged? try to do recovery
    if ( reason<0 )
    {
      // increase diverged_retry
      diverged_retry++;

      if ( diverged_retry >= 8 ) //failed 8 times, stop tring
      {
        MESSAGE<<"------> Too many failed steps, give up tring.\n\n\n"; RECORD();
        ierr = 1;
        break;
      }

      if(reason == SNES_DIVERGED_LINEAR_SOLVE)
      {
        KSPConvergedReason ksp_reason;
        KSPGetConvergedReason ( ksp, &ksp_reason );
        MESSAGE <<"------> linear solver "<<KSPConvergedReasons[ksp_reason]<<", do recovery...\n\n\n"; RECORD();
      }
      else
      {
        MESSAGE <<"------> nonlinear solver "<<SNESConvergedReasons[reason]<<", do recovery...\n\n\n"; RECORD();
      }

      // reduce time step by a factor of two, also set clock to next
      SolverSpecify::PseudoTimeStepPotential /= 2.0;
      SolverSpecify::PseudoTimeStepCarrier /= 2.0;
      SolverSpecify::PseudoTimeStepMetal /= 2.0;

      dstep /= 2.0;
      step -= dstep;

      // load previous result into solution vector
      this->diverged_recovery();
      goto Predict;
    }

    MESSAGE<<"--------------------------------------------------------------------------------\n"
           <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
    RECORD();


    // clear the counter
    diverged_retry = 0;

    // time step counter ++
    t_cycles++;

    // call post_solve_process
    this->post_solve_process();

    // set next pseudo time step
    if(dstep < 1.0)
      dstep = std::min(1.5*dstep, 1.0);

    step += dstep;

    //make sure we can terminat at ramp_final_time, the relative error should less than 1e-10.
    if ( step > ramp_steps && step < ( ramp_steps + (1 - 1e-10)*dstep) )
    {
      dstep -= step - ramp_steps;
      step = ramp_steps;
    }

    Predict: continue;

  }while ( step < ramp_steps +0.5*dstep );


  if(SolverSpecify::PseudoTimeMethod && SolverSpecify::OpToSteady)
  {
    MESSAGE <<"Drive device to steady state..."<<"\n\n\n";
    RECORD();

    _system.get_electrical_source()->update ( 0 );
    SolverSpecify::PseudoTimeTolRelax = 1e7;
    snes_solve_pseudo_time_step();
  }


  if(SolverSpecify::PseudoTimeMethod && SolverSpecify::PseudoTimeCMOS)
  {
    for(unsigned int n=0; n<_system.n_regions(); n++)
    {
      SimulationRegion * region = _system.region(n);
      if( region->type() == MetalRegion )
      {
        MetalSimulationRegion * resistance_region = dynamic_cast<MetalSimulationRegion *>(region);
        region->set_conductance(resistance_region->material()->basic->Conductance());
      }
    }

    if(SolverSpecify::OpToSteady)
    {
      MESSAGE <<"Recover metal region of CMOS device..."<<"\n\n\n";
      RECORD();

      SolverSpecify::PseudoTimeTolRelax = 1e8;
      snes_solve_pseudo_time_step();
    }
  }


  // restore pseudo parameters
  SolverSpecify::PseudoTimeStepPotential = dtao_init_potential;
  SolverSpecify::PseudoTimeStepCarrier = dtao_init_carrier;
  SolverSpecify::PseudoTimeStepMetal = dtao_init_metal;


  SolverSpecify::tran_histroy = false;

  return ierr;
}




/**
 * create ksp solver for trace mode
 */
void DDMSolverBase::solve_iv_trace_begin()
{
  VecDuplicate(x, &pdI_pdx);
  VecDuplicate(x, &pdF_pdV);
  VecDuplicate(x, &pdx_pdV);

  // build special linear solver contex
  {
    PetscErrorCode ierr;

    ierr = KSPCreate(PETSC_COMM_WORLD, &kspc); genius_assert(!ierr);

    ierr = KSPGetPC(kspc, &pcc); genius_assert(!ierr);

    if(Genius::n_processors()>1)
    {
#if defined(PETSC_HAVE_SUPERLU_DIST) || defined(PETSC_HAVE_MUMPS)
      ierr = KSPSetType(kspc, KSPPREONLY); genius_assert(!ierr);
      ierr = PCSetType(pcc, PCLU); genius_assert(!ierr);
#ifdef PETSC_HAVE_MUMPS
      ierr = PCFactorSetMatSolverPackage (pcc, "mumps"); genius_assert(!ierr);
#else
      ierr = PCFactorSetMatSolverPackage (pcc, "superlu_dist"); genius_assert(!ierr);
#endif
#else
      // no parallel LU solver? we have to use krylov method for parallel!
      ierr = KSPSetType(kspc, KSPBCGS); genius_assert(!ierr);
      ierr = PCSetType(pcc, PCASM); genius_assert(!ierr);
#endif
    }
    else
    {
      ierr = KSPSetType(kspc, KSPPREONLY); genius_assert(!ierr);
      ierr = PCSetType(pcc, PCLU); genius_assert(!ierr);
#ifdef PETSC_HAVE_MUMPS
      ierr = PCFactorSetMatSolverPackage (pcc, "mumps"); genius_assert(!ierr);
#endif
    }

#if PETSC_VERSION_GE(3,5,0)
      ierr = KSPSetOperators(kspc, J, J);genius_assert(!ierr);
#else
      ierr = KSPSetOperators(kspc, J, J, SAME_NONZERO_PATTERN);genius_assert(!ierr);
#endif
  }
}


/**
 * destroy ksp solver for trace mode
 */
void DDMSolverBase::solve_iv_trace_end()
{
  KSPDestroy(PetscDestroyObject(kspc));
  VecDestroy(PetscDestroyObject(pdI_pdx));
  VecDestroy(PetscDestroyObject(pdF_pdV));
  VecDestroy(PetscDestroyObject(pdx_pdV));
}



/* ----------------------------------------------------------------------------
 * DDMSolverBase::solve_iv_trace:  This function use continuation method to trace
 * IV curve automatically
 *
 * The contact is driven through a load resistor, Vapp = P + Rload*I, whose load line is kept across the curve:
 * where the curve is flat this is a voltage drive, where it is steep a current drive. The curve's slope is taken
 * with the voltage in units of Vref and the current in units of the present |I| (at most Iref):
 *   g = Vref/|I| * dI/dV  (= Vref * dln|I|/dV),   Rload = (Vref/|I|)^2 * dI/dV.
 * So the load line takes over where the current starts to run away (avalanche breakdown, whose current rises as
 * 1/(BV - P)) also at picoamperes. With a fixed current unit the drive was still a plain voltage there, a step could
 * pass BV, and beyond BV a voltage drive has a second, unphysical solution with a small (even reversed) current.
 */
int DDMSolverBase::solve_iv_trace()
{
  int         error=0;
  int         first_step=1;

  const double PI = 3.14159265358979323846264338327950;
  const double degree = PI/180.0;

  PetscScalar I=0;
  PetscScalar dI_dV;

  std::string electrode_trace = SolverSpecify::Electrode_VScan[0];
  BoundaryCondition * bc_trace = _system.get_bcs()->get_bc(electrode_trace);
  PetscScalar R_bak = bc_trace->ext_circuit()->serial_resistance();

  // the current vscan voltage
  PetscScalar V = SolverSpecify::VStart;
  // set current vscan voltage to corresponding electrode
  _system.get_electrical_source()->assign_voltage_to ( electrode_trace, V );

  // the current vscan step
  PetscScalar VStep = SolverSpecify::VStep;
  PetscScalar VStepFactor = 1.0;

  // the current potential of vscan electrode
  PetscScalar Potential = bc_trace->ext_circuit()->potential();

  // load resistance: the installed one, and the one for the next step
  PetscScalar Rload=0;
  PetscScalar Rload_new=0;

  // units of the curve's slope
  const PetscScalar Vref = PhysicalUnit::V;
  const PetscScalar Iref = 1e-5*PhysicalUnit::A;
  const PetscScalar Ifloor = 1e-18*PhysicalUnit::A;
  const PetscScalar Inoise = 1e-9*PhysicalUnit::A;    // below it a negative dI/dV on a flat curve is leakage noise

  // slope of the curve (dimensionless) at the last accepted point and at the new one, and as angles
  PetscScalar g=0;
  PetscScalar g_new=0;
  PetscScalar slope=0;
  PetscScalar slope_new=0;
  PetscScalar slope_chord;

  // a step's current may grow by this factor at most; steps rejected in a row before a point is taken anyway
  const PetscScalar growth_max = 3.0;
  const int reject_max = 8;
  int rejected = 0;

  // set electrode with transient time 0 value of stimulate source(s)
  _system.get_electrical_source()->update ( 0 );
  _system.get_field_source()->update ( 0 );

  // not time dependent
  SolverSpecify::TimeDependent = false;
  SolverSpecify::dt = 1e100;
  SolverSpecify::clock = 0.0;

  solve_iv_trace_begin();

  // output TRACE information
  MESSAGE<<"IV automatically trace by continuation method\n"; RECORD();

  // initial condition check
  bc_trace->ext_circuit()->set_serial_resistance(Rload);

  // call pre_solve_process
  this->pre_solve_process();
  // here call Petsc to solve the nonlinear equations
  snes_solve();

  // get the converged reason
  SNESConvergedReason reason;
  SNESGetConvergedReason ( snes, &reason );

  // linear solver iteration
  PetscInt lits;
  SNESGetLinearSolveIterations(snes, &lits);

  if(reason<0)
  {
    MESSAGE<<"I can't get convergence even at initial point, need a better initial condition.\n\n"; RECORD();
    error = 1;
    goto trace_end;
  }



  MESSAGE
      <<"--------------------------------------------------------------------------------\n"
      <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
  RECORD();

  // call post_solve_process
  this->post_solve_process();

  I = bc_trace->ext_circuit()->current();
  Potential = bc_trace->ext_circuit()->potential();

  //loop here
  while(Potential*SolverSpecify::VStep < SolverSpecify::VStop*SolverSpecify::VStep && fabs(I)<SolverSpecify::IStop)
  {
    // the last accepted point
    const PetscScalar I_old = I;
    const PetscScalar P_old = Potential;

    // for last Rload, increase VStep
    int recovery=0;
    do
    {
      V += VStep;
      bc_trace->ext_circuit()->Vapp() =  V;

      MESSAGE << "Trace "<< electrode_trace <<" for VTrace=" << V << "(V), V=" << Potential << "(V)\n"; RECORD();

      this->pre_solve_process(false);
      snes_solve();

      SNESGetConvergedReason(snes,&reason);
      if(reason<0)
      {
        MESSAGE<<"--------------------------------------------------------------------------------\n"
               <<"I can't get convergence at this step, do recovery...\n\n\n";
        RECORD();

        this->diverged_recovery();
        V -= VStep;
        VStep/=2;
        recovery++;
      }
      if(recovery>8)
      {
        MESSAGE<<"------>  Too many failed steps, give up tring.\n\n\n";RECORD();
        error = 1;
        goto trace_end;
      }
      SNESGetLinearSolveIterations(snes, &lits);
    }
    while(reason<0);

    MESSAGE
        <<"--------------------------------------------------------------------------------\n"
        <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
    RECORD();


    // for the new bias point, recompute slope
    // calculate the dynamic resistance of IV curve by different approximation
    this->set_trace_electrode(bc_trace);
    // -dF/dV of the contact's equations is the Jacobian's column of the electrode potential: the same for every contact,
    // with Boltzmann or Fermi statistics, and scaled row by row like the matrix. The electrode's own row stays zero.
    {
      const PetscInt electrode = bc_trace->global_offset();
      const bool owner = Genius::is_last_processor();
      Vec unit;
      VecDuplicate(x, &unit);
      VecZeroEntries(unit);
      if(owner) VecSetValue(unit, electrode, 1.0, INSERT_VALUES);
      VecAssemblyBegin(unit);
      VecAssemblyEnd(unit);
      MatMult(J, unit, pdF_pdV);
      VecScale(pdF_pdV, -1.0);
      if(owner) VecSetValue(pdF_pdV, electrode, 0.0, INSERT_VALUES);
      VecAssemblyBegin(pdF_pdV);
      VecAssemblyEnd(pdF_pdV);
      VecDestroy(PetscDestroyObject(unit));
    }

#if PETSC_VERSION_GE(3,5,0)
    KSPSetOperators(kspc, J, J);
#else
    KSPSetOperators(kspc, J, J, SAME_NONZERO_PATTERN);
#endif
    KSPSolve(kspc, pdF_pdV, pdx_pdV); // KSPSolve(ksp, b, x)
    VecDot(pdI_pdx, pdx_pdV, &dI_dV);

    // the slope of the curve and the load line across it
    {
      I = bc_trace->ext_circuit()->current();
      Parallel::sum(I);
      Potential = bc_trace->ext_circuit()->potential();

      const PetscScalar Iunit = std::min(std::max(std::abs(I), Ifloor), Iref);
      PetscScalar conductance = dI_dV;
      if (std::abs(I) < Inoise && conductance > 0.0)
      {
        // At leakage currents dI_dV may be rounding noise. A step raises the current growth_max times at most, so the
        // tangent of a real curve is not steeper than about 3 times the slope between the last two points.
        const PetscScalar secant = Potential != P_old ? std::max(0.0, (I-I_old)/(Potential-P_old)) : 0.0;
        if (conductance > 4.0*secant) conductance = secant;
      }
      if (std::abs(I) < Iref && conductance > 0.0)
        // only the rise above that of a resistor counts: a leakage current starting from 0 V needs no load
        conductance = std::max(0.0, conductance - (Potential != 0.0 ? std::abs(I/Potential) : conductance));
      if (std::abs(I) < Inoise && conductance < 0.0 && std::abs(slope) < 60*degree)
        conductance = 0.0;
      g_new = Vref/Iunit*conductance;
      Rload_new = Vref/Iunit*g_new;
      slope_new = atan(g_new);
    }

    // does the point continue the curve? If not, go back and halve the step
    std::string reject;
    bool flip_vstep = false;
    VStepFactor = 1.0;
    if(!first_step)
    {
      const bool rising = std::abs(Potential) > std::abs(P_old) && Potential*P_old >= 0.0;
      if(rising && std::abs(I_old) > Ifloor && (I*I_old < 0.0 || std::abs(I) < 0.5*std::abs(I_old)))
        reject = "The current falls with rising voltage (breakdown passed?)";
      else if(rising && std::abs(I_old) > Ifloor && P_old != 0.0 &&
              std::abs(I) > growth_max*std::abs(Potential/P_old)*std::abs(I_old))
        reject = "The current rises too quickly";

      PetscScalar angle=fabs(slope-slope_new);
      if(angle>90*degree) angle=PI-angle;

      if(std::abs(I) < Inoise) VStepFactor=2.0;   // the slope of a leakage current is noisy: its growth limits the step
      else if(angle<1*degree)  VStepFactor=2.0;   // slope change less than 1 degree
      else if(angle<5*degree)  VStepFactor=1.5;   // slope change less than 5 degree
      else if(angle<10*degree) VStepFactor=1.0;   // slope change less than 10 degree, but greater than 5  degree
      else if(angle<15*degree) VStepFactor=0.5;   // slope change less than 15 degree, but greater than 10 degree
      else                                        // slope greater than 15 degree, reject this solution
      {
        VStepFactor=0.5;
        if(reject.empty()) reject = "Slope of IV curve changes too quickly";
      }

      if(reject.empty() && g*g_new<0) //the sign is changed: a turning point
      {
        slope_chord = atan(Vref/std::min(std::max(std::abs(I), Ifloor), Iref)*(I-I_old)/(Potential-P_old));

        //for vertical turning point
        if(fabs(slope)>60*degree && fabs(slope_new)>60*degree &&
            ((slope_chord*slope>0 && fabs(slope_chord)>fabs(slope)) || (slope_chord*slope_new>0 && fabs(slope_chord)>fabs(slope_new))))
          flip_vstep = true;
        //otherwise it must be a horizontal turning point
        else if(!(fabs(slope)<30*degree && fabs(slope_new)<30*degree &&
            ((slope_chord*slope>0 && fabs(slope_chord)<fabs(slope)) || (slope_chord*slope_new>0 && fabs(slope_chord)<fabs(slope_new)))))
          reject = "Trace slope sign changed sharply";
      }
    }

    if(!reject.empty() && rejected < reject_max)
    {
      MESSAGE<<reject<<", do recovery...\n\n"; RECORD();
      this->diverged_recovery();
      V -= VStep;
      VStep /= 2;
      I = I_old;
      Potential = P_old;
      rejected++;
      continue;
    }
    if(!reject.empty())
    {
      MESSAGE<<"Warning: "<<reject<<", also in "<<reject_max<<" times halved steps; the point at V="
             <<Potential/PhysicalUnit::V<<"(V) is kept.\n\n"; RECORD();
      if(g_new < 0.0 && !flip_vstep)
      {
        g_new = std::abs(g_new);
        Rload_new = std::abs(Rload_new);
        slope_new = atan(g_new);
      }
    }
    rejected = 0;

    // ok, update solutions
    this->post_solve_process();
    if (flip_vstep)
      VStep = -VStep;

    VStep *= VStepFactor;

    // since Rload will be changed, we should change bias voltage to meet the truncation point.
    V += I*(Rload_new-Rload);
    bc_trace->ext_circuit()->set_serial_resistance(Rload_new);
    bc_trace->ext_circuit()->Vapp() = V;

    Rload = Rload_new;
    slope = slope_new;
    g     = g_new;


    // limit the VStep so neither |dV_dev| nor |dI| exceeds VStepMax / IStepMax, nor the current its growth per step
    {
      const double denom = 1.0 + std::abs(Rload * dI_dV);
      if (SolverSpecify::VStepMax > 0.0)
      {
        const double max_vstep = SolverSpecify::VStepMax * denom;
        if (std::abs(VStep) > max_vstep)
          VStep = (VStep >= 0.0 ? 1.0 : -1.0) * max_vstep;
      }
      if (g > 0.0)
      {
        const double max_vstep_g = 0.8*std::log(growth_max) * Vref/g * denom;
        if (std::abs(VStep) > max_vstep_g)
          VStep = (VStep >= 0.0 ? 1.0 : -1.0) * max_vstep_g;
      }
      if (SolverSpecify::IStepMax > 0.0 && std::abs(dI_dV) > 1e-30)
      {
        const double max_vstep_i = SolverSpecify::IStepMax * denom / std::abs(dI_dV);
        if (std::abs(VStep) > max_vstep_i)
          VStep = (VStep >= 0.0 ? 1.0 : -1.0) * max_vstep_i;
      }
    }

    first_step=0;
  }



trace_end:
  bc_trace->ext_circuit()->set_serial_resistance(R_bak);
  solve_iv_trace_end();


  SolverSpecify::tran_histroy = false;

  return error;

}


/*----------------------------------------------------------------------------
 * transient simulation!
 */
int DDMSolverBase::solve_transient()
{
  int ierr = 0;

  // init aux vectors used in transient simulation
  VecDuplicate ( x, &x_n );
  VecDuplicate ( x, &x_n1 );
  VecDuplicate ( x, &x_n2 );
  VecDuplicate ( x, &xp );
  VecDuplicate ( x, &LTE );

  // time dependent
  SolverSpecify::TimeDependent = true;

  // if BDF2 scheme is used, we should set SolverSpecify::BDF2_LowerOrder flag to true
  if ( SolverSpecify::TS_type==SolverSpecify::BDF2 )
    SolverSpecify::BDF2_LowerOrder = true;

  // we have a previous dc solution
  if(!SolverSpecify::tran_histroy)
  {
    _system.get_electrical_source()->update ( SolverSpecify::TStart );
    for(unsigned int b=0; b<_system.get_bcs()->n_bcs(); b++)
    {
      BoundaryCondition * bc = _system.get_bcs()->get_bc(b);
      if(bc && bc->is_electrode())
        bc->ext_circuit()->tran_op_init();
    }
  }

  // transient simulation clock
  SolverSpecify::clock = SolverSpecify::TStart + SolverSpecify::TStep;

  // for the first step, dt equals TStep
  SolverSpecify::dt = SolverSpecify::TStep;

  MESSAGE<<"Transient compute from "<<SolverSpecify::TStart/s*1e12
      <<" ps step "<<SolverSpecify::TStep/s*1e12
      <<" ps to "  <<SolverSpecify::TStop/s*1e12<<" ps"
  <<'\n';
  RECORD();

  // diverged counter
  int diverged_retry=0;

  // auto time step counter
  int autostep_retry=0;

  // time step counter
  SolverSpecify::T_Cycles=0;

  double dt_dynamic_factor = 1.0;

  std::deque<double> time_step_success;
  double average_time_step = SolverSpecify::dt;
  // the main loop of transient solver.
  do
  {
    MESSAGE
    <<"t = "<<SolverSpecify::clock/s*1e12<<" ps, "<< "dt = " << SolverSpecify::dt/s*1e12 <<" ps"<< '\n'
    <<"--------------------------------------------------------------------------------\n";
    RECORD();

    //update sources to current clock
    _system.get_electrical_source()->update ( SolverSpecify::clock );
    _system.get_field_source()->update ( SolverSpecify::clock, SolverSpecify::SourceCoupled );
    //we do solve here!

    // call pre_solve_process
    if ( SolverSpecify::T_Cycles == 0 )
      this->pre_solve_process();
    else
      this->pre_solve_process ( false );

    snes_solve();
    // get the converged reason
    SNESConvergedReason reason;
    SNESGetConvergedReason ( snes,&reason );


    // linear solver iteration
    PetscInt lits;
    SNESGetLinearSolveIterations(snes, &lits);

    //nonlinear solution diverged? try to do recovery
    if ( reason<0 )
    {
      // increase diverged_retry
      diverged_retry++;

      if ( diverged_retry >= 8 ) //failed 8 times, stop tring
      {
        MESSAGE
        <<"------> Too many failed steps, give up tring.\n\n\n";
        RECORD();
        ierr = 1;
        break;
      }


      if(reason == SNES_DIVERGED_LINEAR_SOLVE)
      {
        KSPConvergedReason ksp_reason;
        KSPGetConvergedReason ( ksp, &ksp_reason );
        MESSAGE <<"------> linear solver "<<KSPConvergedReasons[ksp_reason]<<", do recovery...\n\n\n"; RECORD();
      }
      else
      {
        MESSAGE <<"------> nonlinear solver "<<SNESConvergedReasons[reason]<<", do recovery...\n\n\n"; RECORD();
      }

      // reduce time step by a factor of two, also set clock to next
      SolverSpecify::dt /= 2.0;
      SolverSpecify::clock -= SolverSpecify::dt;

      if ( SolverSpecify::clock < SolverSpecify::TStart )
        SolverSpecify::clock = SolverSpecify::TStart;

      // load previous result into solution vector
      this->diverged_recovery();
      goto Predict;
    }

    //ok, nonlinear solution converged.

    dt_dynamic_factor = 1.0;

    //do LTE estimation and auto time step control
    if ( SolverSpecify::AutoStep &&
         ( ( SolverSpecify::TS_type==SolverSpecify::BDF1 && SolverSpecify::T_Cycles>=2 ) ||
           ( SolverSpecify::TS_type==SolverSpecify::BDF2 && SolverSpecify::T_Cycles>=3 ) ) )
    {
      PetscReal r = this->LTE_norm() + 1e-10;

      if ( SolverSpecify::TS_type==SolverSpecify::BDF1 )
        r = std::pow ( r, PetscReal ( -1.0/2 ) );
      else if ( SolverSpecify::TS_type==SolverSpecify::BDF2 )
      {
        if(SolverSpecify::BDF2_LowerOrder)
          r = std::pow ( r, PetscReal ( -1.0/2 ) );
        else
          r = std::pow ( r, PetscReal ( -1.0/3 ) );
      }

      // when r<0.9, reject this solution
      if ( SolverSpecify::RejectStep && r<0.9 && SolverSpecify::dt > SolverSpecify::TStepMin )
      {
        // clear the counter
        diverged_retry = 0;
        autostep_retry++;

        MESSAGE<<"------> Local truncation error too large, time step rejected...\n\n\n";
        RECORD();

        // reduce time step by a factor of 0.9*r
        SolverSpecify::clock -= SolverSpecify::dt;
        PetscScalar hn  = SolverSpecify::dt;           // here dt is the current time step
        SolverSpecify::dt *= 0.9*r;
        SolverSpecify::clock += SolverSpecify::dt;
        PetscScalar hn_new = SolverSpecify::dt;           // next time step

        // use linear interpolation to predict solution x at next time step
        VecScale ( x, hn_new/hn );
        VecAXPY ( x, 1-hn_new/hn,  x_n );
        this->projection_positive_density_check ( x, x_n );

        continue;
      }
      else      // accept this solution
      {
        // set next time step
        if( autostep_retry || diverged_retry)
        {
          if ( r > 1.0 )
            dt_dynamic_factor = 1.0;
          else
            dt_dynamic_factor = std::min(r, 0.9);
          autostep_retry = 0;
          diverged_retry = 0;
        }
        else
        {
          if ( r > 1.0 )
            dt_dynamic_factor = 1.0 + log10(r);
          else
            dt_dynamic_factor = std::min(r, 0.9);
        }
      }
    }
    else // auto time step control not used
    {
      // set next time step
      if ( fabs ( SolverSpecify::dt ) < fabs ( SolverSpecify::TStep ) )
        dt_dynamic_factor = 1.1;
    }


    MESSAGE
        <<"--------------------------------------------------------------------------------\n"
        <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
    RECORD();


    // call post_solve_process
    this->post_solve_process();

    time_step_success.push_back(SolverSpecify::dt);
    if(time_step_success.size()>5) time_step_success.pop_front();
    average_time_step = std::accumulate(time_step_success.begin(), time_step_success.end(), 0.0)/time_step_success.size();

    // clear the counter
    diverged_retry = 0;

    // time step counter ++
    SolverSpecify::T_Cycles++;

    // save time step information
    SolverSpecify::dt_last_last = SolverSpecify::dt_last;
    SolverSpecify::dt_last = SolverSpecify::dt;

    // prepare for next time step
    SolverSpecify::dt *= dt_dynamic_factor;

    // limit the time step by 200% of average time step in previous 5 steps
    SolverSpecify::dt = std::min(2.0*average_time_step, SolverSpecify::dt);

    // limit the max time step by TStepMin/TStepMax
    if ( SolverSpecify::dt < SolverSpecify::TStepMin )
      SolverSpecify::dt = SolverSpecify::TStepMin;
    if ( SolverSpecify::TStepMax>0 && SolverSpecify::dt > SolverSpecify::TStepMax )
      SolverSpecify::dt = SolverSpecify::TStepMax;

    // limit time step by changes of external source, i.e. max allowed changes of vsource
    SolverSpecify::dt = _system.get_electrical_source()->limit_dt(SolverSpecify::clock, SolverSpecify::dt, SolverSpecify::TStepMin, SolverSpecify::VStepMax, SolverSpecify::IStepMax);

    // limit time step by field source
    SolverSpecify::dt = _system.get_field_source()->limit_dt(SolverSpecify::clock, SolverSpecify::dt, SolverSpecify::TStepMin);

    // set clock to next time step
    SolverSpecify::clock += SolverSpecify::dt;

    // make sure we can terminat near TStop, the relative error should less than 1e-10.
    if ( SolverSpecify::clock > SolverSpecify::TStop && SolverSpecify::clock < ( SolverSpecify::TStop + SolverSpecify::dt - 1e-10*SolverSpecify::dt ) )
    {
      SolverSpecify::dt -= SolverSpecify::clock - SolverSpecify::TStop;
      SolverSpecify::clock = SolverSpecify::TStop;
    }


    //check if BDF2 can be used?
    if ( SolverSpecify::TS_type==SolverSpecify::BDF2 )
      SolverSpecify::BDF2_LowerOrder = this->BDF2_positive_defined();

    // use by auto step control and predict
    if( SolverSpecify::AutoStep  || SolverSpecify::Predict )
    {
      VecCopy ( x_n1, x_n2 );
      VecCopy ( x_n, x_n1 );
      VecCopy ( x, x_n );
    }

  Predict:

    // predict next solution
    if ( SolverSpecify::Predict )
    {
      PetscScalar hn  = SolverSpecify::dt;           // here dt is the next time step
      PetscScalar hn1 = SolverSpecify::dt_last;      // time step n-1
      PetscScalar hn2 = SolverSpecify::dt_last_last; // time step n-2

      if ( SolverSpecify::TS_type == SolverSpecify::BDF1 && SolverSpecify::T_Cycles>=2)
      {
        VecZeroEntries ( x );
        // use linear interpolation to predict solution x
        VecAXPY ( x, 1+hn/hn1, x_n );
        VecAXPY ( x, -hn/hn1,  x_n1 );
        this->projection_positive_density_check ( x, x_n );
      }
      if ( SolverSpecify::TS_type == SolverSpecify::BDF2 && SolverSpecify::T_Cycles>=3)
      {
        VecZeroEntries ( x );

        if(SolverSpecify::BDF2_LowerOrder)
        {
          // use linear interpolation to predict solution x
          VecAXPY ( x, 1+hn/hn1, x_n );
          VecAXPY ( x, -hn/hn1,  x_n1 );
          this->projection_positive_density_check ( x, x_n );
        }
        else
        {
          // use second order polynomial to predict solution x
          PetscScalar cn  = 1+hn* ( hn+2*hn1+hn2 ) / ( hn1* ( hn1+hn2 ) );
          PetscScalar cn1 = -hn* ( hn+hn1+hn2 ) / ( hn1*hn2 );
          PetscScalar cn2 = hn* ( hn+hn1 ) / ( hn2* ( hn1+hn2 ) );

          VecAXPY ( x, cn,  x_n );
          VecAXPY ( x, cn1, x_n1 );
          VecAXPY ( x, cn2, x_n2 );
          this->projection_positive_density_check ( x, x_n );
        }
      }
    }

  }
  while ( SolverSpecify::clock < SolverSpecify::TStop+0.5*SolverSpecify::dt );

  // free aux vectors
  VecDestroy ( PetscDestroyObject(x_n) );
  VecDestroy ( PetscDestroyObject(x_n1) );
  VecDestroy ( PetscDestroyObject(x_n2) );
  VecDestroy ( PetscDestroyObject(xp) );
  VecDestroy ( PetscDestroyObject(LTE) );


  SolverSpecify::tran_histroy = true;

  return ierr;
}



int DDMSolverBase::snes_solve_pseudo_time_step()
{
  int ierr= 0;

  // diverged counter
  int diverged_retry=0;


  for(int k=1; k<=SolverSpecify::PseudoTimeSteps; k++)
  {
    MESSAGE <<"PseudoTime Step "<< k <<'\n'
            <<"--------------------------------------------------------------------------------\n";
    RECORD();

    // call pre_solve_process
    if ( SolverSpecify::T_Cycles == 0 )
      this->pre_solve_process();
    else
      this->pre_solve_process ( false );

    snes_solve();
    // get the converged reason
    SNESConvergedReason reason;
    SNESGetConvergedReason ( snes,&reason );

    // linear solver iteration
    PetscInt lits;
    SNESGetLinearSolveIterations(snes, &lits);

    if ( reason<0 )
    {
      // increase diverged_retry
      diverged_retry++;

      if ( diverged_retry >= 8 ) //failed 8 times, stop tring
      {
        MESSAGE<<"------> Too many failed steps, give up tring.\n\n\n"; RECORD();
        ierr = 1;
        break;
      }


      if(reason == SNES_DIVERGED_LINEAR_SOLVE)
      {
        KSPConvergedReason ksp_reason;
        KSPGetConvergedReason ( ksp, &ksp_reason );
        MESSAGE <<"------> linear solver "<<KSPConvergedReasons[ksp_reason]<<", do recovery...\n\n\n"; RECORD();
      }
      else
      {
        MESSAGE <<"------> nonlinear solver "<<SNESConvergedReasons[reason]<<", do recovery...\n\n\n"; RECORD();
      }
      SolverSpecify::PseudoTimeStepPotential /= 2.0;
      SolverSpecify::PseudoTimeStepCarrier /= 2.0;
      SolverSpecify::PseudoTimeStepMetal /= 2.0;
      this->diverged_recovery();
      continue;
    }

    MESSAGE <<"--------------------------------------------------------------------------------\n"
            <<"      "<<SNESConvergedReasons[reason]<<", total linear iteration " << lits << "\n\n\n";
    RECORD();


    // check for convergence of pseudo time method
    if( this->pseudo_time_step_convergence_test() )
    {
      this->post_solve_process();
      break;
    }

    // call post_solve_process
    this->post_solve_process();

    if(diverged_retry == 0)
    {
      // set next pseudo time step
      if(SolverSpecify::PseudoTimeStepPotential < SolverSpecify::PseudoTimeStepMax)
        SolverSpecify::PseudoTimeStepPotential *= 2.0;
      if(SolverSpecify::PseudoTimeStepCarrier < SolverSpecify::PseudoTimeStepMax)
        SolverSpecify::PseudoTimeStepCarrier *= 2.0;
      if(SolverSpecify::PseudoTimeStepMetal < SolverSpecify::PseudoTimeStepMax)
        SolverSpecify::PseudoTimeStepMetal *= 2.0;
    }

    // do predict
  }


  return ierr;
}




/*------------------------------------------------------------------
 * snes convergence criteria
 */
#if PETSC_VERSION_LT(3, 6, 0)
  #if PETSC_VERSION_LE(3, 2, 0)
    #include "private/snesimpl.h"
    #define SNES_CONVERGED_SNORM_RELATIVE  SNES_CONVERGED_PNORM_RELATIVE
  #else
    #include "petsc-private/snesimpl.h"
  #endif
#endif

#if PETSC_VERSION_GE(3, 6, 0)
  #include <petsc/private/snesimpl.h>
#endif

void DDMSolverBase::petsc_snes_convergence_test ( PetscInt its, PetscReal , PetscReal pnorm, PetscReal fnorm, SNESConvergedReason *reason )
{
  // update error norm
  this->error_norm();

  *reason = SNES_CONVERGED_ITERATING;

  // update norm of the step just taken (none yet at its 0): gates the Eisenstat-Walker linear tolerance
  last_pnorm = its ? pnorm : std::numeric_limits<PetscReal>::max();

  // the first iteration
  if ( !its )
  {
    snes->ttol = fnorm*snes->rtol;

    MESSAGE<<" "<<" n ";
    MESSAGE<<"| Eq(V) | "<<"| Eq(n) | "<<"| Eq(p) | ";
    MESSAGE<<"| Eq(T) | ";
    if(this->solver_type() == SolverSpecify::DENSITY_GRADIENT)
    {
      MESSAGE<<"|Eq(Qn)|  ";
      MESSAGE<<"|Eq(Qp)|  ";
    }
    else
    {
      MESSAGE<<"|Eq(Tn)|  ";
      MESSAGE<<"|Eq(Tp)|  ";
    }
    MESSAGE<<"|Eq(BC)|  ";
    MESSAGE<<"Lg(dx)"<<'\n';
    MESSAGE<<"--------------------------------------------------------------------------------\n";
    RECORD();

    functions_norm[0] = poisson_norm;
    functions_norm[1] = elec_continuity_norm;
    functions_norm[2] = hole_continuity_norm;
    functions_norm[3] = heat_equation_norm;
    functions_norm[4] = elec_energy_equation_norm;
    functions_norm[5] = hole_energy_equation_norm;
    functions_norm[6] = elec_quantum_equation_norm;
    functions_norm[7] = hole_quantum_equation_norm;
    functions_norm[8] = electrode_norm;
  }

  unsigned int dim = this->system().dim();
  double z_width = (dim == 2 ? 1.0*um : 1.0);
  if(dim == 2)
  {
    poisson_norm         *= z_width;
    elec_continuity_norm *= z_width;
    hole_continuity_norm *= z_width;
    heat_equation_norm   *= z_width;
    elec_energy_equation_norm *= z_width;
    hole_energy_equation_norm *= z_width;
    elec_quantum_equation_norm *= z_width;
    hole_quantum_equation_norm *= z_width;
  }

  double  toler_relax = SolverSpecify::toler_relax;
  if(its)
  {
    //toler_relax = std::max(SolverSpecify::toler_relax, 1.0/(pnorm+1e-6));
  }
  bool  poisson_conv               = poisson_norm               < toler_relax*SolverSpecify::poisson_abs_toler;
  bool  elec_continuity_conv       = elec_continuity_norm       < toler_relax*SolverSpecify::elec_continuity_abs_toler;
  bool  hole_continuity_conv       = hole_continuity_norm       < toler_relax*SolverSpecify::hole_continuity_abs_toler;
  bool  electrode_conv             = electrode_norm             < toler_relax*SolverSpecify::electrode_abs_toler;
  bool  heat_equation_conv         = heat_equation_norm         < toler_relax*SolverSpecify::heat_equation_abs_toler;
  bool  elec_energy_equation_conv  = elec_energy_equation_norm  < toler_relax*SolverSpecify::elec_energy_abs_toler;
  bool  hole_energy_equation_conv  = hole_energy_equation_norm  < toler_relax*SolverSpecify::hole_energy_abs_toler;
  bool  elec_quantum_equation_conv = elec_quantum_equation_norm < toler_relax*SolverSpecify::elec_quantum_abs_toler;
  bool  hole_quantum_equation_conv = hole_quantum_equation_norm < toler_relax*SolverSpecify::hole_quantum_abs_toler;

  bool conv = poisson_conv         &&
              elec_continuity_conv &&
              hole_continuity_conv &&
              electrode_conv       &&
              heat_equation_conv   &&
              elec_energy_equation_conv &&
              hole_energy_equation_conv &&
              elec_quantum_equation_conv &&
              hole_quantum_equation_conv;


  bool abs_conv =  poisson_norm               < SolverSpecify::poisson_abs_toler         &&
                   elec_continuity_norm       < SolverSpecify::elec_continuity_abs_toler &&
                   hole_continuity_norm       < SolverSpecify::hole_continuity_abs_toler &&
                   electrode_norm             < SolverSpecify::electrode_abs_toler       &&
                   heat_equation_norm         < SolverSpecify::heat_equation_abs_toler   &&
                   elec_energy_equation_norm  < SolverSpecify::elec_energy_abs_toler     &&
                   hole_energy_equation_norm  < SolverSpecify::hole_energy_abs_toler     &&
                   elec_quantum_equation_norm < SolverSpecify::elec_quantum_abs_toler    &&
                   hole_quantum_equation_norm < SolverSpecify::hole_quantum_abs_toler;

  bool div = pnorm > 1e5 ||
             poisson_norm > SolverSpecify::divergence_factor*SolverSpecify::poisson_abs_toler ||
             elec_continuity_norm > SolverSpecify::divergence_factor*SolverSpecify::elec_continuity_abs_toler ||
             hole_continuity_norm > SolverSpecify::divergence_factor*SolverSpecify::hole_continuity_abs_toler ||
             electrode_norm       > SolverSpecify::divergence_factor*SolverSpecify::electrode_abs_toler;


#ifdef WINDOWS
  MESSAGE.precision ( 1 );
#else
  MESSAGE.precision ( 2 );
#endif

  MESSAGE<< std::setw(3) << its << " " ;
  MESSAGE<< std::scientific;
  MESSAGE<< poisson_norm/C              << (poisson_conv ? "* " : "  ");
  MESSAGE<< elec_continuity_norm/A      << (elec_continuity_conv ? "* " : "  ");
  MESSAGE<< hole_continuity_norm/A      << (hole_continuity_conv ? "* " : "  ");
  MESSAGE<< heat_equation_norm/W        << (heat_equation_conv ? "* " : "  ");
  if(this->solver_type() == SolverSpecify::DENSITY_GRADIENT)
  {
    MESSAGE<< elec_quantum_equation_norm/W << (elec_quantum_equation_conv ? "* " : "  ");
    MESSAGE<< hole_quantum_equation_norm/W << (hole_quantum_equation_conv ? "* " : "  ");
  }
  else
  {
    MESSAGE<< elec_energy_equation_norm/W << (elec_energy_equation_conv ? "* " : "  ");
    MESSAGE<< hole_energy_equation_norm/W << (hole_energy_equation_conv ? "* " : "  ");
  }
  MESSAGE<< electrode_norm/A            << (electrode_conv ? "* " : "  ");
  MESSAGE<< std::fixed << std::setw(4) << (pnorm==0.0 ? -std::numeric_limits<PetscScalar>::infinity():log10(pnorm))
         << (pnorm < SolverSpecify::relative_toler ? "*" : " ") << "\n" ;
  RECORD();
  MESSAGE.precision ( 6 );
  MESSAGE<< std::scientific;


  // check for NaN (Not a Number)
  if ( fnorm != fnorm )
  {
    *reason = SNES_DIVERGED_FNORM_NAN;
  }
  else if ( snes->nfuncs >= snes->max_funcs )
  {
    *reason = SNES_DIVERGED_FUNCTION_COUNT;
  }
  else if (its > 4 && div)
  {
    *reason = SNES_DIVERGED_FUNCTION_DOMAIN;
  }

  if ( *reason == SNES_CONVERGED_ITERATING )
  {
    // special treatment in PseudoTimeMethod
    if(SolverSpecify::PseudoTimeMethod == true)
    {
      // in pseudo time method mode, should always do newton step at least once
      if(!its) goto end;

      if(pnorm <= SolverSpecify::PseudoTimeMethodRXTol &&
         (poisson_norm <= SolverSpecify::PseudoTimeMethodRFTol*functions_norm[0] )&&
         (elec_continuity_norm <= SolverSpecify::PseudoTimeMethodRFTol*functions_norm[1] )&&
         (hole_continuity_norm <= SolverSpecify::PseudoTimeMethodRFTol*functions_norm[2] )&&
         (heat_equation_norm <= SolverSpecify::PseudoTimeMethodRFTol*functions_norm[3] ) &&
         (elec_energy_equation_norm <= SolverSpecify::PseudoTimeMethodRFTol*functions_norm[4] ) &&
         (elec_energy_equation_norm <= SolverSpecify::PseudoTimeMethodRFTol*functions_norm[5] ) &&
         (electrode_norm <= SolverSpecify::PseudoTimeMethodRFTol*functions_norm[6] || electrode_conv ) )
      {
        *reason = SNES_CONVERGED_SNORM_RELATIVE;
        goto end;
      }
    }

    if( fnorm<snes->abstol )
    {
      *reason = SNES_CONVERGED_FNORM_ABS;
    }
    else
    {
      // check for absolute convergence
      if ( its && abs_conv )
      {
        *reason = SNES_CONVERGED_FNORM_ABS;
      }
      else if ( std::abs(fnorm-function_norm)/fnorm <=  SolverSpecify::snes_rtol  && conv )
      {
        *reason = SNES_CONVERGED_FNORM_RELATIVE;
      }
      // check for relative convergence, should have at least one iteration here
      else if ( its && pnorm < SolverSpecify::relative_toler && conv)
      {
        *reason = SNES_CONVERGED_SNORM_RELATIVE;
      }
    }
  }

  end:

  // record function norm of this iteration
  function_norm = fnorm;
  // record iteration
  nonlinear_iteration = its;

  return;
}



/*------------------------------------------------------------------
 * ksp convergence criteria
 */
void DDMSolverBase::petsc_ksp_convergence_test ( PetscInt its, PetscReal rnorm, KSPConvergedReason* reason )
{

  // iteration limit from create_solver or -ksp_max_it; no longer reset here (audit G0.4)
  PetscInt kspit;
  {
    PetscReal r, a, d;
    KSPGetTolerances(ksp, &r, &a, &d, &kspit);
  }
  // at the first iteration of each solve, take the rtol PETSc set for it
  // (Eisenstat-Walker when enabled); later calls must not reset it to ksp_rtol
  if(its == 0)
  {
    PetscBool ew = PETSC_FALSE;
    SNESKSPGetUseEW(snes, &ew);
    PetscReal r, a, d; PetscInt m;
    KSPGetTolerances(ksp, &r, &a, &d, &m);
    // only in Newton's local phase: a loose solve of a large (damped) step stalls the equilibrium solve
    ksp_rtol_solve = (ew && last_pnorm < SolverSpecify::ksp_ew_gate) ? std::max(r, (PetscReal)SolverSpecify::ksp_rtol)
                                                                       : SolverSpecify::ksp_rtol;
  }
  PetscScalar rtol = ksp_rtol_solve;
  PetscScalar abstol = std::max ( SolverSpecify::ksp_atol_fnorm*function_norm, SolverSpecify::ksp_atol);

  if(its > static_cast<PetscInt>(0.3*kspit))
    abstol *= 1e1;
  if(its > static_cast<PetscInt>(0.5*kspit))
    abstol *= 1e2;
  if(its > static_cast<PetscInt>(0.7*kspit))
    abstol *= 1e3;

  KSPSetTolerances(ksp, rtol, abstol, 1e10, kspit );
  ksp_default_convergence(ksp, its, rnorm, reason);

  /*
   * it is impossible to change inner linear solver during snes iteration
  if( SolverSpecify::linear_solver_category(_linear_solver_type) == SolverSpecify::ITERATIVE )
  {
    ksp->rtol = PetscMax ( SolverSpecify::ksp_rtol, 1e-12*std::sqrt ( double ( n_global_dofs ) ) );
    ksp->abstol = PetscMax ( SolverSpecify::ksp_atol_fnorm*function_norm, SolverSpecify::ksp_atol*std::sqrt ( double ( n_global_dofs ) ) );
    KSPDefaultConverged ( ksp, its, rnorm, reason, this );
    if( *reason < 0 || (*reason == 0 && its >= ksp->max_it) )
    {
      _linear_solver_stack.push_back(_linear_solver_type);
      _linear_solver_type = SolverSpecify::LU;
      set_petsc_linear_solver_type(_linear_solver_type);
      ksp->reason = KSP_CONVERGED_ITERATING;
      ksp->its = 0;
      return;
    }
  }

  else if( SolverSpecify::linear_solver_category(_linear_solver_type) == SolverSpecify::DIRECT )
  {
    if(!_linear_solver_stack.empty())
    {
      _linear_solver_type = _linear_solver_stack.back();
      _linear_solver_stack.pop_back();
      set_petsc_linear_solver_type(_linear_solver_type);
      set_petsc_preconditioner_type(_preconditioner_type);
    }
  }
  */
}

