# UCB CMOS180 (Shallow Trench Isolation Split)

Single mask-driven process deck for the Shallow Trench Isolation (STI) split of UC Berkeley's CMOS180 0.35 µm twin-well CMOS flow (L. Petho, A. Pongracz, *Baseline Report VI*, UCB/EECS-2008-168, Section 2.2, Table 1, and Appendix B STI split).

- **STI isolation sequence:** `250 Å` pad oxide → `2200 Å` nitride hard mask / CMP stop → `1.5 µm` deep dry Si trench etch → `250 Å` thermal liner oxidation on trench sidewalls & bottom → `2.0 µm` TEOS fill → CMP planarization stopping on the nitride layer (`etch nitride cmp`) → nitride & pad oxide strip.
- **STI-adjusted implants (Table 1):** Shallower N-well (`P 1e13 @ 50 keV`) and P-well (`B 5e12 @ 20 keV`), and NMOS $V_T$ implant (`BF2 3.1e12 @ 50 keV`).
- **Devices in `layout/devices.json`:** `nmos_l03` and `pmos_l03` ($W/L = 2.5/0.30\,\mu\text{m}$, default), plus optional `nmos_l1` and `pmos_l1` ($L = 1.0\,\mu\text{m}$, off by default).
- **Reference comparison:** Uses the Table 6 LOCOS baseline measurements as comparison targets (Baseline Report VI did not publish separate STI electrical measurements).
- **Companion LOCOS baseline:** `decks/ucbcmos180/`
- **Changed on 2026-12-25:** boron segregation, spacer width and the p-well, BF₂ and P⁺ implants follow `ucbcmos161`. The transistors have not been simulated electrically since.
- **Result (2026-12-24, before that change):** $V_T$ is 0.488 V (NMOS) and −0.418 V (PMOS) against 0.54 and −0.55 V in Table 6: too low. This deck still has the drawn 0.30 µm gate and no series resistance, unlike `ucbcmos180`. Swing is 84 / 83 mV/dec against 79 / 85. The mesh leaves about 7 % uncertainty in the linear current: four runs of 24 December with different meshes gave 34.3 to 37.4 µA/µm (NMOS, 3.3 V gate, 50 mV drain).

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`) and choose **Examples → UCB CMOS 180 STI**.
2. Click **▶ Run wafers** to run SUPREM-IV and the Genius electrical sweeps for `nmos_l03` and `pmos_l03`.
3. Click **📄 Report** to regenerate the self-contained HTML report.

## Modeling notes

- **`etch nitride cmp`:** In SUPREM-IV, `etch <material> cmp` planarizes all overlying films (here the 2.0 µm TEOS oxide) down to the top of the named stop material (`nitride`); it does not etch the nitride itself.
- **Mesh spacing:** Uses slightly coarser `grid.oxide=0.03` and Y spacing than `ucbcmos180` so the 1.5 µm trench and 2.0 µm TEOS fill stay within the 10k-node budget.
- **10 keV BF₂ LDD:** Uses single `pearson` because 10 keV is below the dual-Pearson table range.
