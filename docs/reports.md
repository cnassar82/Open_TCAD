# Project Reports

A report is written into the deck itself: lines starting with `#|` are Markdown (headings, tables, lists, `$…$` math), and a `#|` line starting with `@` is a directive that draws a figure or table from the run's files. The notes can sit next to the cards they describe, so the deck reads as a lab notebook. In the Wafer Fab, **+ Add step → Report item** writes the common directives and **Extract measurement** the `@check` and `@measure` ones; everything else is typed into the deck.

**📄 Report** builds a single self-contained HTML file (figures embedded, opens offline, prints, and has a **Slides** view): the deck's notes against every device of the design, from the wafers that have finished. Cells and wafers that have not run show as placeholders. The notes are read from the deck as it is now, so they can be refined after the run without rerunning.

Directives (files are relative to the case folder; `device=NAME` picks a device in a project report, `device=a,b` several where noted; `title=` sets the caption). A directive with several devices draws those that finished and notes any without a finished case under the figure; only a directive whose devices all lack results shows a warning instead of a figure:

| Directive | Draws |
|---|---|
| `@step FILE.str [device=a,b] [depth=µm] [window=x0,x1,y0,y1]` | a process-step cross-section: films in flat colours, silicon and poly by net chemical doping (so implants show before they are annealed), material boundaries outlined; one panel per device on one doping scale; wide, shallow views get a stated depth exaggeration |
| `@structure FILE [field=] [scale=log] [mesh=1] [window=…]` | a 2D map of one field (materials, net doping as a signed-log map, a dopant, potential, carriers); `field=NetDoping` counts all dopant, `field=NetActive` only the active part |
| `@compare A.str B.str` | two checkpoints side by side with shared axes and material colours |
| `@profile FILE X0 Y0 X1 Y1 [field=] [start=silicon\|top] [device=a,b] [ref=REF#id] [csv=] [abs=1]` | a 1D cut, from the silicon surface or the top of the stack, with reference series |
| `@point FILE X Y`, `@value FILE path`, `@measure …`, `@factor NAME` | a single value: a field at a point, a result of a measurement file, a saved measurement recipe, a DOE factor |
| `@curve PREFIX [device=a,b] [ref=…] [scale=log] [abs=y] [width=µm] [role=linear\|high]` | the curves of an electrical test, scaled to a drawn width, with reference curves. Drain currents are drawn as \|ID\| on linear and log scales, so NMOS, PMOS and measured curves can be compared; `abs=none` keeps the signs |
| `@trend PREFIX.KEY [device=a,b,c] [x=META] [vbs=…] [ref=…]` | one result per device against a `devices.json` value (VT against gate length) |
| `@check LABEL FILE RECIPE [device=] [nominal=|ref=] [unit=] [tol=]` | a scorecard row (consecutive rows form one table), graded against a nominal or reference value |
| `@pdfpage PDF PAGE [crop=x0,y0,x1,y1]` | a page (or part of it) of a source document in `process_flows/`, with its citation |
| `@layout [device=a,b]` | the GDS cells of the devices with their cut lines |
| `@models` | the model cards of the deck and the devices' Genius models |
| `@image FILE`, `@slide` | a picture from the deck folder; a page break (a new slide) |

Reference data (`ref=reference/<flow>.json#id`) carry a provenance that sets their style: measured (filled markers), RIT/UCB/reference simulation (open markers, dashed), target (a line), hand calculation (crosses). Each figure lists its sources and pages.

The shipped examples show the pattern: an introduction and process-flow table, the model choices, one `@step` section per checkpoint described from the process documents, then a scorecard and the electrical comparison.
