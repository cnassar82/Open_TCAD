# RIT 1991 N-well Bipolar NPN

Single mask-driven process deck for the vertical NPN of RIT's first bipolar process, from A. R. La Pietra's M.S. thesis, *Establishing a bipolar fabrication service for analog circuit realization at the Rochester Institute of Technology* (RIT, March 1991; `process_flows/RIT/1991-NPN/RIT_1991_NPN_Process'.pdf`).

- **Technology:** triple-diffused NPN, five masks, 10 µm rules, no buried layer or epitaxy. Phosphorus 8e12 cm⁻² at 110 keV into p-type (100) silicon (3e15 cm⁻³), driven 8 h in O2 and 40 h in N2 at 1150 °C (N-well collector, about 7 µm deep). Boron-nitride and phosphorus planar solid sources for the base and the emitter. The emitter diffusion also forms the collector-contact plug. Aluminum, 450 °C sinter.
- **Device in `layout/devices.json`:** `npn`, the 30 µm × 30 µm-emitter minimum transistor of the thesis's Figure 4.3 in a symmetric version: mirrored through the emitter centre (a base contact and a collector on each side), so only the right half (110 µm, from the emitter centre to 15 µm beyond the N-well) is simulated. The p guard ring is left out; the substrate contact is the wafer backside. Genius currents are scaled by 60 (two halves, 30 µm long). Vertical profiles are the thesis device's; base and collector resistances are lower.
- **Reference data (`reference/rit_npn1991.json`):**
  - Measured: base, emitter and pinch sheet resistances, gain, Early voltage and BVCEO of the second and third runs, the Ic and Ib against Vbe of Table 6.2, and the extracted SPICE parameters.
  - The author's SUPREM-III junction depths and Gummel number.
  - The hand-calculated device parameters (Table 3.3).

## How to run in Open TCAD Wafer Fab

1. Choose **Examples → RIT 1991 N-well bipolar NPN**: `process.in` opens with `npn` selected.
2. Click **▶ Run wafers**: the SUPREM-IV process, then the Genius tests of `genius/npn.inp` (a Gummel plot and an IC–VCE family at fixed base currents).
3. Click **📄 Report** for the HTML report.

## Key assumptions

- **Diffusion model:** Fermi (`method fermi`), the model class of the author's SUPREM-III deck. The point-defect model (`two.d`) now runs the flow in 1D, but its oxidation-enhanced diffusion widens the base under the emitter (pinch resistor 1.9 kΩ/sq against the measured 23.4 kΩ/sq), so the deck keeps Fermi.
- **Planar sources:** a fixed surface concentration on the exposed silicon. Phosphorus is at its solid solubility (`diffuse … phosphorus solid.sol`, as in the SUPREM-III deck). Boron is 2.2e20 cm⁻³ (`gas.conc=`), fitted to the measured gain; that is above SUPREM-IV's boron solubility at 950 °C (9.1e19 cm⁻³), so it is an effective value.
- **The NPN fit:** the Fermi model lacks the tail diffusion of a high-concentration phosphorus emitter (kink and tail, emitter push) and the oxidation-enhanced diffusion of the wet-O2 base drives, so with the standard models the base under the emitter is 0.75 µm wide (Early voltage about -16 V, gain about 5). The deck raises phosphorus's doubly-charged pair diffusivity to `Dvmm.0=175` (4 times the calibrated set's) and boron's diffusivity 1.7 times (`Dix.0`, `Dip.0`); `genius/npn.inp` sets the silicon lifetime to 1.2 µs (`TAUN0`, `TAUP0`; Genius's default is 0.1 µs) to the measured base current of Table 6.2. In 2D (2026-12-24): gain 92 at the thesis's base currents, 81 at the Gummel peak (measured 83 ± 17, third run), Early voltage -53 V (measured -73 ± 44; three runs with slightly different meshes gave 76 to 81 at the peak and -53 to -59 V), NF 1.01 and NE 1.17 (SPICE fit 1.064 and 1.591), junctions under the emitter at 1.91 and 2.59 µm (SUPREM-III: 1.42 and 2.58).
- **Boron segregation changed on 2026-12-23** to the value recalibrated on UCB CMOS161. More boron now goes into the oxide: the earlier source concentration, 7.5e19 cm⁻³, gave a gain of 423 and an Early voltage of -8 V, so it was refitted on 2026-12-24 (1.6e20 cm⁻³ gives a gain of 98, 2.2e20 cm⁻³ 76 to 81).
- **What the fit gives up:** the base contact reads 313 Ω/sq (measured 225), the emitter 5.7 Ω/sq (measured 7) and the pinch resistor 6.4 kΩ/sq (measured 23.4 kΩ/sq; SUPREM-III 1.0 kΩ/sq), read at zero bias with both junctions' depletion (sheet resistance with depth `buried`). The saturation current is 0.81 fA against the extracted 58.7 fA (Table 6.2): the measured pinch resistor's base charge, 3.6 times below the simulated, would raise it only about 3.6 times, so the extracted IS is some 20 times above what the 30 µm × 30 µm emitter gives with either base.
- **Emitter drive:** 15 min at 1050 °C in wet O2, the factory process's time (the process set it from a gain test after the emitter deposition).
- **Grid:** 20 nm rows to 2.5 µm (about 24k points): near punch-through the base's charge is sensitive to the junction positions. In a 1D column, 20 nm rows read the pinch resistor about 35 % above the converged value.
- **Well-drive ambient:** dry O2, as in the factory process and the SUPREM-III deck; this grows the factory's 7500 Å. The thesis text says steam.
- **Electrical:** Genius solves 1 µm of one half-cell. The tests' base currents are the thesis's divided by 60 (two halves, 30 µm long), and the report multiplies currents by 60.

## Files

- `process.in` — the mask deck with `#|` report annotations.
- `genius/npn.inp` — Genius input (GDS-label contacts, device models, bipolar tests).
- `layout/rit_npn1991.gds`, `layout/devices.json`, `layout/make_layout.py` — layout and device cut.
- `reference/rit_npn1991.json` — reference data labeled by provenance.
