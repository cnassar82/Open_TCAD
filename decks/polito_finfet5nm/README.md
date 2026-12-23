# CMOS FinFETs with epitaxial source/drain (3D)

Bulk n- and p-FinFETs simulated in 3D from process to $I_D$–$V_G$, after M. Pelosi, *From FinFET to Nanosheet Si-SiGe GAAFET*, M.S. thesis, Politecnico di Torino (2021). The thesis is itself a simulation study (Sentaurus), so its curves are a **simulation reference, not measured data**.

> **Work in progress: the on-current is about 3 times too low.** Threshold is fitted and the swing is about 3–5 mV/dec too high, but both devices carry only a third of the thesis's current at 1 V. Use this example to learn the 3D process flow, not to predict drive current.

- **Device:** 25 nm gate; fin 5 nm wide and 8 nm tall above the isolation; 1 nm SiO2 + 1 nm HfO2; source/drain grown by selective epitaxy at 2e20 cm⁻³.
- **Devices in `layout/devices.json`:** `nfin` and `pfin`. One deck makes both.
- **Source/drain:** silicon. The thesis's stressed devices (Si:C with 3 % C for `nfin`, SiGe with 75 % Ge and pure Ge for `pfin`) are in `process.in` as comments. **They have not been run through the electrical test**.

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`) and open `process.in`.
2. Click **▶ Run wafers**. The 3D process takes one to two minutes per device. The $I_D$–$V_G$ curves took about 30 minutes per device on one core in 0.1 V steps, with 0.9 GB of memory. The shipped test uses 0.05 V steps and takes longer.
3. Click **📄 Report** for the HTML report with the thesis curves overlaid.

The results below come from the same steps run one by one, not from a complete Wafer Fab run.

## Results (silicon source/drain)

Currents are for the whole fin.

| Quantity | n: thesis | n: this deck | p: thesis | p: this deck |
|---|---|---|---|---|
| Gate voltage at 10 nA, $V_D$ = ±1 V (**fitted**) | 0.455 V | 0.459 V | −0.344 V | −0.357 V |
| Subthreshold swing | 63.7 mV/dec | 67 mV/dec | 62.9 mV/dec | 68 mV/dec |
| $I_D$ at $V_G$ = $V_D$ = ±1 V | 11.2 µA | **3.8 µA** | 11.4 µA | **3.4 µA** |
| DIBL (at 10 nA) | – | 16 mV/V | – | 21 mV/V |

The swing of `pfin` was read at $V_D$ = −0.1 V.

## Why the current is low

Known contributions, none of which explains the whole gap:

- **Resistance under the spacers.** The source doping ends about 6 nm before the gate metal starts, and the fin between them is nearly undoped. At $V_D$ = 1 V, 0.17–0.2 V is lost between the source and the start of the channel.
- **The doped base holds off the lower fin.** The 2e18 cm⁻³ substrate starts 2 nm below the fin. In `pfin`, 99 % of the current flows in the top 6 nm of the 8 nm. Moving this doping 10 nm deeper raised the current by 60 % at the same gate voltage, but the thesis describes the 10 nm layer used here.
- **The mobility model matters little.** At the same distance above threshold, the thesis's own model gives the same current in `nfin` and about 30 % more in `pfin`.
- **Not the cause:** leakage below the fin, the extension doping (about 1e17 cm⁻³ in the thesis's Fig. 2.28, 6–7e16 here for `pfin`), or a coarse mesh in the thesis. With 1–2 nm cells, as in its printed nanosheet deck, `nfin` gives 18 % *less* current here and a swing of 71 mV/dec.

The thesis states neither the spacer width nor the fin height, and does not print its FinFET deck. Both were scaled from its figures: the fin is 7.8 nm tall in Fig. 2.28 and 8.3 nm in Fig. 2.23, and the source and drain are about 37 nm apart in Fig. 3.2, as here.

## Key assumptions

- **Gate work function:** 4.70 eV (n) and 4.91 eV (p), fitted to the thesis's curves at 10 nA because it gives none. The threshold is therefore not a check of the model.
- **Doping:** set directly to the thesis's values, 2e18 cm⁻³ in the substrate and 1e15 cm⁻³ in the channel, without simulating the well implants.
- **Epitaxy:** grown from the exposed silicon, with {111} facets at half the (100) rate. The rate is assumed. The thesis inserts a drawn shape instead, so the two look different.
- **Gate oxide:** the thesis's text grows 1 nm thermally, on silicon only. This deck thins the dummy oxide to 1 nm, which also leaves the spacer walls bare. The deck the thesis prints is for its p nanosheet and *deposits* this oxide; its FinFET deck is not printed. With a deposited oxide, which also coats the spacer walls, the currents here are about 20 % lower.
- **Quantum confinement:** density gradient, for electrons in `nfin` and holes in `pfin`.
- **Mobility:** Lombardi, with default silicon parameters.
- **Contacts:** ideal, without silicide resistance.
- **Mesh:** half the fin, with a symmetry plane at mid-fin.

## Files

- `process.in` — the 3D mask deck with `#|` report annotations.
- `genius/nfin.inp`, `genius/pfin.inp` — contacts, device models and the $I_D$–$V_G$ tests.
- `layout/polito_finfet5nm.gds`, `layout/devices.json`, `layout/make_layout.py` — the layout, the 3D windows and their mesh settings.
- `reference/polito_finfet5nm.json`, `reference/csv/` — the thesis's digitized curves and values.
