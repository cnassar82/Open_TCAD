# The logic behind the Wafer Fab

This folder holds the Python code the Wafer Fab page calls through its server (`suprem_viewer/webapp/fabapi.py`): no user interface of its own. Start the Wafer Fab from the repository root with

```sh
python3 suprem_viewer/webapp/server.py --fab [DECK]
```

using a Python that has the packages of `requirements.txt` (GDS layouts need `gdstk`, HTML reports need `mistune`). The user guide is `docs/wafer-fab.md`; the Tk desktop workbench that used to live here was removed after v0.4.

| Files | What they do |
|---|---|
| `fab_flow.py`, `fab_doe.py` | cells and variants of a deck, the design of experiments and its wafer tree, cache keys |
| `fab_run.py`, `runner.py`, `run_guard.py`, `deck_points.py` | running wafers: segments, restarts at splits, the node cache, run limits |
| `fab_electrical.py`, `implant_study.py`, `device_deck.py`, `contact_export.py`, `electrical.py` | the device mesh, contacts, Genius decks and electrical tests, and what is extracted from them |
| `fab_3d.py`, `fab_25d.py`, `extrude_3d.py` | 3D (`process3d`) and 2.5D wafers |
| `genius_specs.py`, `device_specs.py`, `process_cards.py`, `suprem_cards.py`, `new_project.py` | the forms of the page: tests, devices, process wizards, new projects |
| `fab_results.py`, `extracted.py`, `measurements.py`, `doping.py`, `curves.py`, `genius_vtu.py` | the Results table, measurements and result files |
| `project_report.py`, `deck_report.py`, `report_template.html` | the HTML report (`docs/reports.md`) |
| `doe_analysis.py` | main effects, sensitivity and response surface of a response table (not in the page yet) |
| `tcad_paths.py` | where the simulators, projects and settings are |

`TCAD_SUPREM4`, `TCAD_GENIUS` and `TCAD_GENIUS_DIR` select other simulators than the ones found in the checkout or the installation.
