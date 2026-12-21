# UCB CMOS161 Calibration Strategy & Execution Summary (2026-12-20)

This document records the calibration strategy, root-cause diagnostics, experimental campaign (Experiments A–J), final parameter changes, and cross-process validation on RIT Sub-CMOS 2014 performed on 2026-12-20.

---

## 1. Starting Problem

On the Dec 14 baseline (`v0.15`), UCB CMOS161 (`decks/ucbcmos161`) already matched long-channel low-field mobility ($K$) and NMOS S/D junction depth, but had four major electrical discrepancies:

1. **Symmetric $+60\,\text{mV}$ long-channel $|V_T|$ offset:** At $L = 2.0\,\mu\text{m}$ ($V_{BS}=0$), both NMOS (`0.733` vs. `0.671 V`, `+62 mV`) and PMOS (`-0.669` vs. `-0.602 V`, `-67 mV`) sat too high in $|V_T|$.
2. **Excessive PMOS short-channel roll-off and $\Delta L$:** PMOS electrical $\Delta L$ was `102–114 nm` (more than $2\times$ Table 8's measured `50 nm`), driving a `-53 mV` $V_T(L)$ roll-off (vs. `-35 mV` measured in Fig. 18b) and making the effective channel `~0.29 µm` instead of `0.35 µm`.
3. **PMOS high-field output curves (`+15–40%` too high) and NMOS low-$V_G$ deficit (`-18%`):** On Fig. 17 ($W/L = 2.5/0.4\,\mu\text{m}$), simulated PMOS current sat `+36–40%` high in the linear region and `+16–20%` high in saturation at $|V_G| = 3\text{–}4\,\text{V}$, while NMOS sat `-18.5%` low at $V_G = 1\,\text{V}$ and `+11.6%` high at $V_G = 4\,\text{V}$.
4. **Excessive PMOS S/D junction depth:** The `dualpearson` channeling tail on the `20 keV 3e15 B` P+ S/D implant pushed $X_j$ to `0.31–0.38 µm` (vs. `0.26 µm` SRP) and dropped $R_s$ to `68.8 Ω/sq` (vs. `80 Ω/sq`).

---

## 2. Calibration Strategy

To avoid over-fitting one device at the expense of physical portability, the calibration was structured as five decoupled, physics-first stages:

1. **Isolate electrostatics & gate workfunction first (before touching doping):**
   Run Genius-only sensitivity sweeps (`van Dort`, `Fermi`, $Q_f$, `PolySi` band parameters) on frozen Dec 14 meshes across $L = 0.4$ and $2.0\,\mu\text{m}$ NMOS/PMOS to separate gate/electrostatic shifts from channel-doping effects.
2. **Trace lateral junction motion checkpoint-by-checkpoint in SUPREM-IV:**
   Track lateral LDD encroachment under the gate after every thermal step (`ldd.str` → `spacers.str` → `rta.str`) to identify *which exact thermal step and physical mechanism* caused PMOS $\Delta L = 114\,\text{nm}$ and whether NMOS RSCE could be reproduced by continuum point-defect TED.
3. **Keep independent process & C–V constraints fixed:**
   Require every candidate fix to preserve or improve Gate C–V (Fig. 10), SRP doping profiles (Figs. 6–9), and Table 8 sheet resistances ($R_s$) and exact measured contact resistances (`198 Ω·µm` NMOS, `40 Ω·µm` PMOS).
4. **Decouple low-field vs. high-field mobility in Genius IALM:**
   Hold low-field Coulomb scattering (`NINT`, `D1N_COUL`, `D1P_COUL`) anchored to long-channel $K$ (UCB) and $K'$ (RIT Sub-CMOS), and calibrate only the high-field velocity saturation (`VSATN0`, `VSATP0`) and high-normal-field surface roughness (`DN_LUC`, `DP_LUC`) against Fig. 17 $I_D$–$V_D$.
5. **Blind cross-process validation on RIT Sub-CMOS 2014:**
   Validate the rebuilt Genius models with zero process-specific retuning on both the measured John Galt test chip ($W/L = 4/2\,\mu\text{m}$) and the shipped RIT Sub-CMOS 2014 design flow, and keep UCB 161 RTA-specific SUPREM-IV overrides scoped to the UCB 161 decks so furnace-only decks and Stolk TED benchmarks remain untouched.

---

## 3. Root-Cause Findings & Experiments (A–J)

### 3.1 Root Cause 1: Spurious `PolySi` Slotboom BGN + Boltzmann Gate Statistics (Experiments A, F)
- **Diagnostic:** Genius sensitivity sweeps showed `van Dort` added the expected `~55–60 mV` to $|V_T|$, and $Q_f$ shifted NMOS and PMOS in *opposite* directions, so neither explained a **symmetric $+45\text{–}60\,\text{mV}$ excess** on both $n^+$ and $p^+$ poly gates.
- **Root cause found:** `Genius-TCAD-Open/src/material/PolySi/PolySi_band.cc` applied Slotboom's minority-carrier $n_i^2$ bandgap narrowing (`V0_BGN = 6.92 meV`) with a 50/50 $E_c/E_v$ split to heavily doped polysilicon gates (`1.35e19–4e19 cm^-3`) while `workbench/contact_export.py` ran `PolySi` under Boltzmann statistics (`Fermi=false`). The 50/50 split shifted the *majority-carrier* band edge inward by `~35–40 meV` on both $n^+$ and $p^+$ poly, creating an unphysical `~45–50 mV` workfunction / $|V_T|$ offset on both device types.
- **Fix:** Set `V0_BGN = 0` in `PolySi_band.cc` and always emit `MODEL Region=<poly> Fermi=true` in `workbench/contact_export.py`.
- **Immediate impact:** Eliminated the symmetric long-channel $|V_T|$ offset (`nmos_l2`: `0.733 → 0.683 V` vs. `0.671 V`; `pmos_l2`: `-0.669 → -0.614 V` vs. `-0.602 V`), improved Gate C–V across `-3.0` to `+0.5 V` (inversion capacitance within `1.0–2.6%` of Fig. 10), and fixed the NMOS $V_G = 1\,\text{V}$ output-curve deficit (`-18.5% → +5%`) without affecting metal-gate flows such as RIT Sub-CMOS.

### 3.2 Root Cause 2: PMOS Lateral $\Delta L$ Expansion (`114 nm` → `44 nm`) (Experiments B, C, H, I)
Checkpoint tracking of the `10 keV 5e13` $\text{BF}_2$ P-LDD revealed **two distinct mechanisms** doubling lateral encroachment:
1. **Unphysical RTA boron back-segregation from the 8 nm oxide:** At `1050 °C` (5 s RTA), `modelrc`'s default `boron silicon /oxide Trn.0 = 1.66e-7 cm/s` dumped boron implanted into the 8 nm screen/gate oxide back into the silicon surface under the spacer (`4×` interface spike), pushing the LDD from `42 nm` to `57 nm` under the gate (`ΔL = 114 nm`). Lowering `Trn.0` to `1e-8 cm/s` (scoped to the UCB 161 decks) eliminated the 5 s RTA artifact while preserving equilibrium during longer furnace anneals.
2. **$\text{BF}_2$ fluorine diffusion retardation during the 900 °C 30 min TEOS anneal:** Standard intrinsic boron diffusivity let the 10 keV $\text{BF}_2$ P-LDD diffuse from `15 nm` to `42 nm` laterally during the 900 °C TEOS anneal. Applying the physically observed ~3× fluorine-retarded boron diffusivity (`Dix.0=0.116, Dip.0=0.137`) *only during the 900 °C TEOS anneal* (and restoring intrinsic boron diffusivity before the B11 S/D implant and 1050 °C RTA) cut PMOS electrical $\Delta L$ from `102 nm` to **`43.6 nm`** (Table 8: `50 nm`) and PMOS $V_T(L)$ roll-off from `-53 mV` to **`-41 mV`** (measured: `-35 mV`).
3. **PMOS S/D channeling tail:** Switching the `20 keV 3e15` B P+ S/D implant from `dualpearson` to `pearson` tightened the SRP junction depth (`0.31 → 0.205 µm` below silicide / `~0.23 µm` from silicide top vs. `0.26 µm` SRP) and improved P+ S/D sheet resistance (`68.8 → 73.1 Ω/sq` vs. `80 Ω/sq`).

### 3.3 Root Cause 3: Unphysical `VSATP0 > VSATN0` Bug & High-Field IALM Tuning (Experiments F, G, J)
- **Low-field check (`NINT`):** Experiment F tested lowering `NINT` from `9.5e11` to `6e11 cm^-2`; this pushed both UCB NMOS ($K = 81.5$ vs. `68`) and RIT Sub-CMOS NMOS ($K' = 55.3$ vs. `43.4`) ~20–27% too high. Leaving low-field Coulomb parameters (`NINT = 9.5e11`, `D1N_COUL`, `D1P_COUL`) untouched kept low-field mobility accurate on *both* technologies.
- **High-field bug found:** `Genius-TCAD-Open/src/material/Si/Si_mob_IALM.cc` had `VSATP0 = 2.40e7 cm/s` vs. `VSATN0 = 2.15e7 cm/s`, giving unphysical hole saturation velocity **higher than electrons** ($v_{\text{sat},p} > v_{\text{sat},n}$) and driving the `+16–20%` PMOS saturation overshoot on both UCB 161 and RIT Sub-CMOS.
- **Fix:** Set `VSATN0 = 1.80e7 cm/s` ($v_{\text{sat},n}(300\,\text{K}) = 7.76\times 10^6\,\text{cm/s}$) and `VSATP0 = 1.75e7 cm/s` ($v_{\text{sat},p}(300\,\text{K}) = 7.55\times 10^6\,\text{cm/s}$), with surface roughness `DN_LUC = 1.15e18` and `DP_LUC = 1.50e15` (`cm^2/V/s`). Table 8's exact measured contact resistances (`198 / 40 Ω·µm`) were preserved unchanged.

### 3.4 Hypotheses Tested and Rejected
| Hypothesis tested | Experiment | Result & why rejected |
|---|---|---|
| Lowering IALM `NINT` (`9.5e11 → 6e11`) | Exp F | Broke low-field $K$ on UCB (`+20%`) and $K'$ on RIT Sub-CMOS (`+27%`). |
| Continuum `+n` / `{311}` TED (`plus.n=1.0–2.5`, `Ksurf` sweep) for NMOS RSCE hump | Exps B, C, D, H, I | Continuum interstitial diffusion alone did not create the `+27 mV` localized gate-edge boron pile-up hump at $L = 0.6\,\mu\text{m}$ (BSIM3 `nlx = 37 nm`) without degrading $L = 0.4\,\mu\text{m}$ / $2.0\,\mu\text{m}$ profiles. |
| Extending App. B screen-oxide oxidation (`67 → 98 min` for full 250 Å) | Exps D, H | Improved NMOS long-channel body effect slightly (`dVT3: 0.565 → 0.517 V`), but required departing from the calibrated oxide kinetics without resolving RSCE; left unchanged to keep deck minimal. |
| Extending $\text{BF}_2$ F-retardation into the 1050 °C RTA | Exp H vs. I | Over-retarded B11 S/D activation/diffusion during RTA; scoping F-retardation strictly to the 900 °C TEOS anneal (prior to the B11 S/D implant) is both physically accurate and matches PMOS $V_T$, $K$, and $R_s$. |
| Promoting `boron /oxide Trn.0 = 1e-8` into global `suprem4/data/modelrc` | Policy check | Scoped to UCB 161 decks (`decks/ucbcmos161/process.in`, `decks/ucbcmos161_3d/process.in`) so furnace-only flows (RIT Sub-CMOS) and Stolk TED validation benchmarks stay bit-for-bit untouched. |

---

## 4. Exact Code & Deck Changes Promoted

| File | Scope | Change |
|---|---|---|
| `Genius-TCAD-Open/src/material/PolySi/PolySi_band.cc` | Global Genius default (`libPolySi.so`) | `V0_BGN: 6.92e-3 eV → 0.0` (disable Slotboom minority-carrier BGN shift on degenerate poly gates) |
| `workbench/contact_export.py` | Global Workbench default | Always emit `MODEL Region=<poly> Fermi=true` for polysilicon regions |
| `Genius-TCAD-Open/src/material/Si/Si_mob_IALM.cc` | Global Genius default (`libSi.so`) | `VSATN0: 2.15e7 → 1.80e7`, `VSATP0: 2.40e7 → 1.75e7`, `DN_LUC: 1.45e18 → 1.15e18`, `DP_LUC: 2.80e15 → 1.50e15` (`NINT = 9.5e11` unchanged) |
| `decks/ucbcmos161/process.in` & `decks/ucbcmos161_3d/process.in` | UCB 161 decks only | `boron silicon/poly /oxide Trn.0=1e-8 Trn.E=0.0`; ~3× F-retarded boron diffusivity (`Dix.0=0.116, Dip.0=0.137`) during 900 °C TEOS anneal; `pearson` on 20 keV `3e15` B P+ S/D implant |

---

## 5. Before / After Results

### 5.1 UCB CMOS161 — Threshold Voltage vs. Gate Length (Fig. 18)
| Device | $L$ (µm) | Measured $V_T(V_{BS}=0)$ | Baseline (Dec 14) | **Calibrated** | $\Delta$ (Cal − Meas) |
|---|---|---:|---:|---:|---:|
| **NMOS** | 0.4 | `0.678 V` (Fig. 15/17: `0.637 V`) | `0.684 V` | **`0.629 V`** | `-49 mV` (`-8 mV` vs. Fig. 15/17) |
| **NMOS** | 1.0 | `0.685 V` | `0.740 V` | **`0.677 V`** | **`-8 mV`** |
| **NMOS** | 2.0 | `0.671 V` | `0.733 V` | **`0.683 V`** | **`+12 mV`** |
| **PMOS** | 0.4 | `-0.567 V` | `-0.616 V` | **`-0.573 V`** | **`-6 mV`** |
| **PMOS** | 1.0 | `-0.581 V` | `-0.666 V` | **`-0.613 V`** | **`-32 mV`** |
| **PMOS** | 2.0 | `-0.602 V` | `-0.669 V` | **`-0.614 V`** | **`-12 mV`** |

### 5.2 UCB CMOS161 — Output Curves $I_D$–$V_D$ (Fig. 17, $W/L = 2.5/0.4\,\mu\text{m}$)
| Device | $|V_G|$ | Measured $I_D(3.5\,\text{V})$ | Baseline err% (lin → sat) | **Calibrated $I_D(3.5\,\text{V})$** | **Calibrated err% ($|V_D| = 0.2, 0.5, 1, 2, 3, 4\,\text{V}$)** |
|---|---|---:|---|---:|---|
| **NMOS** | 1 V | `36.1 µA` | `-13.5%` → `-18.5%` | **`37.0 µA`** | `[+9.2, +4.8, +5.2, +6.0, +5.4, -4.5]%` |
| **NMOS** | 2 V | `320.8 µA` | `-1.6%` → `-2.8%` | **`310.4 µA`** | `[+0.9, -0.4, -2.8, -3.3, -2.8, -5.6]%` |
| **NMOS** | 3 V | `662.5 µA` | `+6.2%` → `+7.1%` | **`671.1 µA`** | **`[+4.8, +2.8, +2.4, +0.7, +1.1, +1.0]%`** |
| **NMOS** | 4 V | `1007.8 µA` | `+1.3%` → `+11.6%` | **`1024.5 µA`** | **`[-2.4, -2.1, -0.7, +1.4, +1.3, +2.0]%`** |
| **PMOS** | 1 V | `22.9 µA` | `-6.3%` → `-14.6%` | **`19.5 µA`** | `[-2.8, -11.6, -12.9, -14.1, -14.0, -15.0]%` |
| **PMOS** | 2 V | `154.7 µA` | `+19.1%` → `+5.8%` | **`143.4 µA`** | `[+7.9, +2.2, -3.6, -6.5, -7.1, -7.6]%` |
| **PMOS** | 3 V | `330.6 µA` | `+39.7%` → `+15.6%` | **`321.1 µA`** | **`[+21.1, +11.5, +5.0, -1.0, -2.6, -3.0]%`** |
| **PMOS** | 4 V | `530.4 µA` | `+35.6%` → `+20.3%` | **`519.5 µA`** | **`[+13.6, +10.2, +6.2, +1.5, -1.4, -2.3]%`** |

### 5.3 UCB CMOS161 — Table 8 Scorecard ($W/L = 2.5/0.4\,\mu\text{m}$)
| Parameter | NMOS Meas | NMOS Base | **NMOS Cal** | PMOS Meas | PMOS Base | **PMOS Cal** |
|---|---:|---:|---:|---:|---:|---:|
| $V_T$ (V) | `0.67` (Fig. 15: `0.64`) | `0.684` | **`0.629`** | `-0.57` | `-0.616` | **`-0.573`** |
| $K = \mu C_{ox}$ (µA/V²) | `68` | `68.3` | **`69.1`** | `28` | `30.8` | **`27.9`** |
| $\Delta L_{\text{elec}}$ (nm) | `48` | `40.5` | **`47.3`** | `50` | `102.0` | **`43.6`** |
| SS (mV/dec) | `85` | `88.7` | **`87.3`** | `90` | `85.0` | **`85.4`** |
| DIBL (mV/V) | `15.5` | `11–12` | **`13.8`** | — | — | **`21.8`** |
| S/D $R_s$ (Ω/sq) | `40` | `32.4` | **`33.6`** | `80` | `68.8` | **`73.1`** |
| S/D $X_j$ (µm) | `0.25` | `0.256` | **`0.246`** | `0.26` | `0.308` | **`0.205`** (`~0.23` from silicide top) |

### 5.4 Cross-Validation on RIT Sub-CMOS 2014 ($W/L = 4/2\,\mu\text{m}$)
| Flow / Device | Variant | $V_T$ (V) | $K'$ (µA/V²) | $g_{m,\max}$ (mS/mm) | $I_{\text{on}}$ ($|V_G|=5, |V_D|=4\,\text{V}$, $W=4\,\mu\text{m}$) |
|---|---|---:|---:|---:|---:|
| **JG NMOS** (`Res=2000`) | Baseline | `0.627` | `45.9` | `2.30` | `467.4 µA` (`+5.3%` vs. `444 µA`) |
| **JG NMOS** (`Res=2000`) | **Calibrated** | **`0.629`** | **`46.5`** | **`2.32`** | **`457.0 µA`** (`+2.9%` vs. `444 µA`) |
| **JG PMOS** (`Res=2000`, website) | Baseline → Cal | `-1.581 → -1.607` | `19.0 → 20.2` | `0.95 → 1.01` | `148.7 → 142.6 µA` (`37.2 → 35.7 µA/µm`, `+13% → +8.1%` vs. `33.0 µA/µm`) |
| **JG PMOS** (`Res=0`) | Baseline → Cal | `-1.610 → -1.610` | `20.85 → 20.70` | `1.04 → 1.04` | `158.0 → 149.6 µA` (`|Vg|=5` err `+22.7% → +16.2%`) |
| **2014 NMOS** | Baseline → Cal | `0.396 → 0.396` | `57.8 → 57.7` | `2.89 → 2.89` | `616.0 → 589.6 µA` |
| **2014 PMOS** | Baseline → Cal | `-0.940 → -0.940` | `37.8 → 37.3` | `1.89 → 1.87` | `267.2 → 251.1 µA` |

---

## 6. Remaining Open Items

1. **NMOS RSCE hump at $L = 0.6\,\mu\text{m}$:** Fig. 18a exhibits a `+27 mV` RSCE peak at $L = 0.6\,\mu\text{m}$ (BSIM3 `nlx = 37 nm`) from gate-edge interfacial boron pile-up; continuum point-defect diffusion rolls off monotonically from `0.683 V` ($L = 2\,\mu\text{m}$) to `0.629 V` ($L = 0.4\,\mu\text{m}$).
2. **Off-state junction leakage:** Genius drift-diffusion without band-to-band/trap-assisted junction leakage stays below the measured `1.2e-11 A/µm` floor.
3. **N-well sheet resistance:** Remains ~45% high (`1114` vs. `770 Ω/sq`).

---

## 7. Verification

- `./tests/run_all.sh --quick` passed all 6 check stages (15 workbench unit suites, 11 SUPREM-IV physics/mesh/3D regressions, 50 mask-deck renderings across 10 flows, 256 reference items, command reference, and repo hygiene).
- 2D website figures in `pages/img/` and benchmark tables/text in `pages/index.html` were refreshed from the calibrated runs.
