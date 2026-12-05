# Device Simulation in the Workbench (Genius)

After SUPREM-IV produces a final 2D structure (`.str`), the workbench converts the mesh and active doping profiles to a Genius CGNS structure, applies your contact map and device physics models, runs the requested electrical sweeps in Genius, and extracts standard MOSFET and diode metrics.

## Contacts and Dual-Poly Gates

- **Manual contact map (`Assign contacts`):** Click regions on a representative `.str` file to label electrodes (`source`, `drain`, `gate`, `body`, or `backside`).
- **GDS-label contacts (`Contacts from GDS labels`):** Automatically resolves electrode positions per device from GDS text labels in `layout/devices.json`.
- **Gate work function & polysilicon gate:**
  - Metal or fixed-work-function gate: set `gate_wf` globally or per device in `devices.json` (for example `4.17 eV` for n+ poly NMOS, `5.29 eV` for p+ poly PMOS, or `4.10 eV` for aluminum metal-gate PMOS150).
  - Semiconducting polysilicon gate: enable **Poly gate as semiconductor** to model poly depletion directly from the simulated poly doping (`act.poly`).
- **Series contact resistance:** Optional per-electrode contact resistance ($\Omega\cdot\mu\text{m}$) can be specified per device to match measured extrinsic $R_{SD}$.

## Device Physics Models

Configured in the project's **Device models** panel:

- **Mobility:** **IALM** (Inversion and Accumulation Layer Mobility — default in Calibrated 2026), Lombardi, Lucent, or Philips.
- **Quantum-mechanical correction:** Check **van Dort QM** (applies `GENIUS_VANDORT=1` with the corrected $\Delta E_g / 2$ band-gap widening split) to capture inversion-layer charge quantization in thin gate oxides.
- **Interface charge & traps:** Fixed oxide charge $Q_f$ ($\text{cm}^{-2}$) and interface trap density $D_{it}$.
- **Polarity mirroring:** Setting `"type": "pmos"` in `devices.json` automatically mirrors sweep bias polarities so NMOS and PMOS share a single electrical test definition inside a project.

## Electrical Tests

- **$I_D$–$V_{GS}$ Transfer Sweep:** Linear and saturation drain biases ($V_D$) plus optional body-bias ($V_{BS}$) list for body-effect extraction.
- **$I_D$–$V_{DS}$ Output Family:** Drain sweeps across a list of gate biases $V_{GS}$.
- **$BV_{DSS}$ Breakdown:** Off-state drain ramp to a specified compliance current criterion.
- **Quasi-Static $C$–$V$ (MOS Capacitor):** Sweeps gate voltage in DC and integrates gate charge via Gauss's law ($Q_g = \varepsilon_{\text{ox}} E_y$) across the gate-oxide triangles in each exported `.vtu` file, then computes $C = dQ_g / dV_g$.

## Automated Parameter Extraction

From each completed sweep, the workbench extracts and records:

| Metric | Definition |
|---|---|
| `VT_cc_V` | Constant-current threshold voltage at a configurable normalized current criterion |
| `VT_lin_V` | Linear-extrapolation threshold voltage from peak transconductance $g_{m,\max}$ (UCB Table 8 method) |
| `beta_uA_V2` | Low-field transconductance parameter $\mu_{\text{eff}} C_{\text{ox}} (W/L)$ |
| `SS_mV_dec` | Subthreshold swing (mV/dec) |
| `DIBL_mV_V` | Drain-induced barrier lowering between low and high $V_D$ curves (mV/V) |
| `gamma_V05` | Body-effect coefficient from multi-$V_{BS}$ threshold shifts ($\text{V}^{1/2}$) |
| `Ion_uA_um`, `Ioff_uA_um` | On-state drive current and off-state leakage normalized per µm width |
| `Cox_fF_um2`, `Cmin_fF_um2` | Accumulation and minimum quasi-static gate capacitance per unit area |
