# m60 short channel, PMOS L = 0.4 um (2026-12-02)

Source structure: m59 pmos_trap1e14_L0.4 (QM + P trap 1e14). Tool: junction.py <str> [x for vertical xj].

## Against Fig. 18b (same wafer as the L = 2 calibration; digitized from baselinerptIV.pdf p. 28)
| | Vt(0) | Vt(1) | Vt(3) | g1 | g2 |
|---|---|---|---|---|---|
| Fig. 18b L=0.4 | -0.567 | -0.765 | -0.960 | 0.433 | 0.367 |
| sim L=0.4 | -0.533 | -0.739 | -0.942 | 0.451 | 0.382 |
Gamma matches Fig. 18b; Table 8 gamma (0.33/0.31) comes from other wafers/methods. Remaining error:
excess roll-off 71 mV vs 35 mV measured (L 2 -> 0.4) at Vbs = 0.

## Metallurgical junctions (net active doping sign change)
| | overlap/side under gate | Lmet (drawn 0.4) | Delta L | Table 8 Delta L (BSIM fit) |
|---|---|---|---|---|
| NMOS (m56 L0.4) | 26-33 nm | 0.335-0.346 | 0.054-0.065 | 0.048 |
| PMOS | 59-61 nm | 0.280 | 0.120 | 0.05 |
PMOS steps: after the spacer TEOS anneal (900 C 30 min N2) 45-49 nm; S/D RTA adds ~12 nm.
PMOS S/D vertical xj 0.30-0.315 um (Table 8 0.26). Table 8 Delta L is a BSIM lint fit
(App. PMOS lint +41 nm/side with toxm 15 nm, NMOS lint -49 nm): weak data, use Vt roll-off.
Suspect: BF2 P-LDD boron fully mobile (deck uses boron act.tau.0=0 to avoid the activation-kinetics
Newton stall; no clustering/fluorine), so the LDD spreads too far laterally.
