# RIT 10 nm FinFET (3D)

A bulk n-FinFET simulated in 3D from process to $I_D$–$V_G$, after A. M. Walke, *Design Strategies for Ultralow Power 10nm FinFETs*, M.S. thesis, Rochester Institute of Technology (2017). The thesis is a simulation study (Silvaco Victory Process and Victory Device), so this example compares one simulator with another. There is no measured silicon in it.

- **Device:** 20 nm gate; fin 6 nm wide and 40 nm tall above the isolation oxide; 0.5 nm SiO2 + 1.9 nm HfO2 (0.83 nm EOT); metal gate of 4.6 eV; boron punch-through stop under the fin; arsenic source/drain that overlaps the gate by 1 nm (thesis device "OL1").
- **Devices in `layout/devices.json`:** `fin_t6` (default), and `fin_t8`, `fin_t12`, `fin_t14` with wider fins. **Only `fin_t6` has been run through the electrical test.**
- **Reference data (`reference/rit_finfet10nm.json`):** curves digitized from the thesis's Figs. 3.4 and 5.7, and its Table 4.1 values.

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`) and choose **Examples… → rit_finfet10nm**. `process.in` opens with `fin_t6` selected.
2. Click **▶ Run wafers**. The 3D process takes under a minute. The $I_D$–$V_G$ test (two drain voltages, −0.4 to 0.75 V) took 52 minutes on one core of a busy desktop, and Genius used about 0.7 GB.
3. Click **📄 Report** for the HTML report with the thesis curves overlaid.

**Overlap and underlap.** `grow=` on the `doping arsenic` line of `process.in` places the 1e19 cm⁻³ contour against the gate edge: `-0.001` is the thesis's 1 nm overlap, `0.001` its 1 nm underlap and `0.004` its 4 nm underlap. The thesis's curves for the two underlap devices are in the reference file; they have not been compared with this deck yet.

## Results (`fin_t6`, no fitted parameters)

Currents are per µm of fin perimeter, $2H_{fin} + T_{fin}$ = 86 nm.

| Quantity | Thesis (OL1) | This deck |
|---|---|---|
| Subthreshold swing, $V_D$ = 0.05 V | 70.9 mV/dec | 67 mV/dec |
| DIBL | 57.5 mV/V | 46 mV/V (constant current) |
| $V_T$ | 0.313 V | 0.345 V (peak of the second derivative, $V_D$ = 0.05 V) |
| $I_D$ at $V_G$ = $V_D$ = 0.75 V | about 475 µA/µm | 504 µA/µm |
| Peak $g_m$, $V_D$ = 0.75 V | 1.18 mS/µm | 1.43 mS/µm |
| $I_D$ at $V_G$ = 0, $V_D$ = 0.75 V | 2.4 nA/µm | 0.86 nA/µm |
| $I_D$ at $V_G$ = −0.2 V, $V_D$ = 0.75 V (tunneling) | 1.5 nA/µm | 2.4 nA/µm |

**The thesis's own curves differ.** Its Fig. 5.7 (OL1) and Fig. 3.4 (the 20 nm validation device) are 55–75 mV apart in gate voltage at $V_D$ = 0.75 V. This deck lies between them: 47–51 mV to the right of Fig. 5.7, and 16–24 mV to the left of Fig. 3.4 (5–12 mV at $V_D$ = 0.05 V). The threshold therefore cannot be judged more closely than that.

## Key assumptions

- **Work function:** 4.6 eV, the value in the thesis's text. Its device deck uses 4.5 eV.
- **Quantum confinement:** density gradient (`physics quantum=on`) in place of the thesis's Bohm quantum potential. On a 6 nm slab the electron density is 1.1–1.3 times a Schrödinger–Poisson solution (`suprem4/tests/test_genius_quantum.py`).
- **Tunneling:** `bbt=local` is the thesis's eq. 3.5 with the coefficients of its deck; those in its text differ. The equation depends on the field alone, so it gives a small current even without a drain bias. `bbt=hurkx` removes that, and gives about 100 times less leakage with these coefficients.
- **Source/drain:** an analytic arsenic profile, as in the thesis, with no source/drain implant or anneal simulated.
- **Mobility:** Lombardi, with default silicon parameters. The higher peak $g_m$ is not explained.
- **Mesh:** half the fin, with a symmetry plane at mid-fin. The Results table and report count the whole device.

## Files

- `process.in` — the 3D mask deck with `#|` report annotations.
- `genius/finfet.inp` — contacts, device models and the $I_D$–$V_G$ test, for every fin width.
- `layout/rit_finfet10nm.gds`, `layout/devices.json`, `layout/make_layout.py` — the layout, the 3D windows and their mesh settings.
- `reference/rit_finfet10nm.json`, `reference/csv/` — the thesis's curves and values.
