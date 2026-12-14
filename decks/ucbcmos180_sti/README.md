# UCB CMOS180 (Shallow Trench Isolation Split)

Single mask-driven process deck for the experimental Shallow Trench Isolation (STI) split of UC Berkeley's CMOS180 0.35 µm twin-well CMOS flow (L. Petho, A. Pongracz, *Baseline Report VI*, `process_flows/UCB/cmos180/EECS-2008-168.pdf`, Section 2.2, Table 1, and Appendix B STI split).

- **STI isolation sequence:** `250 Å` pad oxide → `2200 Å` nitride hard mask / CMP stop → `1.5 µm` deep dry Si trench etch → `250 Å` thermal liner oxidation on trench sidewalls & bottom → `2.0 µm` TEOS fill → native nitride-stop CMP (`etch nitride cmp`) → nitride & pad oxide strip.
- **STI-adjusted implants (Table 1):** Shallower N-well (`P 1e13 @ 50 keV`) and P-well (`B 5e12 @ 20 keV`), and NMOS $V_T$ implant (`BF2 3.1e12 @ 50 keV`).
- **Devices in `layout/devices.json`:** `nmos_l03`, `pmos_l03` ($W/L = 2.5/0.30\,\mu\text{m}$, default) and `nmos_l1`, `pmos_l1` ($L = 1.0\,\mu\text{m}$).
- **Pre-built HTML Report:** `docs/examples/ucbcmos180_sti.html`
- **Companion LOCOS baseline:** `decks/ucbcmos180/`
