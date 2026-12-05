# Licenses, Citations, and Developer Notes

## Licensing

Open TCAD combines new GPL-3.0 code with two upstream open-source simulators whose original license terms are preserved untouched:

- **Open TCAD Workbench, Viewer, Example Projects, Packaging, and Manual:** GNU General Public License v3.0 (`LICENSE`).
- **SUPREM-IV.GS (`suprem4/`):** Original Stanford University license and Cogenda patches (`suprem4/README`).
- **Genius Open-Source Edition (`Genius-TCAD-Open/`):** GNU General Public License v3.0 and third-party notices (`Genius-TCAD-Open/COPYRIGHT`, `Genius-TCAD-Open/LICENSE.GPL3`).
- **Bundled geometry-core libraries (`suprem4/core/third_party/`):** CDT (MPL-2.0) and Mmg (LGPL v3+).
- **Public manuals and teaching flows (`Manuals/`, `process_flows/`):** Attribution listed in top-level `NOTICE`.

## Citation

If you use Open TCAD in teaching or research, please cite the software metadata in `CITATION.cff` alongside the original Stanford SUPREM-IV.GS and Cogenda Genius references and the respective RIT / UC Berkeley process-flow publications.

## Developer Technical Notes

Detailed implementation and validation engineering notes live in `suprem4/doc/`:

- `suprem4/doc/ucb_cmos161_benchmark.md` — UCB CMOS 161 calibration, SRP/C–V/sheet-resistance validation, and activation kinetics.
- `suprem4/doc/ucb161_calibration_and_audit_20261203.md` — December 2026 calibration audit (IALM, van Dort $\Delta E_g/2$).
- `suprem4/doc/dual_pearson.md` and `suprem4/doc/implant_tilt.md` — Dual-Pearson and tilted implant tables.
- `suprem4/doc/mesh_speed_audit_20261128.md` and `suprem4/doc/mesh_transparency_20261128.md` — Geometry core meshing and performance audits.
- `suprem4/doc/rit_cmos_gate_oxide_shielding.md` and `suprem4/doc/rit_cmos_full_flow_repair_20261119.md` — RIT CMOS full-flow geometry repairs.
- `suprem4/doc/roadmap_2d_cmos_25nm.md` — Long-term 2D CMOS TCAD roadmap.
