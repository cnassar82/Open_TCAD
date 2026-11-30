# UCB 0.35 µm CMOS with STI (CMOS180): plan

Status 2026-11-29: plan only. Work starts after the implant runs (m24) finish.

**Decisions (2026-11-29):**
1. The STI flow first. The LOCOS split only after STI runs end to end.
2. STI as documented, including the HF cleans that recessed the trench TEOS. Revisit
   only if it causes trouble.
3. Silicide follows the TSUPREM-4 model (§3.4).

## 1. Sources

- **[STI] UCB/EECS-2008-168, "0.35 µm CMOS process on six-inch wafers, Baseline
  Report VI" (Petho, Pongracz, Dec. 2008).**
  - The CMOS180 run: twin well, Ti-silicided, LOCOS, with an STI split on wafers 6–10.
  - App. B gives the full flow and the STI split (steps 19–23); Table 1 and Table 4 give
    the implants; Table 6 gives the measured device parameters.
  - **The flow to simulate.**
- **[TCAD] UCB/ERL M05/15, "Baseline Report IV" (Horvath, Parsa, Wong, Apr. 2005).**
  - The CMOS161 run, LOCOS, 0.4 µm.
  - App. C is a complete TSUPREM4 deck and App. D the MEDICI decks (QF 1e10).
  - Figs. 6–9 compare TSUPREM4 with SRP.
  - **Used for:** mask coordinates, the grid, how the authors adjusted the simulation
    (e.g. gate oxide forced to 8 nm), the silicide and RTA sequence, and a second
    validation point.

Text is extracted to `literature/text/{EECS-2008-168,baselinerptIV}.txt`. The PDFs stay
out of git.

## 2. The STI flow to M1 (CMOS180, App. B, STI split)

| # | step | simulation |
|---|---|---|
| 0 | p-type <100>, 20–60 Ω·cm | `initialize boron=3e14` (as in the TCAD deck) |
| 7, 12 | pad oxide 250 Å (1000 °C, 21 min dry, 15 min N2) + 2200 Å nitride | furnace + deposit |
| 8–11 | n-well: nitride + resist mask; **STI: P 50 keV 1e13**; nitride strip, 5:1 BHF | |
| 13–16 | p-well: **STI: B 20 keV 5e12**; nitride strip, BHF | |
| 17 | well drive-in 1100 °C, 150 min; BHF | |
| 18 | pad oxide 250 Å + **2200 Å nitride** (STI hard mask and CMP stop) | |
| 19–20 | STI photo; nitride, oxide and **Si trench 1.5 µm deep, 1.5 µm wide** | polygon etch |
| 21 | **liner oxidation** 250 Å, 1000 °C, 21 min dry | 2D oxidation of the trench |
| 22 | **2 µm PECVD TEOS** | deposit (fills the 1.5 µm trench) |
| 23 | **CMP, 2 µm removal, stops on nitride** | **new: CMP** |
| 24 | nitride strip (hot H3PO4); pad oxide 10:1 HF 60 s / BHF to dewet | wet etches recess the trench oxide (**the report's pit**) |
| 25–26 | sacrificial and screen oxides, 900 °C 40 min dry, with HF strips | |
| 28 | NMOS Vt **BF2 50 keV 3.1e12** (STI) | |
| 30 | PMOS Vt P 30 keV 2e12 | |
| 31 | gate oxide 80 Å (850 °C 30 min dry, 900 °C 30 min N2); 2500 Å undoped poly | |
| 32–33 | poly gate, **L = 0.3 µm drawn** (the devices in Table 6) | |
| 35 / 37 | LDD: **BF2 10 keV 5e13 at +7°/0° and −7°/180°**; As 30 keV 5e13 at ±7° | split tilt |
| 38–39 | 4000 Å TEOS, 900 °C 30 min; spacer etch to endpoint | deposit + vertical etch |
| 41 / 43 | P+ gate and S/D B 20 keV 3e15; N+ gate and S/D P 40 keV 3e15 | |
| 45 | RTA 450 °C 30 s, 900 °C 10 s, 1050 °C 5 s | |
| 46 | **Ti silicide**: sputter etch; 300 Å Ti; RTA 450 °C 20 s + 650 °C 15 s in N2; strip Ti/TiN (piranha) | **new: silicide** |
| 47 | 7000 Å PSG, 450 °C; RTA 900 °C 10 s (also forms C54 TiSi2) | |
| 48–49 | contact etch (to the silicide) | polygon etch |
| 50–52 | Ti liner + 6000 Å Al/2 % Si; M1 etch | deposit + polygon etch (Ti liner omitted) |
| 53 | sinter 400 °C, 20 min, H2 | |

The report says all implants were at 7° tilt, which matches the deck rule
(`decks/implant_model.py`). The LDDs are explicitly ±7° at rotations 0° and 180°, so
both halves are simulated. BF2 at 10 keV is below the dual-Pearson table and stays
single Pearson.

**Cut:** along the channel, NMOS and PMOS separately, as in the other decks:

    STI 1.5 | S/D + contact | gate 0.3 | S/D + contact | STI 1.5

Active width and contact positions come from the in-house design rules (App. D:
contact 1.5 µm, metal 3.5 µm) and the TCAD deck's coordinates, scaled from 0.4 to
0.3 µm gates.

## 3. New features

### 3.1 Core primitive: the part of a material near another material

**Operation:** the part of material A within a distance d of material B,
`offset(B, d) ∩ A`. It is computed with Clipper2 like the existing polygon deposit and
etch, and followed by the same stitching, area check and geometry-pass safety net.

**Used by:**
- the isotropic etch (B = gas);
- each silicide growth step (A = Si or Ti, B = TiSi2);
- the insertion of the initial silicide where Ti touches Si or poly.

**Tests:**
- a flat film, a step and a trench corner (radius = d);
- exact area within the 5 Å resolution;
- a mesh-quality budget, as for deposit.

### 3.2 Isotropic (wet) etch

New etch type: `etch oxide isotropic thick=0.01`. It replaces the legacy string-based
`physical` etch, which does not go through the core.

**Why it matters:** the HF dips and BHF strips (steps 11, 16, 17, 24–26) are what
recessed the trench TEOS and made the pit the report describes. A vertical `dry` etch
recesses only the top surface; the wet etch also opens the divot at the active-area
corner.

### 3.3 CMP

New command:

    planarize stop=nitride over=0.02 select=4 [dishing=…]
    planarize thick=1.0                    (ILD CMP, not needed to M1)

**Model:**
- The polished plane moves down from the highest point until it reaches the top of the
  stop material.
- Over-polish `over` (µm of oxide) continues with selectivity `select` (oxide:nitride),
  so the nitride loses `over/select`.
- Every material above the plane is removed in one multi-material planar cut through
  the core (a polygon etch per material, in one geometry pass).
- **Optional dishing:** oxide wider than a critical width is recessed by
  `dishing × f(width)`. A parabolic profile across the open oxide is the usual
  first-order description from Preston-equation pattern models.
- A full density/step-height model (Stine/Boning) is not needed for one 2D cut and is
  left out.

**Tests:**
- a flat stop exactly at the nitride top;
- nitride loss = over/select;
- area conservation of what remains;
- the STI cell: CMP after the 2 µm TEOS leaves the trench oxide flush with the nitride.

### 3.4 Titanium silicide, following TSUPREM-4

Source: the Taurus TSUPREM-4 User Guide Z-2007.03, "Silicide Models" (pp. 3-109 to
3-114), the MOSFET-with-silicide example (pp. 6-55 to 6-57), and App. A Tables A-3, A-9
and A-42 (defaults).

**Deck usage, as in TSUPREM-4 and the report's App. C deck:**

    deposit titanium thick=0.030
    diffuse time=0.25 temp=650 nitrogen
    etch titanium all

**New materials:** `titanium` and `tisi2`.
- SUPREM-IV has 10 material slots, with 9 used. `MAXMAT` goes to 12.
- Each needs a name, its constants, the core enum, structure I/O and export.
- Densities and molecular weights (TSUPREM-4):

  | material | density (g/cm³) | molecular weight |
  |---|---|---|
  | Ti | 4.5 | 47.90 |
  | TiSi2 | 4.043 | 104.038 |
  | Si | 2.33 | 28.09 |

- Per mole of TiSi2: 10.6 cm³ of Ti and 24.1 cm³ of Si form 25.7 cm³ of TiSi2. So 1 nm
  of reacted Ti consumes 2.27 nm of Si and forms 2.43 nm of TiSi2.

**Initialization.** When titanium is deposited, 2 nm of TiSi2 goes first wherever the
titanium will touch Si or poly. This is TSUPREM-4's `REACTION … MAT.NEW=TISI2
THICK=0.002`. Ti on oxide or nitride does not react.

**Kinetics (TSUPREM-4's three statements):**
- **Diffusion:** Si diffuses through TiSi2 in steady state, with
  D = 2.0 exp(−1.86 eV/kT) cm²/s.
- **TiSi2/Si (and poly) interface:** Si(Si) ⇄ Si(TiSi2), with
  RATE.0 = 1e-3 and EQUIL.0 = 1e20 cm⁻³.
- **TiSi2/Ti interface:** irreversible 2 Si + Ti → TiSi2, at a rate proportional to the
  Si there: RATE.0 = 104, RATE.E = 1.0 eV.
- **Growth law.** With steady-state diffusion these give a linear-parabolic law along
  each interface normal:

      F = C_eq / (C_eq / k1 + x / D + 1 / k2)      Si flux (cm⁻² s⁻¹)
      dx_TiSi2/dt = F / (2 N_TiSi2)                N_TiSi2 = 2.34e22 cm⁻³

  Consumption stops where the local Ti is used up.
- **Not modelled, as in TSUPREM-4 by default:** the oxygen retardation (ORSoxygen) and
  the small vacancy injection (NI.L = 1e-3, under PD.FERMI). TiN formation in N2 is not
  part of the model either.

**Geometry.** TSUPREM-4 moves the layers with its viscous-flow model. Here each
diffusion step converts:
- the silicon within the step's consumed depth of the TiSi2 (primitive 3.1) into TiSi2;
- the titanium within its consumed depth into TiSi2, scaled so that the silicide gains
  2.43 nm per nm of Ti reacted.

The reacted Ti is tracked per surface segment, so growth stops when that segment's Ti is
gone. The overlying Ti keeps its outer surface; it is stripped next anyway. The Si
consumption and the silicide thickness after `etch titanium all` are those of the
kinetics.

**Dopants (TSUPREM-4 defaults):**
- The dopants in consumed silicon move with it into the silicide (conserved).
- They then diffuse in TiSi2 and segregate at the Si/TiSi2 and poly/TiSi2 interfaces:

  | | B | P | As | Sb |
  |---|---|---|---|---|
  | D in TiSi2 (cm²/s) | 6.0e-7 exp(−2.0/kT) | 4.6e-6 exp(−2.0/kT) | 4.0e-7 exp(−1.8/kT) | 1.8 eV (pre-factor to check) |
  | SEG, Si/TiSi2 | 0.3 | 1.0 | 0.8 | 0.8 |

  - Boron transport: 1e-6 exp(−2.0/kT).
  - These go into `modelrc` as per-material diffusivities and interface segregation.

**Expected result:**
- At 650 °C for 15 s, a few tens of nm of silicide. The authors' TSUPREM4 run gave a
  silicided depth of about 25 nm, against about 45 nm from SRP [TCAD §4.1].
- Matching TSUPREM-4 is the first check; the SRP depth is reported, not tuned.
- Sheet resistance is reported as ρ/t (C54 about 15 µΩ·cm; target below 10 Ω/sq).

**Tests:**
- flat Si against the analytic linear-parabolic law;
- Ti exhaustion;
- no reaction on oxide or nitride;
- poly gate top;
- dose conservation and segregation with As and B.

### 3.5 Device export

- **Electrodes:** the source and drain electrodes become the Al plus the TiSi2 they
  contact, and the gate the TiSi2 on the poly. Genius has a TiSi2 material
  (`libTiSi2.so` in the runtime), so the silicide is exported as a conductor.
- **Physics:** the silicide–Si interface is ohmic. Bias, QF and Vt extraction follow
  the other UCB decks.
- **Sweeps (as in Table 6):**
  - Vt by linear extrapolation at max gm, |Vd| = 50 mV;
  - SS;
  - K;
  - γ1 (|Vsb| = 1 V) and γ2 (|Vsb| = 3 V);
  - Ioff at 3.3 V;
  - Id–Vd.

## 4. Decks

- **`decks/ucbcmos180/build_decks.py`:** follows the existing builders
  (`process.json`, `targets.json`, checkpoints, `implant_model.py`) and writes:
  - **STI decks** (`nmos.in`, `pmos.in`): the flow to simulate, built first;
  - **LOCOS decks** (`--isolation locos`), same builder, **after STI runs end to end**: steps 18–24 with the 5500 Å
    field oxidation and the LOCOS well/Vt implants. Table 6 and the SRA profiles
    (Figs. 3–4) come from the LOCOS wafers. The STI wafers had the TEOS pit, and the
    report gives no STI electrical data. So the LOCOS split is the one with
    measurements to validate against. Both splits share every step after the
    isolation.
- **Checkpoints:** `wells`, `trench`, `liner`, `fill`, `cmp`, `nitride_strip`,
  `gate_oxide`, `gate`, `ldd`, `spacers`, `source_drain`, `rta`, `silicide`, `psg`,
  `contacts`, `metal1`.

## 5. Targets (`targets.json`)

**From [STI] Table 6 (L = 0.3 µm, W = 2.5 µm; LOCOS wafers):**

| | NMOS | PMOS |
|---|---|---|
| Vt | 0.54 V | −0.55 V |
| SS | 79 mV/dec | 85 mV/dec |
| K | 74 µA/V² | 69 µA/V² |
| γ1 / γ2 | 0.18 / 0.15 | 0.14 / 0.13 |
| tox | 7.7 nm | 7.7 nm |
| Xj | 0.24 µm | 0.23 µm |
| well depth | 3.0 µm | 2.2 µm |
| S/D sheet resistance | 52 Ω/sq | 64 Ω/sq |
| poly sheet resistance | 129 Ω/sq | 211 Ω/sq |
| leakage at 3.3 V | 320 pA/µm | 18 nA/µm |

The S/D and poly sheet resistances were measured at step 45, before silicide.

**Also:**
- TiSi2 below 10 Ω/sq;
- silicided depth about 45 nm (SRP);
- **STI only:** the trench TEOS recess after step 24–26 should be qualitatively large,
  per the report's "large pit".

**Caveat:** Table 6 is the LOCOS split. STI devices will differ through their well and
Vt implants (Table 1).

## 6. Order of work

1. **Primitive 3.1 and isotropic etch 3.2**, with unit cells (flat, step, trench
   corner).
2. **CMP 3.3**, on the STI cell (`decks/sti` geometry scaled to 1.5 × 1.5 µm with
   2200 Å nitride): liner, 2 µm fill, planarize, nitride strip, HF recess. Check mesh
   size and robustness at every step.
3. **Ti and TiSi2 materials and the TSUPREM-4 silicide model 3.4**:
   - unit cells first: flat Si against the analytic law, Ti exhaustion, oxide, poly,
     dopants;
   - then a S/D + spacer + gate cell.
4. **Builder 4, STI decks:** NMOS and PMOS to M1, run, findings.
5. **Export 3.5 and electricals** (STI).
6. **LOCOS split:** same builder; run, electricals, and comparison with Table 6 and SRA.

Each step is measured before and after (time, mesh size, quality), following the
audit's rules.

## 7. Risks

- **Liner oxidation of a 1.5 µm deep trench under a nitride hard mask:** the 2D
  viscous-flow solve at the two trench corners is the most likely robustness problem.
  Mitigation: run the STI cell first, alone.
- **Trench fill:** 2 µm conformal fill of a 1.5 µm-wide trench (aspect ratio about
  1.15) closes in the middle with a seam. The polygon deposit handles a coat that
  touches itself; the seam must not leave a void.
- **The 2200 Å nitride over the full flow:** more layers, more mesh. Watch the point
  budget.
- **Silicide next to the spacer foot:** lateral encroachment under the spacer is
  ignored. That is acceptable for this cut.
- **Calibration:** TSUPREM4 overestimated boron and phosphorus TED by 80–200 nm in Xj
  [TCAD §4.1]. Expect a similar question here; the doc will report rather than tune.

## 8. Next: RPI 180 nm CMOS flow (after the UCB 0.35 µm work)

Added 2026-11-29, to start when the UCB STI and LOCOS splits run end to end.

**Source:** `process_flows/RPI/FinalProjectReport.pdf`. S. Thayaaparan, "CMOS Process Flow
at 180nm: Analysis and Extension, a Sentaurus TCAD Study" (RPI ECSE-4250, Dec. 2025),
36 pages; text in `literature/text/rpi_180nm_FinalProjectReport.txt`. A Sentaurus
Process (`sprocess_fps.cmd`) 180 nm inverter flow, NMOS and PMOS, extended through
contacts to a dual-damascene Metal1, with Sentaurus Device Id–Vg, Id–Vd and C–V.

**Beyond the UCB work it needs:**
- **pocket (halo) implants:** tilted, multi-rotation, done by the new tilt model;
- **STI on a 180 nm scale:** CMP from §3.3;
- **silicide:** §3.4, possibly with a different metal;
- **dual-damascene Cu Metal1:** trench/via etch in the ILD, a Cu (+ barrier) fill and Cu
  CMP. This needs a `copper` material, and CMP with Cu/oxide selectivity, or at least a
  planar stop.

To be planned in detail when it starts: read the flow's steps and parameters from the
report, check its layout and dimensions, and set targets from its device curves.

## Progress

**2026-11-29: steps 1–2 done.**

**Isotropic etch.** Deck syntax: `etch oxide isotropic thick=…`, through
`isotropic_etch` in `core/src/etch.cpp` and `suprem_core_isotropic_etch`. The cutter is
the union of the round-ended bands of half-width `thick` around the material's exposed
edges, and the etch is the exact polygon etch (multi-loop cutters allowed). Unit cells
(`build/tmp/isoetch`):

| cell | result | expected |
|---|---|---|
| flat film, 0.1 µm thinned by 0.03 µm | 0.0700 µm | 0.0700 µm |
| 0.05 µm undercut under a 0.2 µm nitride window | 0.013910 µm² | 0.013927 µm² |
| step | thinned uniformly | uniform |

Unetched materials are exact, and every output passes the core's check.

**CMP.** Deck syntax: `etch cmp y=…`, or `etch cmp <stop> overpolish=… selectivity=…`
in `refine/etch.c`. It is a planar polygon etch of every material above the plane; the
plane is the stop material's top, lowered by `overpolish/selectivity`.
- **Test cell:** the plane, the oxide area (0.3325 µm²) and the nitride area
  (0.1075 µm²) match the analytic values.

**Full STI cell** (`sti_visc.in`: 250 Å pad, 2200 Å nitride, 1.5 × 1.5 µm trench, liner
at 1000 °C for 21 min, 2 µm fill, CMP, nitride strip, 0.03 µm HF):
- 16 s, 3.6k points, no fallback, every stage valid;
- liner 255 Å at the bottom and 293 Å on the (110) sidewalls;
- no void in the fill;
- flush after CMP;
- trench oxide recessed 0.03 µm; pad oxide over the active area gone.

**Note:** the liner needs `method viscous`. The vertical model leaves 20 Å on the
sidewalls.

**Next:** step 3, the Ti and TiSi2 materials and the TSUPREM-4 silicide model.

**2026-11-29: step 3 (silicide) done, step 4 started.**

**Materials.** `titanium` (9) and `tisi2` (10); `MAXMAT` 10 → 12.
- **SUPREM:** names and defines, a `titanium`/`tisi2` switch in every key-file card, the
  dopant parsers, and the mesh checks.
- **Core:** the enum, the SUPREM check, the inventory slots, and the fill order.
- **modelrc:** rigid, no field, and TSUPREM-4's dopant diffusivities in TiSi2 and Si/TiSi2
  segregation. Ti holds no dopant. Inert point defects, as in nitride.

**Model** (`core`: `relabel_near`, `suprem_core_silicide_init`, `suprem_core_silicide`).
- **Relabelling:** the exact polygon etch in "relabel" mode. The converted part keeps its
  dopant, because the new TiSi2 nodes take the old silicon field.
- **Deposit:** `deposit titanium` first converts 2 nm of the exposed silicon and poly into
  TiSi2.
- **Anneal:** each `diffuse` with titanium left integrates TSUPREM-4's kinetics (Si through
  the silicide, the two interface reactions) and converts silicon/poly by
  2.27/2.43 · Δx and titanium by 0.16/2.43 · Δx.
- **Strip:** `etch titanium all` ends it.
- **Test cell, 300 Å Ti, 650 °C 15 s** (`build/tmp/silicide`):
  - 1.9 → 25.5 nm of TiSi2, against about 25 nm in the authors' TSUPREM4;
  - 24.0 nm of silicon consumed;
  - none on the oxide;
  - phosphorus conserved to 0.1 % (1.04e15 of 4.98e15 carried into the silicide).

**Two latent SUPREM bugs fixed along the way.** Any anneal below 800 °C, or with a metal
present, failed at t = 0:
1. the interface flux divided by a segregation coefficient of 0 for material pairs
   without data; such a pair now carries no flux;
2. the solid-solubility tables (from 800 °C) were extrapolated linearly to negative
   values, then `log`; the extrapolation is now geometric at both ends.

Aluminium also got nitride's inert point-defect line (Cstar was 0).

**Deck builder** `decks/ucbcmos180/build_decks.py`.
- **Content:** App. B, STI split, to M1, with the Table 1 STI implants and the run sheet's
  angles (LDD at 7° tilt, rotations 0° and 180°).
- **HF dips** are isotropic oxide etches of thermal-oxide-equivalent thickness. PECVD
  TEOS etches several times faster in HF, which is not modelled, so the trench recess is
  a lower bound.
- **Cut:** STI 0–1.5 µm and 6.6–8.1 µm, gate 3.9–4.2 µm, contacts 1.95–3.15 µm and
  4.95–6.15 µm.
- **Run:** `experiments/m26_ucb180_20261129`.
