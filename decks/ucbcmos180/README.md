# UCB CMOS180 (0.35 µm LOCOS Baseline)

Single mask-driven process deck for UC Berkeley Microlab's fourth 6-inch 0.35 µm twin-well, dual-poly, Ti-silicided LOCOS CMOS baseline run (L. Petho, A. Pongracz, *Baseline Report VI*, `process_flows/UCB/cmos180/EECS-2008-168.pdf`, Dec. 2008; Appendix B & Table 6).

- **Devices in `layout/devices.json`:** `nmos_l03`, `pmos_l03` ($W/L = 2.5/0.30\,\mu\text{m}$, default — matching Table 6 & Figs. 5–8) and `nmos_l1`, `pmos_l1` ($L = 1.0\,\mu\text{m}$).
- **Model set:** Calibrated 2026 SUPREM-IV models + universal v0.15 Genius `IALM` (`vandort=on`, `poly_depletion=on`, `qf=1e10`, Table 6 contact resistance `3 / 2.3 Ω·µm`).
- **Pre-built HTML Report:** `docs/examples/ucbcmos180.html`
- **Companion STI split:** `decks/ucbcmos180_sti/`
