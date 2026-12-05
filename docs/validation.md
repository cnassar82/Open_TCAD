# Model Validation

Open TCAD's physical model defaults (`suprem4/data/modelrc`, `suprem4/data/models/calibrated_2026.mod`, and Genius IALM / van Dort QM) are calibrated against published physical benchmarks and measured silicon data rather than per-deck parameter tuning.

## 1. Thin-Oxide Growth Kinetics (Massoud Model)

SUPREM-IV's Deal–Grove oxidation model with Massoud thin-oxide enhancement was validated against dry $\text{O}_2$ growth curves at 800–1000 °C down to sub-10 nm gate oxides. Calibrated recipes reproduce the 700 Å PMOS150 gate oxide, 150 Å Sub-CMOS 2014 gate oxide, 100 Å Adv-CMOS 2014 gate oxide, and 78 Å UCB CMOS 161 gate oxide within $\pm 2\%$.

## 2. Conserved Intrinsic Boron Diffusivity & Extrinsic Diffusion

To reconcile high-temperature P-well drives (1100 °C, intrinsic) with heavily doped P+ source/drain junctions (extrinsic), Open TCAD uses:

- `boron silicon Dix.0=0.347 Dip.0=0.41 Dix.E=3.46 Dip.E=3.46`

This preserves the classic Fair / Haddara intrinsic diffusivity sum ($D_{\text{int},0} = D_{ix,0} + D_{ip,0} = 0.757\,\text{cm}^2/\text{s}$ at $E = 3.46\,\text{eV}$) while keeping the CMOS161-calibrated positive-charge-state contribution (`Dip.0=0.41`), matching measured UCB CMOS 161 P+ S/D junction depth ($X_j = 0.286\,\mu\text{m}$ simulated vs. $0.29\,\mu\text{m}$ measured).

## 3. Phosphorus Diffusivity in $\text{SiO}_2$

Upstream SUPREM-IV's 1991 oxide phosphorus diffusivity (`Dix.0=7.6e-3, Dix.E=3.5 eV`) was $5.5\times$ too high at 1000 °C, causing unrealistic phosphorus penetration through thin gate oxides during n+ polysilicon S/D anneals. Open TCAD promotes the Ghezzo–Brown / TSUPREM-4 parameters (`phosphorus oxide Dix.0=7.23 Dix.E=4.44`) to `modelrc` and `calibrated_2026.mod`.

## 4. Transient Enhanced Diffusion (`{311}` Defects & BCL)

Reversible `{311}` interstitial clusters (`s311.0`, `s311.E`, `s311.rc`) and boron-interstitial clustering (`cl.*`) were validated against published Michel (1987) and Cowern / Mannino TED annealing series (`suprem4/doc/` technical notes).

## 5. Continuous Furnace Temperature Ramps

Native `diffuse t.final=... t.rate=... max.dtemp=...` integration matches analytical Arrhenius $D\cdot t$ integrals to within $0.22\%$ (`suprem4/tests/run_diffuse_ramp.py`) across heating and cooling ramps without manual staircase splitting.

## 6. Mesh Point-Budget Conservation (`method max.points=`)

Material-aware Mmg2d coarsening enforces strict dopant-inventory conservation ($\le 10^{-3}$ relative error across all active species) and silicon-area conservation ($\le 0.1\%$), accelerating long 2D CMOS anneals by up to $6\times$ with no measurable shift in $t_{\text{ox}}$, $X_j$, or $V_t$.

## 7. Measured Silicon End-to-End Benchmark (UCB CMOS 161)

The [UCB CMOS 161 example report](examples/ucbcmos161.html) documents the end-to-end validation of `calibrated_2026.mod` + IALM + van Dort QM against measured SRP profiles, sheet resistances ($R_s$), quasi-static gate $C$–$V$, $I_D$–$V_G$, $I_D$–$V_D$, and $V_t(L)$. See also `suprem4/doc/ucb_cmos161_benchmark.md`.
