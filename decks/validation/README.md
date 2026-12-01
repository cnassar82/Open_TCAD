# Validation suite (1D, literature data)

Small 1D SUPREM-IV cases against digitized literature measurements; each runs in seconds to a minute.
The papers stay out of git (`literature/`, listed in `suprem4/doc/literature.md`); each case keeps
the digitized points, the source, and how they were digitized and checked in `reference.json`.

| Case | Data | Tests | Status (2026-12-01) |
|---|---|---|---|
| `oxidation_massoud1985` | Massoud et al., JECS 132, 1745 (1985), Fig. 2 + Table III | dry O2 rate constants and the thin-oxide regime, 800-1000 C, 15-600 A | SUPREM defaults: 5-22 % rms (all fail, too thin); `oxidation_massoud1985.mod`: 2.6-3.2 % at 800-950 C (pass), 5.2 % at 1000 C (the paper's own Arrhenius fit is 8-12 % below its Table III there) |
| `ted_eaglesham1994` | Eaglesham et al., APL 65, 2305 (1994), Fig. 1 + 4b | transient enhanced diffusion of B marker spikes from a +1 interstitial excess, 815 C | no {311} model yet: inert diffusion under-broadens the deep spikes (peaks 1.4-1.7x), free +1 interstitials wash them out (0.2-0.4x); the {311} model must land in between, with Fig. 4b (5e13, 0.024 / s) for its release rate |

    python3 decks/validation/<case>/case.py [--models default|calibrated|FILE] [--out DIR]

`common.py` has the 1D column, the runner (`suprem4/tools/launch_suprem4.sh`, so `build/latest` unless
`SUPREM4_BUILD` is set) and structure readers.  Outputs go to `<case>/out/` (not in git).
