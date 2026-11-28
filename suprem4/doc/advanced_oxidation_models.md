# Advanced oxidation models: what we have, what 25 nm needs, how to add it

Status: research notes, 2026-11-27.  Nothing implemented yet.  Companion to
`advanced_diffusion_models.md` (the two couple through the point defects).

## 1. What SUPREM-IV.GS already has (checked in `src/oxide`)

| Feature | Where | Notes |
|---|---|---|
| Deal-Grove linear-parabolic kinetics, dry / wet, orientation, pressure | `coeffox.c`, `oxrate.c` | B, B/A Arrhenius per ambient and orientation |
| Thin-oxide enhancement (Massoud form) | `coeffox.c` `thinox.0 / thinox.e / thinox.l` | exponential rate enhancement with a ~nm decay length; dry only |
| HCl dependence | `coeffox.c` `hcl.pc`, `hclT`, `hclP` tables | |
| Oxide flow: vertical, compress, viscous, elastic | `vert.c`, `triox.c`, `viscous.c`, `elast.c` | 2D LOCOS / poly |
| Stress-dependent viscous oxidation (Kao / Senez) | `viscous.c`, `oxide Vc Vr Vd Vt stress.dep` | activation volumes as fitting parameters |
| Point-defect injection at the moving interface (OED) | `diffuse/Interst.c` `theta.0 / theta.E`, recombination | Hu-type boundary condition |
| Geometry (our core) | `core/` | conforming, conserving remesh of the moving interfaces (M1.4 / M1.5) |

So the classic oxidation physics is present.  The gaps are calibration, the
physics that couples oxidation to defects and doping more tightly, and the
ambients / materials of a modern flow.

## 2. Gaps, in priority order

### 2.1 Calibration of what exists (S, highest value)

- **Stress-dependent activation volumes.**  Literature values scatter:
  V_c ~ 300 A^3 is consistent across sources (Eyring shear thinning of the
  oxide viscosity); the reaction volume V_r ~ 12-30 A^3 and the diffusivity
  volume V_d ~ 6.5-75 A^3 depend on the tool and process (SUPREM example 9
  uses V_c 300, V_r 30, V_d 25 fitted to Kao's cylinder data; a recent
  level-set implementation reports V_r 25, V_d 40, V_c 300 for Kao's data and
  V_d 75 for a Senez LOCOS case; one study argues V_d ~ 45 A^3 for concave
  surfaces).  Plan: fit V_r, V_d (V_c fixed at 300) to two shapes, Kao's
  cylinders (convex / concave) and a LOCOS bird's beak, with the geometry core
  converged (M1.0 showed SUPREM's own discretization error is of the same
  order as the effects).
- **Thin-oxide parameters** (`thinox.*`): fit to the RIT gate oxides
  (100-150 A) and Massoud's data; the RIT pad oxide (recipe 250, 1000 C dry)
  grows 396 A where the slides say 500 A, the gate oxides are within 2 %:
  the dry-oxide B/A at 1000 C and the thin-oxide term need a joint fit, not
  per-deck soak-time calibration as done so far.
- **Wet vs. dry coefficient sets** checked against the classic Deal-Grove
  tables at 900-1100 C.

### 2.2 Doping-enhanced oxidation (M)

Heavily doped n+ (and to a lesser degree p+) silicon oxidizes faster, mostly
through B/A (linear rate): the interface reaction consumes vacancies, and the
vacancy concentration rises with n/ni (Ho / Plummer):
  B/A = (B/A)_i [1 + gamma (C_V / C_V* - 1)],
with C_V / C_V* from the Fermi level (charge-state weights).  Missing in
SUPREM here.  Matters for source/drain re-oxidation, poly re-oxidation of
heavily doped poly (the RIT re-ox step), and spacer-free flows.
Validation: n+ / p+ dry and wet oxidation rate data at 800-1000 C.

### 2.3 Point-defect coupling: OED / ORD at the right magnitude (M)

SUPREM has the injection boundary condition, but its parameters set the
interstitial supersaturation, which drives OED of B and P and retarded
diffusion (ORD) of Sb (vacancy undersaturation).  Needed:
- calibrate theta (fraction of consumed Si injected as interstitials) and
  the surface recombination against buried-layer OED / ORD experiments
  (B, P, Sb markers under dry and wet oxidation, 900-1100 C);
- the fractional interstitialcy of each dopant (B ~ 0.8-1.0, P ~ 1, As ~ 0.4,
  Sb ~ 0.02), consistent with the self-diffusion split (interstitials ~ 1/2-2/3
  of Si self-diffusion, 800-1100 C; activation enthalpies ~ 4.7 eV (I) and
  ~ 4.9 eV (V));
- ambient dependence: N2O injects more interstitials than dry O2 at
  1050-1150 C; wet oxidation injects less than dry per unit growth (Si
  emission picture, 2.5).
This is shared with the diffusion work: the same I / V equations feed TED.

### 2.4 Nitrided oxides: N2O / NO oxidation, oxynitride growth (M)

Modern gate stacks (and the RIT AdvCmos recipe 213 has an N2O interval,
currently treated as N2) grow in N2O / NO: nitrogen piles up at the Si / SiO2
interface and retards growth (by ~2-4x, dose dependent).  Model (Dimitrijev
et al.): Deal-Grove plus a continuity equation for interface growth sites,
which nitrogen neutralizes; nitrogen incorporation rate from the ambient.
Needs a nitrogen species in the oxide (SUPREM already carries "Nitrogen" as a
field) and an interface-site variable.  Validation: N2O oxide thickness vs.
time at 900-1100 C, nitrogen profiles by SIMS / XPS from the literature.

### 2.5 Interfacial Si emission model (L, research)

A microscopic alternative to Deal-Grove: oxidation-induced strain emits Si
atoms from the interface into the oxide and the substrate; the emitted Si
reacts with oxidant in the oxide.  It explains, in one model, the thin-oxide
rate enhancement, the pressure dependence, wet vs. dry differences, and
the interstitial injection (OED) (Kageshima, Uematsu, Shiraishi et al.,
1999-2001; isotope experiments 2008 on enhanced Si self-diffusion in the
oxide near the interface).  It replaces the thinox fit and theta with
physics; worth it if thin gate / re-ox oxides and OED have to be predicted
together without per-process fits.

### 2.6 Polysilicon oxidation (M, partly done)

SUPREM here does not oxidize poly under the vertical model (the RIT AdvCmos
poly re-ox grows only native oxide on the poly top; the deck's geometric
variant emulates it).  The geometry core now oxidizes poly correctly under the
compress / viscous models (M0 / M1 suites).  Missing: grain-boundary-enhanced
poly oxidation rate (rate depends on grain size and doping), and making the
default flows use compress / viscous for poly re-ox.

### 2.7 SiGe oxidation, high-pressure, plasma / radical oxidation (L, later)

For 25 nm planar CMOS with SiGe S/D or channels: Ge pile-up at the interface,
rate enhancement; radical (ISSG) oxidation with weak orientation dependence;
high-pressure (Si emission model fits 1-20 atm with only the solubility
changed).  Not needed for the RIT flows.

## 3. Validation set to assemble (with the diffusion work)

| Experiment | Checks |
|---|---|
| Deal-Grove tables, dry / wet, (100) / (111), 800-1200 C | B, B/A |
| Massoud thin-oxide data (dry, < 30 nm) | thinox |
| Kao cylinders (convex / concave), Senez LOCOS | V_r, V_d (V_c = 300) |
| n+ / p+ oxidation rates | doping-enhanced B/A |
| Buried B / P / Sb layers under oxidation | theta, surface recombination, interstitialcy fractions |
| N2O oxide growth + N profiles | interface-site model |
| RIT pad / masking / gate / field oxides (both flows) | end-to-end; the lab-report PDFs already measure them |

## 4. Order of work (oxidation side)

1. Calibrate what exists (2.1) on the converged core: stress volumes, thin
   oxide, wet / dry; the RIT oxides become predictions, not soak-time fits.
2. Doping-enhanced oxidation (2.2) - small code change in the linear rate.
3. OED / ORD calibration (2.3), together with the TED work of the diffusion
   notes (same point-defect equations).
4. N2O / nitrided oxidation (2.4).
5. Si emission (2.5), poly grain effects (2.6), SiGe (2.7) as needed.

## Sources

- Massoud model: [TU Wien (Filipovic)](https://www.iue.tuwien.ac.at/phd/filipovic/node33.html),
  [TU Wien (Hollauer)](https://www.iue.tuwien.ac.at/phd/hollauer/node17.html);
  original: Massoud, Plummer, Irene, J. Electrochem. Soc. 132, 2685 (1985).
- Stress-dependent oxidation: [SUPREM-IV.GS example 9](http://www-tcad.stanford.edu/tcad/programs/suprem-IV.GS/Book/Examples/Example_9.html),
  [Stanford EE311 isolation notes](https://web.stanford.edu/class/ee311/NOTES/Isolation.pdf),
  [ViennaPS oxidation calibration](https://github.com/ViennaTools/ViennaPS/pull/242),
  [Plummer, Silicon VLSI Technology ch. 6](http://apachepersonal.miun.se/~gorthu/Plummer/Material/Plummer/0130407836_ppt06.pdf).
- Self-diffusion / interstitialcy: [Ural et al., PRL 83, 3454 (1999)](https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.83.3454),
  [Ural et al., APL 73, 1706 (1998)](https://pubs.aip.org/aip/apl/article-abstract/73/12/1706/519900/Experimental-evidence-for-a-dual-vacancy?redirectedFrom=fulltext),
  [Bracht, Diffusion mechanisms and intrinsic point-defect properties](https://www.researchgate.net/publication/231980193_Diffusion_Mechanisms_and_Intrinsic_Point-Defect_Properties_in_Silicon).
- OED / injection: [Dunham group publications](https://dunham.ece.uw.edu/pubframe.html),
  [Interstitial fluxes during Si oxidation](https://link.springer.com/chapter/10.1007/978-1-4899-0774-5_53),
  [Point-defect injection by N2O oxidation](https://link.springer.com/article/10.1557/PROC-469-133);
  Jeng and Dunham, J. Appl. Phys. 72, 2049 (1992).
- N2O / nitrided oxides: [Model for the growth of oxides in N2O (SPIE)](https://astronomicaltelescopes.spiedigitallibrary.org/conference-proceedings-of-spie/2335/0000/Model-for-the-growth-of-oxides-in-N2O/10.1117/12.186066.full),
  [TU Wien (Hollauer) nitrided oxidation](https://iue.tuwien.ac.at/phd/hollauer/node15.html),
  [N2O growth kinetics (NYCU)](https://ir.lib.nycu.edu.tw/bitstream/11536/2845/1/A1993MD88000034.pdf).
- Si emission model: [Uematsu, Kageshima, Shiraishi, J. Appl. Phys. 89, 1948 (2001)](https://tsukuba.repo.nii.ac.jp/record/17394/files/JAP_89-3.pdf),
  [Si self-diffusion in SiO2 near the interface (2008)](https://www.appi.keio.ac.jp/Itoh_group/publications/pdf/JAPIAU1032026101_1.pdf).
