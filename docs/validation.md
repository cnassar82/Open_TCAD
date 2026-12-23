# Model Validation

Open TCAD's physical model defaults (`suprem4/data/modelrc`, `suprem4/data/models/calibrated_2026.mod`, and Genius IALM / van Dort QM) are shared by all decks. They come from published values and were matched to one measured process, UCB CMOS161 (section 7). The mobility model was also matched to one RIT Sub-CMOS transistor (section 8). Some example decks add a few values of their own.

## 1. Thin-Oxide Growth Kinetics (Massoud Model)

SUPREM-IV's Deal–Grove model with the Massoud thin-oxide term was compared with Massoud's measured dry $\text{O}_2$ growth curves at 800–1000 °C (15 to 600 Å). The default constants give oxides that are too thin, by 5 to 22 % rms, worst at 800 °C. The optional `suprem4/data/models/oxidation_massoud1985.mod` reduces this to 3 to 5 %. Calibrated recipes reproduce the 700 Å PMOS150 gate oxide, 150 Å Sub-CMOS 2014 gate oxide, 100 Å Adv-CMOS 2014 gate oxide, and 78 Å UCB CMOS 161 gate oxide within $\pm 2\%$.

## 2. Conserved Intrinsic Boron Diffusivity & Extrinsic Diffusion

To reconcile high-temperature P-well drives (1100 °C, intrinsic) with heavily doped P+ source/drain junctions (extrinsic), Open TCAD uses:

- `boron silicon Dix.0=0.347 Dip.0=0.41 Dix.E=3.46 Dip.E=3.46`

This preserves the classic Fair / Haddara intrinsic diffusivity sum ($D_{\text{int},0} = D_{ix,0} + D_{ip,0} = 0.757\,\text{cm}^2/\text{s}$ at $E = 3.46\,\text{eV}$) while keeping the CMOS161-calibrated positive-charge-state contribution (`Dip.0=0.41`), matching measured UCB CMOS 161 P+ S/D junction depth ($X_j = 0.286\,\mu\text{m}$ simulated vs. $0.29\,\mu\text{m}$ measured).

## 3. Phosphorus Diffusivity in $\text{SiO}_2$

Upstream SUPREM-IV's 1991 oxide phosphorus diffusivity (`Dix.0=7.6e-3, Dix.E=3.5 eV`) was $5.5\times$ too high at 1000 °C, causing unrealistic phosphorus penetration through thin gate oxides during n+ polysilicon S/D anneals. Open TCAD promotes the Ghezzo–Brown / TSUPREM-4 parameters (`phosphorus oxide Dix.0=7.23 Dix.E=4.44`) to `modelrc` and `calibrated_2026.mod`.

## 4. Transient Enhanced Diffusion (`{311}` Defects & BCL)

The TED model is valid for boron in inert anneals **with its fitted settings, not with the defaults**. The settings were fitted to four published experiments (Packan, Stolk, Cowern and Lim). They then predicted the boron depths of a fifth, Michel (1987), within 22 nm rms over 14 anneals from 800 to 1000 °C. With the default point-defect values, boron moves several times too far.

TED is off unless a deck sets `plus.n`. The UCB CMOS161 deck does since 2026-12-23; the other example decks do not. The optional reversible `{311}` model (`s311.*`) fitted the same data less well (27 nm rms against 17.5 nm when the two were compared). The settings ship as `suprem4/data/models/ted_boron.mod`, which a deck has to load. See [Diffusion and Oxidation Models](diffusion-oxidation-models.md#turning-on-ted).

## 5. Continuous Furnace Temperature Ramps

Native `diffuse t.final=... t.rate=... max.dtemp=...` integration matches analytical Arrhenius $D\cdot t$ integrals to within $0.22\%$ (`suprem4/tests/run_diffuse_ramp.py`) across heating and cooling ramps without manual staircase splitting.

## 6. Mesh Point-Budget Conservation (`method max.points=`)

Material-aware Mmg2d coarsening enforces strict dopant-inventory conservation ($\le 10^{-3}$ relative error across all active species) and silicon-area conservation ($\le 0.1\%$), accelerating long 2D CMOS anneals by up to $6\times$ with no measurable shift in $t_{\text{ox}}$, $X_j$, or $V_t$.

## 7. Measured Silicon End-to-End Benchmark (UCB CMOS 161)

The [UCB CMOS 161 example report](examples/ucbcmos161.html) documents the end-to-end validation of `calibrated_2026.mod` + IALM + van Dort QM against measured SRP profiles, sheet resistances ($R_s$), quasi-static gate $C$–$V$, $I_D$–$V_G$, $I_D$–$V_D$, and $V_t(L)$. See also `suprem4/doc/ucb_cmos161_benchmark.md`.

The deck was recalibrated on 2026-12-23 with oxidation-enhanced and transient enhanced diffusion turned on. The example report, the project's figures and the numbers in section 8 are from the calibration before it. The new state at $L = 0.4\,\mu$m (each device simulated as a mirrored half):

| | NMOS | PMOS |
|---|---|---|
| $V_t$ error at 0 / 1 / 2 / 3 V body bias | −3 / +14 / +13 / +11 mV | −19 / −3 / −11 / +9 mV |
| $I_D$–$V_D$, mean error at $\|V_G\|$ = 1 / 2 / 3 / 4 V | +7 / −2 / +3 / +1 % | +9 / +5 / +9 / +9 % |
| $I_D$–$V_G$ at 3.3 V drain, mean error | +12 % | −13 % |

Still open: the p-well holds about 40 % more boron than the SRP shows (dose from 0.25 to 2.45 µm; UCB's own TSUPREM4 profile holds 50 % more), the NMOS threshold-implant split moves $V_t$ by 182 mV where 222 mV was measured, the N+ sheet resistance is 62 Ω/sq against 40, and the gate $C$–$V$ turns on early: by 0.13 V at the start of the rise (2.0 fF/µm²) and 0.23 V near its top (2.8 fF/µm²). If it was measured at about 1 MHz, which UCB's report does not say, the gap is 0.02 to 0.09 V. The 1 and 2 µm transistors have not been rerun.

## 8. Device Mesh and Mobility (v0.15)

Genius solves on a device mesh with a structured silicon layer under the gate dielectric (first row 1 nm, see [Device Simulation](device-simulation.md#the-device-mesh)). On four process meshes of one UCB 0.4 µm NMOS the linear transconductance spread by 114 %; on their device meshes by 2 %. Halving the first row moves $K$ by 1.3 % and $V_t$ by 4 mV.

IALM was refitted once on device meshes against two processes with different gate oxides, one parameter set for both:

| Device | Gate oxide | Measured $K = \mu C_{ox}$ | Simulated |
|---|---|---|---|
| UCB CMOS161 NMOS, $L = 0.4\,\mu$m (Table 8) | 8 nm | 68 µA/V² | 68.3 µA/V² |
| UCB CMOS161 PMOS, $L = 0.4\,\mu$m (Table 8) | 8 nm | 28 µA/V² | 28.5 µA/V² |
| RIT Sub-CMOS NMOS, $L = 2\,\mu$m (John Galt test chip) | 15 nm | 43.4 µA/V² | 45.8 µA/V² |

The UCB NMOS $I_D$–$V_G$ curves at $V_D = 0.05$ and $3.3$ V lie within ±10 % of the measured ones from $V_G = 1$ to $3.3$ V. Thresholds: the UCB NMOS reproduces both threshold-implant splits at $L = 0.4\,\mu$m (0.683 / 0.883 V against 0.670 / 0.892 V) and the body effect at every length; at long channel both UCB transistors have $|V_t|$ about 60 mV above the measurement, which remains open.
