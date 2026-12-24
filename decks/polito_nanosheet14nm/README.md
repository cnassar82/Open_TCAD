# CMOS gate-all-around nanosheet FETs (3D)

Bulk n- and p-channel nanosheet FETs simulated in 3D from process to $I_D$–$V_G$, after M. Pelosi, *From FinFET to Nanosheet Si-SiGe GAAFET*, M.S. thesis, Politecnico di Torino (2021). The thesis is itself a simulation study (Sentaurus), so its values are a **simulation reference, not measured data**.

> **Work in progress.** The curves are close to the thesis's devices *with* substrate isolation. This deck has no such isolation, and the leakage the thesis finds without it is missing here (see below).

- **Device:** 14 nm gate; three sheets 22 nm wide and 7 nm thick, 8 nm apart; 1 nm SiO2 + 1 nm HfO2 all around; 5 nm nitride inner spacers; source/drain grown by selective epitaxy at 2e21 cm⁻³.
- **Devices in `layout/devices.json`:** `ngaa` and `pgaa`. One deck makes both.
- **Source/drain:** silicon. The thesis's stressed devices (Si:C with 3 % C for `ngaa`, SiGe with 75 % Ge and pure Ge for `pgaa`) are in `process.in` as comments. **They have not been run through the electrical test**, and also need a `stress channel=110` card after the last anneal, as in `polito_finfet5nm`.

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`) and open `process.in`.
2. Click **▶ Run wafers**. The whole run takes about 1 hour 40 minutes on a 4-core GitHub runner with both devices solved at once (Settings, 3D concurrency limit 2), and about twice that with the default limit of 1. Each device needs up to 2.6 GB.
3. Click **📄 Report** for the HTML report.

The results below are from a complete run in the Wafer Fab page (24 December 2026).

## Results (silicon source/drain)

Currents are for the whole device. "Isolated" is the thesis's device with a trench etched into the substrate: 5–7 nm deep for n, 7 nm for p.

| n-channel | Thesis, not isolated | Thesis, isolated | This deck |
|---|---|---|---|
| $I_D$ at $V_G$ = $V_D$ = 1 V | 157 µA | 102–104 µA | **103 µA** |
| Subthreshold swing | 92 mV/dec | 74–82 mV/dec | 76 mV/dec |
| DIBL | 111 mV/V | 68–94 mV/V | 60–73 mV/V |
| $V_T$ (**fitted**) | 0.479 V | 0.441–0.471 V | 0.450 V |

| p-channel | Thesis, not isolated | Thesis, isolated | This deck |
|---|---|---|---|
| $I_D$ at $V_G$ = $V_D$ = −1 V | 95 µA | 65 µA | **73 µA** |
| Subthreshold swing | 68 mV/dec | 76 mV/dec | 77 mV/dec |
| DIBL | 108 mV/V | 101 mV/V | 60–72 mV/V |
| $V_T$ (**fitted**) | −0.431 V | −0.438 V | −0.432 V |

- $V_T$ is extrapolated from the steepest part of the curve at $|V_D|$ = 1 V, and the swing is the steepest step at $|V_D|$ = 1 V.
- DIBL here is the shift at 10 nA to 1 µA between $|V_D|$ = 0.1 V and 1 V. The thesis takes it from extrapolated thresholds at 0.05 V and 1 V, so the two compare only roughly.

## The missing substrate leakage

Without isolation, the thesis's gate also turns on a "parasitic transistor" at the top of the substrate, and its n device already carries 80 nA at $V_G$ = 0. Here `ngaa` carries 0.06 nA there. At 1 V the three sheets share its current almost equally, and only about 2 % flows in the substrate.

The cause is not settled. Two possibilities, neither tested:

- **The thesis's mesh:** in its printed deck, the fine mesh under the gate stops 6 nm above the substrate surface.
- **Doping depth:** the source/drain phosphorus reaches 3–4 nm into the substrate here. The thesis does not give its depth.

## Key assumptions

- **Gate work function:** 4.69 eV (n) and 4.82 eV (p), fitted to the thesis's $V_T$ because it gives none. The threshold is therefore not a check of the model.
- **Doping:** the substrate (2e18 cm⁻³) and the sheets (1e15 cm⁻³) are set directly, as the thesis's deck does after its implants.
- **Epitaxy:** grown from the exposed silicon. The {111} rate, 0.75 of the (100) rate, was chosen so that the growth from the three sheets merges; it is not measured. The thesis inserts a drawn shape instead, so the two look different.
- **Quantum confinement:** density gradient, for electrons in `ngaa` and holes in `pgaa`.
- **Mobility:** Lombardi, with default silicon parameters. The thesis uses a different model, without surface roughness.
- **Gate metal:** one metal in place of the thesis's TiN/TaN/TiN/TiAl/W stack.
- **Contacts:** ideal, without silicide resistance.
- **Mesh:** half the sheets, with a symmetry plane at mid-width.

## Files

- `process.in` — the 3D mask deck with `#|` report annotations.
- `genius/ngaa.inp`, `genius/pgaa.inp` — contacts, device models and the $I_D$–$V_G$ tests.
- `layout/polito_nanosheet14nm.gds`, `layout/devices.json`, `layout/make_layout.py` — the layout, the 3D windows and their mesh settings.
- `reference/polito_nanosheet14nm.json` — the thesis's printed values.
