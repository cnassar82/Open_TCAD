# UCB CMOS180 (0.35 µm LOCOS Baseline)

Single mask-driven process deck for UC Berkeley Microlab's fourth 6-inch 0.35 µm twin-well, dual-poly, Ti-silicided LOCOS CMOS baseline run (L. Petho, A. Pongracz, *Baseline Report VI*, UCB/EECS-2008-168, Dec. 2008; Appendix B & Table 6).

- **Devices in `layout/devices.json`:** `nmos_l03` and `pmos_l03` ($W/L = 2.5/0.30\,\mu\text{m}$, enabled by default to match Table 6 and Figs. 5–8), plus optional long-channel `nmos_l1` and `pmos_l1` ($L = 1.0\,\mu\text{m}$, off by default to keep run times short).
- **Known problem (2026-12-23):** the simulated linear current is about twice the measured one at equal gate drive (NMOS +91 to +98 %, PMOS +104 to +124 %, L = 0.30 µm). The real gate length and series resistance of this lot are not settled; see `suprem4/doc/ucb161_calibration_findings_20261223.md`, section 14.
- **Models:** The SUPREM-IV model set of `ucbcmos161`, recalibrated 2026-12-23 with OED and TED on (`oxide stress.dep=false` for viscous LOCOS stability) and Genius `IALM` mobility (`vandort=on`, `poly_depletion=on`, `qf=1e10`, Table 6 contact resistance `3 / 2.3 Ω·µm`).
- **Companion STI split:** `decks/ucbcmos180_sti/`

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`) and choose **Examples → UCB CMOS 180**.
2. Click **▶ Run wafers** to run SUPREM-IV and the Genius $I_D$–$V_G$ / $I_D$–$V_D$ sweeps for `nmos_l03` and `pmos_l03`.
3. Click **📄 Report** to regenerate the self-contained HTML report comparing against Table 6 measurements.

## Modeling notes

- **Gate & screen oxidation times:** Dry O₂ times (67 min for the 250 Å screen oxide; 37 min at 850 °C + 30 min N₂ at 900 °C for the 7.7 nm gate oxide) are adjusted to match the measured Table 6 thicknesses.
- **10 keV BF₂ LDD:** Uses single `pearson` because 10 keV lies below the dual-Pearson table range.
- **Flow end:** Stops after titanium salicide; PSG, contact cuts, and metal routing are omitted (contacts sit on the TiSi₂ regions).
