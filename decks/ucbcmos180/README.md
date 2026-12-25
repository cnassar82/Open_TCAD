# UCB CMOS180 (0.35 µm LOCOS Baseline)

Single mask-driven process deck for UC Berkeley Microlab's fourth 6-inch 0.35 µm twin-well, dual-poly, Ti-silicided LOCOS CMOS baseline run (L. Petho, A. Pongracz, *Baseline Report VI*, UCB/EECS-2008-168, Dec. 2008; Appendix B & Table 6).

- **Devices in `layout/devices.json`:** `nmos_l03` and `pmos_l03` ($W/L = 2.5/0.30\,\mu\text{m}$, enabled by default to match Table 6 and Figs. 5–8), plus optional long-channel `nmos_l1` and `pmos_l1` ($L = 1.0\,\mu\text{m}$, off by default to keep run times short).
- **Gate length:** drawn 0.30 µm, simulated 0.40 µm (`grow=0.05` on the POLY mask). UCB does not report the real length; SEM photos of the run, the drain shift and the body effect point to it. The 1 µm devices become 1.1 µm.
- **Changed on 2026-12-25:** boron segregation, spacer width (218 nm), and the p-well, BF₂ and P⁺ implants follow `ucbcmos161`. Without any fit to this process, the NMOS threshold error goes from −64 to −45 mV and the PMOS stays right (−3 mV); the linear currents rise by 2 to 3 %. See `suprem4/doc/ucb161_key_findings_20261225.md`, section 4. The numbers in the next line and the HTML report are from before this change.
- **Against the measured curves (2026-12-24):** linear current at equal gate drive NMOS −9 to +9 %, PMOS +6 to +19 %; ID–VD on average −2, −7 and −9 % (NMOS) and +3, 0 and −2 % (PMOS) at 2, 3 and 4 V gate, +12 and +19 % at 1 V. Not a blind test: these curves helped to choose the gate length. See `suprem4/doc/ucb161_calibration_findings_20261223.md`, sections 5 and 14.
- **Models:** The SUPREM-IV model set of `ucbcmos161`, recalibrated 2026-12-25 with OED and TED on (`oxide stress.dep=false` for viscous LOCOS stability) and Genius `IALM` mobility (`vandort=on`, `poly_depletion=on`, `qf=1e10`, series resistance and electrical width of `ucbcmos161` with Table 6's contacts: `contact_res` 540 / 546 Ω·µm, 2.29 / 2.07 µm).
- **Companion STI split:** `decks/ucbcmos180_sti/`

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`) and choose **Examples → UCB CMOS 180**.
2. Click **▶ Run wafers** to run SUPREM-IV and the Genius $I_D$–$V_G$ / $I_D$–$V_D$ sweeps for `nmos_l03` and `pmos_l03`.
3. Click **📄 Report** to regenerate the self-contained HTML report comparing against Table 6 measurements.

## Modeling notes

- **Gate & screen oxidation times:** Dry O₂ times (67 min for the 250 Å screen oxide; 37 min at 850 °C + 30 min N₂ at 900 °C for the 7.7 nm gate oxide) are adjusted to match the measured Table 6 thicknesses.
- **10 keV BF₂ LDD:** Uses single `pearson` because 10 keV lies below the dual-Pearson table range.
- **Flow end:** Stops after titanium salicide; PSG, contact cuts, and metal routing are omitted (contacts sit on the TiSi₂ regions).
