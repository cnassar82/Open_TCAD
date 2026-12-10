# Literature

This is the list of published sources the code, data and decks depend on. The
`literature/` folder (local, excluded from git) holds personal copies of some papers,
their extracted text (`literature/text/`) and figure crops (`literature/img/`). The PDFs
are not committed; this list says where to get them. The process-flow documents the
decks are built from are in git, in `process_flows/`.

Each entry gives what it is used for and where; "local" means a copy is in
`literature/`.

## Implant tables and models

| Reference | Used for | Where |
|---|---|---|
| A. F. Tasch, H. Shin, C. Park, J. Alvis, S. Novak, "An improved approach to accurately model shallow B and BF2 implants in silicon", J. Electrochem. Soc. 136, 810–814 (1989). Local: `8903_JECS_DualPearson.pdf` | B and BF2 dual-Pearson moments (Tables I–II) and dose ratios (Figs. 5, 7); Fig. 4 SIMS for validation | `data/sup4gs.dual`, `tools/build_dual_table.py`, `doc/dual_pearson.md` |
| University of Texas at Austin dual-Pearson implant tables (Tasch group; SIMS fits in (100) Si over energy, tilt 0–10°, rotation 0–45° and dose) | P and As dual-Pearson data | `data/sup4gs.dual` (converted with `tools/build_dual_table.py --ut`) |
| K. Suzuki, R. Sudo, Y. Tada, M. Tomotani, T. Feudel, W. Fichtner, "Comprehensive analytical expression for dose dependent ion-implanted impurity concentration profiles", Solid-State Electron. 42, 1671–1678 (1998). Local: `suzuki1998.pdf` | Planned cross-check for the P, As and Sb channeling tails | `doc/dual_pearson.md` |
| C. Park et al., J. Electron. Mater. (1994): As dual Pearson | Data plan (not yet used) | `doc/dual_pearson.md` |
| Parab et al. (1995–96): B, BF2 and As at 1–15 keV, 0–10° tilt | Data plan (not yet used) | `doc/dual_pearson.md` |
| J. F. Ziegler, J. P. Biersack, M. D. Ziegler, SRIM-2013 / TRIM (srim.org) | Single-Pearson moments, lateral straggle, and the tilt table (TRIM at 0, 7, 10 and 30°) | `tools/srim_tables.py`, `data/sup4gs.tilt`, `tools/build_tilt_table.py` |

## Amorphization and solid-phase epitaxial regrowth

| Reference | Used for | Where |
|---|---|---|
| G. L. Olson, J. A. Roth, "Kinetics of solid phase crystallization in amorphous silicon", Mater. Sci. Rep. 3, 1–78 (1988) | Intrinsic Si(100) SPER velocity 3.07e8 cm/s × exp(−2.68 eV/kT) | `src/diffuse/sper.c`, `data/modelrc` (`sper.v0`, `sper.E`) |
| K. S. Jones, S. Prussin, E. R. Weber, "A systematic analysis of defects in ion-implanted silicon", Appl. Phys. A 45, 1–34 (1988). Local: `jones1988.pdf` | Effective threshold damage density for amorphization at room temperature; dynamic annealing of light ions | `src/implant/imp_damage.c`, `tools/srim_tables.py` (`CRITICAL_DOSE`) |
| Synopsys, Sentaurus Process User Guide (see below), implantation chapter | Amorphization threshold ≈ 25 % of the lattice density (1.15e22 cm⁻³) | `data/modelrc` (`amorph.thr`) |
| R. D. Rettmann, "Development of low temperature oxidation for crystalline silicon thin film transistor applications", M.S. thesis, Rochester Institute of Technology (2011), open access at RIT Scholar Works (scholarworks.rit.edu/theses). Local: `development-of-low-temperature-oxidation-for-crystalline.pdf` | Silicon-on-glass TFT process traveler (Appendix A, Lot 28): implant energies, Mo, ILD and metal thicknesses not given in the dissertation below | `decks/rit_siog_tft/` |
| C. J. Nassar, "Compact modeling of thin-film silicon transistors fabricated on glass", Ph.D. dissertation, Rochester Institute of Technology (2011). Local: `nassar2011_compact_modeling_siog_dissertation.pdf` | SiOG device process (Section 1.2: 50 nm LPCVD gate oxide, 200 nm film, implants, 600 °C 2 h anneal); measured W/L = 24/12 µm accumulation PFET transfer and output curves (Figs. 4.12–4.14, vector-extracted); fixed charge at the silicon–glass interface (Ch. 4); fringing-field barrier lowering through the glass (Ch. 5) | `decks/rit_siog_tft/` |

## Process simulators (manuals)

| Reference | Used for | Where |
|---|---|---|
| Synopsys, Taurus TSUPREM-4 User Guide, Z-2007.03 (2007); online copy at [RPI](https://sites.ecse.rpi.edu/courses/S23/ECSE-6300/supplements/TSuprem4_Manual.pdf) | TiSi2 silicide model and defaults (pp. 3-109–3-114, Tables A-3, A-9, A-42); default coefficients | `doc/ucb_cmos180_sti_plan.md` |
| TSUPREM-4 2002.4, Appendix A (P in SiO2 from Ghezzo & Brown, J. Electrochem. Soc. 120, 146 (1973)) | Phosphorus diffusivity in oxide | docs on diffusion parameters |
| Synopsys, Sentaurus Process User Guide Y-2006.06, Mesh Generation chapter ([copy](https://dunham.ece.uw.edu/protected/PDFManual/data/sprocess_ug.pdf)) | Conservative field transfer and mesh smoothing | mesh docs |
| Silvaco, ATLAS User's Manual ([RIT copy](https://ridl.cfd.rit.edu/products/Manuals/Silvaco/atlas_users.pdf)) | Max-gm threshold extraction | electrical docs |

## Oxidation, point defects and diffusion

- **Oxidation:** H. Z. Massoud, J. D. Plummer, E. A. Irene, J. Electrochem. Soc. 132,
  2685 (1985). The thin-oxide growth regime.
- **Oxidation rate constants:** H. Z. Massoud, J. D. Plummer, E. A. Irene, J. Electrochem. Soc. 132,
  1745 (1985) (`literature/massoud1985.pdf`). Dry O2, (100)/(111)/(110), 800-1000 C, Table III and
  Fig. 2 (thickness vs time down to ~15 A); digitized for `decks/validation/oxidation_massoud1985`.
- **Oxidation-enhanced diffusion (OED):** M. Uematsu, H. Kageshima, K. Shiraishi,
  J. Appl. Phys. 89, 1948 (2001). The Si emission model and interstitial injection.
- **Self-diffusion and interstitialcy:**
  - A. Ural et al., Phys. Rev. Lett. 83, 3454 (1999);
  - A. Ural et al., Appl. Phys. Lett. 73, 1706 (1998).
- **Defect kinetics:** J. S. Jeng and S. T. Dunham, J. Appl. Phys. 72, 2049 (1992).
- **{311} defects as the TED source:** D. J. Eaglesham, P. A. Stolk, H.-J. Gossmann, J. M. Poate,
  Appl. Phys. Lett. 65, 2305 (1994) (`literature/eaglesham1994.pdf`). B delta-spike SIMS after a
  40 keV 5e13 Si implant, 815 C (Fig. 1); {311} interstitial content 5e13 exp(-0.024 t/s) (Fig. 4b);
  digitized for `decks/validation/ted_eaglesham1994`.
- **TED mechanisms (reference dataset):** P. A. Stolk et al., J. Appl. Phys. 81, 6031 (1997)
  (`literature/stolk1997.pdf`): {311} decay vs T (3.8 eV), +1.4 dose rule, trap-limited I diffusion in
  MBE Si, B clustering, C suppression; superlattice SIMS at 550-790 C.
- **Point-defect / B reactions:** N. E. B. Cowern et al., Phys. Rev. Lett. 69, 116 (1992)
  (`literature/cowern1992.pdf`): diffusion-limited I+B, B_i+V, I+V; vacancy-like traps ~2e16 in MBE Si.
- **TED interstitial budget:** P. A. Packan, J. D. Plummer, Appl. Phys. Lett. 56, 1787 (1990)
  (`literature/packan1990.pdf`): low-concentration B motion vs 29Si dose and temperature (Fig. 4).
- **TED of implanted B, static inactive peak:** N. E. B. Cowern, K. T. F. Janssen, H. F. F. Jos, J. Appl.
  Phys. 68, 6191 (1990) (`literature/cowern1990.pdf`): C_enh ~ n_i (Fig. 6), dose / time series at 800-900 C.
- **Surface as interstitial sink:** D. R. Lim, C. S. Rafferty, F. P. Klemens, Appl. Phys. Lett. 67, 2302 (1995),
  doi:10.1063/1.115133 (`literature/lim1995.pdf`): B-marker TED vs surface etch-back over 180 keV Si damage,
  800 C 2 h; lambda = D_I / k_I ~ 0.1 um (Fig. 2, digitized for `decks/validation/ted_lim1995`).
- **B TED vs anneal temperature, RTA:** A. E. Michel, W. Rausch, P. A. Ronsheim, R. H. Kastl, Appl. Phys. Lett.
  50, 416 (1987), doi:10.1063/1.98160 (`literature/michel1987.pdf`): 60 keV B 2e14, 800 C furnace and 900-1000 C
  RTA time series, RTA pre-anneals (Figs. 1-4, digitized for `decks/validation/ted_michel1987`, blind set).
- **Boron-interstitial clusters as interstitial buffer:** G. Mannino, N. E. B. Cowern, F. Roozeboom, J. G. M. van
  Berkum, Appl. Phys. Lett. 76, 855 (2000), doi:10.1063/1.125607 (`literature/mannino2000.pdf`): BICs gain ~1
  interstitial per clustered B during TED (sink at S > 1e4, weak source later); D_I C_I* = 0.014 cm-1 s-1 at
  600 C (from Cowern et al., PRL 82, 4460 (1999)).
- **Phosphorus trapping at Si/SiO2 (three-phase segregation):** F. Lau, L. Mader, C. Mazure, Ch. Werner,
  M. Orlowski, Appl. Phys. A 49, 671 (1989) (`literature/lau1989.pdf`): T_d = T X/(X + beta), T 7e14 cm-2,
  alpha 1/10, beta 2.1e19 cm-3; Y.-S. Oh, D. E. Ward, IEDM 1998, 509 (`literature/ohward1998.pdf`): kinetic flux,
  Table 1 (P: h 0.715 exp(-1.75/kT) cm/s, e/a 4e-3 exp(0.37/kT), 6.8e14 cm-2).  Used by the phosphorus trap model
  (suprem4/src/diffuse/Phosphorus.c P_trap_time; experiments/m50).
- **Implant damage classes (amorphizing implants, EOR loops):** K. S. Jones, S. Prussin, E. R. Weber, Appl. Phys.
  A 45, 1 (1988) (`literature/jones1988.pdf`): categories I-V (sub-threshold, end-of-range, SPE, clamshell,
  solubility); for the future S/D-implant (>= 1e15) scope, not used in the {311} calibration.
- **Transient-enhanced diffusion (TED):**
  - P. A. Stolk et al., J. Appl. Phys. 81, 6031 (1997): TED physics;
  - C. S. Rafferty et al.: the {311} defect model.
- **Boron–interstitial clusters:** L. Pelaz et al. and Aboy, Pelaz et al.
- **End-of-range loops:**
  - Zographos et al.;
  - I. Avci et al., J. Appl. Phys. 95, 2452 (2004).
- **Dopant activation:** Dunham et al.

## Numerics and meshing

- **Robustness of the original code:** Oda et al., IEICE Trans. Electron. E75-C, 150
  (1992). SUPREM robustness (incompressibility).
- **Anisotropic mesh metric:** Wessner et al., IEEE Trans. CAD (2006).
- **Conservative interpolation:**
  - Farrell et al., conservative interpolation via supermesh construction, Comput.
    Methods Appl. Mech. Eng. (2009);
  - Alauzet et al., mesh adaptation and P1-conservative interpolation.
- **Triangle quadrature:** D. A. Dunavant, Int. J. Numer. Methods Eng. 21, 1129 (1985).
- **Libraries:** CGAL (Mesh_2, Polygon Mesh Processing), Clipper2, PETSc (SNES, TS).
  These are software, cited in the code where used.

## Process flows (in git, `process_flows/`)

**RIT** (L. Fuller):
- `SubCmos2014_0p5um.pdf`;
- `AdvCmos2014_0p25um.pdf`;
- `PMOS150.pdf` and `SHORT_CAD_PMOS150.pdf`;
- the two 100 nm (Leff) CMOS theses.

**UCB:**
- `ERL-00-61.pdf`: L. Voros, UCB/ERL M00/61 (2000), 1 µm baseline;
- `baselinerptIV.pdf`: A. Horvath, S. Parsa, H.-Y. Wong, UCB/ERL M05/15 (2005), 0.35 µm
  with TSUPREM4 and MEDICI decks;
- `EECS-2008-168.pdf`: L. Petho, A. Pongracz, UCB/EECS-2008-168 (2008), CMOS180 with
  the STI split.

**RPI:** `FinalProjectReport.pdf`: S. Thayaaparan, "CMOS Process Flow at 180nm, a
Sentaurus TCAD Study" (2025).
