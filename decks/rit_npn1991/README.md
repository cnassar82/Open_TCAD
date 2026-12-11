# RIT 1991 N-well Bipolar NPN

Single mask-driven process deck for the vertical NPN of RIT's first bipolar process, from A. R. La Pietra's M.S. thesis, *Establishing a bipolar fabrication service for analog circuit realization at the Rochester Institute of Technology* (RIT, March 1991; `process_flows/RIT/RIT_1991_NPN_Process'.pdf`).

- **Technology:** triple-diffused NPN, five masks, 10 µm rules, no buried layer or epitaxy. Phosphorus 8e12 cm⁻² at 110 keV into p-type (100) silicon (3e15 cm⁻³), driven 8 h in O2 and 40 h in N2 at 1150 °C (N-well collector, about 7 µm deep). Boron-nitride and phosphorus planar solid sources for the base and the emitter. The emitter diffusion also forms the collector-contact plug. Aluminum, 450 °C sinter.
- **Device in `layout/devices.json`:** `npn`, the 30 µm × 30 µm-emitter minimum transistor of the thesis's Figure 4.3 in a symmetric version: mirrored through the emitter centre (a base contact and a collector on each side), so only the right half (110 µm, from the emitter centre to 15 µm beyond the N-well) is simulated. The p guard ring is left out; the substrate contact is the wafer backside. Genius currents are scaled by 60 (two halves, 30 µm long). Vertical profiles are the thesis device's; base and collector resistances are lower.
- **Reference data (`reference/rit_npn1991.json`):**
  - Measured: base, emitter and pinch sheet resistances, gain, Early voltage and BVCEO of the second and third runs, the Ic and Ib against Vbe of Table 6.2, and the extracted SPICE parameters.
  - The author's SUPREM-III junction depths and Gummel number.
  - The hand-calculated device parameters (Table 3.3).

## How to run in Open TCAD Workbench

1. Choose **Examples → RIT 1991 N-well bipolar NPN**: `process.in` opens with `npn` selected.
2. Click **Run** (`F5`): the SUPREM-IV process, then the Genius tests of `genius/npn.inp` (a Gummel plot and an IC–VCE family at fixed base currents).
3. Open **DOE results → Build project report** for the HTML report.

## Key assumptions

- **Diffusion model:** Fermi (`method fermi`), the model class of the author's SUPREM-III deck. The point-defect model (`two.d`) now runs the flow in 1D, but its oxidation-enhanced diffusion widens the base under the emitter (pinch resistor 1.9 kΩ/sq against the measured 23.4 kΩ/sq), so the deck keeps Fermi.
- **Planar sources:** a fixed surface concentration on the exposed silicon. Phosphorus is at its solid solubility (`diffuse … phosphorus solid.sol`, as in the SUPREM-III deck). Boron is 2.5e20 cm⁻³ (`gas.conc=`), fitted to the measured 225 Ω/sq base; boron's solid solubility gives about 360 Ω/sq.
- **Phosphorus tail (the NPN fit):** the Fermi model lacks the tail diffusion of a high-concentration phosphorus emitter, so the emitter is too shallow and the base under it too wide (pinch resistor 2.0 kΩ/sq, gain about 5). The deck multiplies phosphorus's doubly-charged pair diffusivity by 2.85 (`phosphorus silicon Dvmm.0=126`), fitted to the measured pinch resistor in a mesh-converged 1D column; the same factor gives the emitter 6.7 Ω/sq (measured 7). The pinch resistor is read at zero bias, with both junctions' depletion (sheet resistance with depth `buried`).
- **Emitter drive:** 15 min at 1050 °C in wet O2, the factory process's time (the process set it from a gain test after the emitter deposition).
- **Grid:** 20 nm rows to 2.5 µm (about 24k points): near punch-through the base's charge is sensitive to the junction positions. The 2D pinch resistor reads about 35 % above the converged 1D value.
- **Well-drive ambient:** dry O2, as in the factory process and the SUPREM-III deck; this grows the factory's 7500 Å. The thesis text says steam.
- **Electrical:** Genius solves 1 µm of one half-cell. The tests' base currents are the thesis's divided by 60 (two halves, 30 µm long), and the report multiplies currents by 60.

## Files

- `process.in` — the mask deck with `#|` report annotations.
- `genius/npn.inp` — Genius input (GDS-label contacts, device models, bipolar tests).
- `layout/rit_npn1991.gds`, `layout/devices.json`, `layout/make_layout.py` — layout and device cut.
- `reference/rit_npn1991.json` — reference data labeled by provenance.
