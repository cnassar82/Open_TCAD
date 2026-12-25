# Device Simulation (Genius)

After SUPREM-IV produces a device's final 2D structure (or after a 2.5D/3D mesh is assembled in Wafer Fab), Open TCAD converts the mesh and active doping to a Genius structure, places the electrodes, writes the physical models, runs the electrical tests in Genius (in parallel across **Workers** in **Wafer Fab**), and extracts standard MOSFET, capacitor, and bipolar parameters. In a mask deck, all of this lives in one Genius input file per device, `genius/<device>.inp`, editable in Wafer Fab's **Electrical** view (syntax in [Device Genius Files](#device-genius-files)).

## The device mesh

Genius does not solve on the process mesh. After the last process step the Wafer Fab runs `regrid device`, which writes a separate device copy, `study-device-mesh.str`; the process result itself is still saved as `study-device.str`. The device copy changes only the mesh:

- every boundary and interface vertex is kept, so the geometry and contacts stay exactly as the process left them;
- the doping is transferred with its inventory conserved;
- thin gate dielectrics are layered;
- the silicon under them gets a structured layer of right-angled cells, with a first row 1 nm deep, spacings growing by 1.3 and a total depth of 25 nm. This goes under poly and metal gates on up to 0.1 µm of oxide (**Device mesh: thickest gate oxide** in **Settings**), and on for 25 nm past the gate's edges, where the current leaves the channel;
- a poly gate gets the same rows on its side of the oxide, which resolve its depletion layer (`poly_depletion=on`).

The process mesh is sized for dopants: its first row under the gate is 2–6 nm deep, with obtuse cells in the current path. On it, one 0.4 µm NMOS of fixed doping gave a linear transconductance that spread by a factor of 2.6 across meshes. On the device mesh the spread is 2 %, and halving the first row moves it by about 1 %. If the device mesh cannot be built, SUPREM says so in the run log and Genius uses the process mesh.

`regrid device` can also be used in a deck (see [Process Modeling](process-modeling.md) and [Meshing Strategy & Best Practices](meshing.md)). `surf.first` and `surf.depth` set the layer, and `dpsi=` (V) also refines junctions by the equilibrium potential.

## Electrodes

- **From GDS labels.** `CONTACT Type=OhmicContact ID=source` puts the electrode `source` on the conductor (aluminum, silicide, poly or molybdenum) under the GDS text label `source` in the device's cut. `Label=` names another label; `Label=backside` puts the electrode on the wafer backside; `Label=a+b` wires the conductors under several labels to one electrode (Kelvin force and sense fingers, `decks/rit_siog_tft`); `Material=` picks one conductor when several lie under a label.
- **Gates.** A `GateContact` needs `WorkFunction=` (eV): 4.17 for n⁺ poly, 5.29 for p⁺ poly, 4.10 for aluminum, 4.6 for sputtered molybdenum. With `physics poly_depletion=on` the poly gate stays a doped semiconductor (Genius PolySi), so gate depletion follows the simulated poly doping (capped by `poly_active_max`).
- **Contact resistance.** `physics contact_res=` (Ω·µm) adds a series resistance to every ohmic contact, for example the measured extrinsic resistance of UCB CMOS161.
- **Manual contacts.** For a deck without a layout, **Assign contacts to checkpoint** lets you click the regions of a `.str` that form each electrode.

## Physical Models

The `physics` card stands in for the Genius `BOUNDARY`, `PMI` and `MODEL` cards of every region and interface of the exported mesh:

| Option | Meaning |
|---|---|
| `mobility=` | `IALM` (inversion and accumulation layer mobility: Klaassen bulk, Lucent surface phonon and roughness, interface Coulomb scattering; published parameters, with one charge per process: `nint=`), `Lucent`, `Philips`, `Lombardi`, `HP`, `Constant`, or the Genius default |
| `vandort=on` | van Dort quantum correction of the inversion layer (with the corrected $\Delta E_g/2$ band-gap split) |
| `qf=` | fixed charge on every Si/insulator interface, cm⁻² |
| `dit=` | interface traps, cm⁻² eV⁻¹, uniform over the gap (acceptor-like above midgap, donor-like below) on every Si/insulator interface |
| `nint=` | interface charge that scatters the channel carriers in `IALM`, cm⁻² (Genius's `NINT`). It lowers the mobility and leaves the threshold alone. It belongs to the process, so use one value for its NMOS and PMOS. Not set: Genius's default; 0: no such scattering |
| `fermi=on` | Fermi–Dirac instead of Boltzmann statistics |
| `poly_depletion`, `poly_active_max` | semiconducting poly gate and its active-doping cap, cm⁻³ |
| `contact_res` | series resistance on the ohmic contacts, Ω·µm |
| `quantum=on`, `holes` | density-gradient quantum correction for electrons (`on`) or holes (`holes`, for a PMOS) in silicon (Genius `QDDM`), for thin fins and films where both surfaces confine the carriers. Replaces `vandort`. Used and checked in 3D; the 2D deck is written but not validated |
| `bbt=` | band-to-band tunneling (gate-induced drain leakage). `local`: from the field alone, $G = A F^{P} e^{-B/F}$. `hurkx`: the same times Hurkx's carrier factor, which can lower the leakage by 100×. Set `A.BTBT`, `B.BTBT` and `P.BTBT` with a `PMI … Type=Band` card (`decks/rit_finfet10nm/genius/finfet.inp`) |
| `damping` | Newton damping scheme |

IALM's surface phonon and roughness terms have their published values (Darwish et al. 1997: `DN.LUC` = 3.58e18, `DP.LUC` = 4.1e15). What differs between processes is the interface charge that scatters the carriers (`NINT`, with `D1N.COUL` = 2.0e14 and `D1P.COUL` = 1.07e14 V⁻¹s⁻¹): 2e10 cm⁻² fits UCB's 1.3 µm CMOS150, 3e11 CMOS161 and 8e11 RIT's Sub-CMOS. The default, 2e11, is for processes without data. For carriers in silicon of their own type (an accumulation layer: holes in a p-type film), the interface scattering counts at `ACC.COUL` = 0.25 and the roughness at `ACC.SR` = 0.0 (`Genius-TCAD-Open/src/material/Si/Si_mob_IALM.cc`). These defaults were set on the silicon-on-glass PFET with a device mesh too coarse for its channel. That example now sets both to 1 (`decks/rit_siog_tft/genius/pfet.inp`); do the same for other transistors that work in accumulation.

Give a device its series resistance (`contact_res=`) and its electrical width before fitting the charge. Without them the charge comes out too high: the resistance and the lost width of a short, narrow transistor lower the current in the same way as a poor mobility. Fit on long or several channel lengths, and use one charge for the NMOS and the PMOS of a process.

The model needs a device mesh (a 1 nm first silicon row, see [The device mesh](#the-device-mesh)). On a coarse mesh the inversion layer is not resolved and the same parameters give different currents. Set the charge of a process with `nint=` on the `physics` card. To try other IALM parameters on one device, add a card such as `PMI Region=region_0 Type=Mobility Model=IALM real<DN.LUC>=2e18` before the first `test` card, naming the silicon region of that device's export (the `PMI … Model=IALM` line of the generated `device.inp` in the test's folder shows it).

Genius cards placed before the first `test` card (`MODEL`, `PMI`, …) go into every test's run; a `METHOD` card replaces the generated one. Bipolar devices set their lifetimes with Genius's own cards (`decks/rit_npn1991/genius/npn.inp`).

Genius solves a 1 µm wide slice: currents are per µm of width. Reports and the viewer scale them to a drawn width (`width=` in `@curve`, **Device width** in the viewer).

### Stress

A 3D wafer whose deck has a `stress` card ([3D Devices](process-3d.md#stress)) takes its stress to Genius with the mesh; nothing needs switching on. In silicon it does two things:

- **Bands:** deformation potentials for the three conduction valley pairs and the two valence bands (Bir and Pikus). The device then turns on at a slightly lower gate voltage.
- **Mobility:** first-order piezoresistance, $\mu = \mu_0 (1 + t)$ with $t = -\pi : \sigma$ along the current, on the low-field mobility of the Lombardi and IALM models. The coefficients are Smith's for lightly doped silicon (`PI11N`, `PI12N`, `PI44N`, `PI11P`, `PI12P`, `PI44P`, in 1/Pa).

The saturation velocity stays unchanged unless a share of $t$ is given: `PMI Region=silicon Type=Mobility Model=Lombardi real<PI.SATP>=0.27`. The first-order law is meant for a few hundred MPa. Beyond about 1 GPa it overestimates or underestimates the measured mobility, depending on direction and carrier, so treat those currents as trends.

## Electrical Tests

| Test card | Sweep | Main options |
|---|---|---|
| `test transfer` | ID–VGS at a linear drain bias, optionally a high one (DIBL) and several body biases (γ) | `vds`, `vgs.stop`, `vgs.start`, `vgs.step`, `vds.high`, `body`, `vbs`, `criterion`, `phi_b`, `ramp` |
| `test output` | ID–VDS family over a list of gate biases | `vgs`, `vds.stop`, `vds.step`, `ramp` |
| `test bvdss` | off-state drain ramp with impact ionization (Valdinoci, gradient-of-quasi-Fermi driving force) and a curve tracer through the breakdown knee | `vds.stop`, `criterion`, `impact`, `region` |
| `test cv` | quasi-static gate C–V | `vg.start`, `vg.stop`, `vg.step`, `x_center`, `half_width` |
| `test gummel` | IC and IB against VBE at fixed VCE (bipolar) | `vce`, `vbe.stop`, `vbe.start`, `vbe.step`, `ramp` |
| `test icvce` | IC–VCE family at fixed base currents (bipolar, current-driven base) | `ib`, `vce.stop`, `vce.step` |
| `test custom` | your own `SOLVE` cards, no extraction | `prefix` |

Every test takes `prefix=` and the electrode names (`drain`, `gate`, `source`, `body`; for the bipolar tests `emitter`, `base`, `collector`). Biases are written in the device's own polarity: a PMOS file has negative voltages. The tests of a device run side by side, one per core, or one per *Genius CPU cores* cores when that Setting is above 1 (`TCAD_GENIUS_JOBS` overrides the count), and output families alternate the sweep direction so each curve starts from the converged end of the previous one.

The quasi-static C–V sweeps the gate in DC, integrates the gate charge with Gauss's law ($Q_g = \varepsilon_{\text{ox}} E_y$) over the gate-oxide triangles of each exported `.vtu` (around `x_center` ± `half_width`) and differentiates $C = dQ_g/dV_g$. This avoids upstream Genius's AC solver, which is unreliable on unstructured process meshes.

## Extracted Parameters

Each finished test writes `<prefix>.measurement.json` with its curves and results. They appear in **Extracted Results**, in DOE response tables, and in report `@check`, `@value` and `@trend` directives.

| Test | Result | Definition |
|---|---|---|
| transfer | `VT_V` | constant-current threshold at `criterion` (A; per µm of width for a 2D device, the current of the whole mesh in 3D) |
| | `VT_lin_V` | linear extrapolation from the peak transconductance (UCB Table 8 method) |
| | `VT_high_V`, `DIBL_mV_V` | threshold at `vds.high` and the drain-induced barrier lowering |
| | `SS_mV_dec` | subthreshold swing |
| | `gm_max_S`, `beta_A_V2` | peak transconductance and $\beta = g_{m,\max}/\lvert V_{DS}\rvert$ |
| | `Ion_A`, `Ioff_A` | on and off current (per µm) at the sweep's end and at VGS = 0 |
| | `gamma_V05` | body-effect coefficient from the thresholds at the body biases: ΔVT / (√(`phi_b` + \|VBS\|) − √`phi_b`). `phi_b` is the potential under the root, usually 2φF; use the convention of the data you compare with (UCB's Table 8 uses φB = kT/q ln(N/ni)) |
| bvdss | `BVDSS_V` | voltage between drain and source where the current reaches `criterion` (the load resistor of the curve tracer is not counted) |
| | `breakdown_near_V` | only when the current was lost after it rose at breakdown: the voltage of the last point before it; the curve gives no `BVDSS_V` |
| cv | `C_max_fF_um2`, `C_min_fF_um2`, `C_at_min_V` | accumulation (oxide) and minimum capacitance per µm², and the gate voltage of the minimum |
| gummel | `beta_max`, `beta_max_IC_A`, `beta_max_VBE_V` | peak current gain and where it occurs |
| | `NF`, `NE`, `IS_A`, `ISE_A` | IC and IB ideality factors and saturation currents (fit window above the VBE = 0 leakage) |
| icvce | `beta`, `IC_A`, `VA_V` | gain at the highest base current and the Early voltage (VCE-axis intercept, negative for an NPN; median over the curves) |

## Device Genius Files

A mask deck's devices run their electrical tests from Genius input files beside the deck, one per device: the device `nmos` runs `genius/nmos.inp`. A device's entry in `layout/devices.json` can name another file instead (`"genius": "nmos.inp"`), so several devices (for example the gate lengths of one transistor type) share one file. A device without a file runs only the process. `"default_devices"` in `devices.json` lists the devices a new design starts with.

Running wafers in the Wafer Fab runs, for each device, the process and then that device's file on the final structure ([Electrical tests](wafer-fab.md#electrical-tests)). After an edit of a device file only the electrical row runs again. **Set up tests…** and the **Electrical** view write and edit these files with forms.

A device file is Genius input. The Wafer Fab writes `IMPORT`, the electrodes, equilibrium and `END`, plus `GLOBAL` and `METHOD` unless the file has its own. Two cards of Open TCAD stand in for the parts that depend on the mesh the process makes, and `test` cards write the standard measurements:

```
physics mobility=IALM qf=1e10 vandort=on            # BOUNDARY / PMI / MODEL for every interface and region
CONTACT Type=GateContact  ID=gate WorkFunction=5.29
CONTACT Type=OhmicContact ID=source
CONTACT Type=OhmicContact ID=drain
CONTACT Type=OhmicContact ID=body Label=backside
METHOD  Type=DDML1 NS=Basic LS=MUMPS MaxIteration=80   # optional: replaces the generated METHOD
test transfer vds=-0.05 vds.high=-3.3 vgs.stop=-3.3 criterion=1e-7
test output   vgs=-1.1,-2.2,-3.3 vds.stop=-3.3
test custom   prefix=breakdown                      # a run of your own Genius cards:
SOLVE Type=DCSWEEP VScan=drain VStart=0 VStep=-0.5 VStop=-10 out.prefix=breakdown
```

- **`physics`**: `mobility` (Genius default, IALM, Lucent, Philips, Lombardi, HP, Constant), `qf` (interface charge, cm⁻²), `dit` (interface traps, cm⁻² eV⁻¹, uniform over the gap), `nint` (interface charge that scatters the channel carriers, cm⁻², IALM only), `fermi`, `damping`, `poly_depletion`, `poly_active_max` (cm⁻³), `vandort` (on/off), `contact_res` (Ω·µm on ohmic contacts). See [Device Simulation](#physical-models).
- **`CONTACT`**: the electrode `ID` sits on the conductor under the GDS label of the same name in the device's cut. `Label=` names another label, `Label=a+b` wires the conductors under several labels to one electrode (Kelvin force and sense fingers), and `Label=backside` puts it on the wafer backside. Use `Material=poly|aluminum|titanium|tisi2` only when separate conductors lie under the label. A `GateContact` needs `WorkFunction=` (eV).
- **`test`** (one Genius run each, with extraction):
    - `transfer`: `vds`, `vgs.stop`, and optionally `vgs.start`, `vgs.step`, `ramp`, `criterion` (VT current, A), `vds.high` (DIBL), `body` and `vbs` (body biases), `phi_b` (the potential in γ's square roots, usually 2φF).
    - `output`: `vgs` (gate biases, comma-separated), `vds.stop`, and optionally `vds.step` and `ramp`.
    - `bvdss`: `vds.stop`, and optionally `criterion`, `impact` (local/nonlocal) and `region`.
    - `cv`: `vg.start`, `vg.stop`, and optionally `vg.step`, `x_center` and `half_width`.
    - `gummel` (bipolar): `vce` (fixed VCE), `vbe.stop`, and optionally `vbe.start`, `vbe.step` and `ramp`. Extracts the peak gain, the IC and IB ideality factors (NF, NE) and IS.
    - `icvce` (bipolar): `ib` (base currents in A, comma-separated), `vce.stop`, and optionally `vce.step`. The base is current-driven; extracts the gain and the Early voltage (the VCE-axis intercept, negative for an NPN).
    - `custom`: `prefix=`, followed by your own Genius cards (no extraction).
    - Every test takes `prefix=` (output file names; defaults `transfer`, `output`, `bvdss`, `cv`, `gummel`, `icvce`) and electrode names (`drain`, `gate`, `source`, `body`, or for the bipolar tests `emitter`, `base`, `collector`; defaults are those names).
- Genius cards after a `test` card are added to that test's run. Genius cards before the first test (`MODEL`, `PMI`, …) go into every run before equilibrium. `{{name=value}}` factors work as in the process deck, and the DOE panel lists them.
- Write biases in the device's own polarity: a PMOS file has negative voltages.
