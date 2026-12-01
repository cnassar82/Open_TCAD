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

## {311} prototype (ted_eaglesham1994/proto311.py, 2026-12-01)

Python 1D model (B, free I, I stored in {311}; SUPREM's default I and B parameters; release k_r from
Fig. 4b), seconds per run.  Findings, at the measured 10 min:

| Variant | spike peaks / SIMS (0.07 -> 0.66 um) |
|---|---|
| {311} store, or free +1 (same: the release timing hardly matters) | 0.25 0.22 0.48 0.41 0.42 0.38 |
| + bulk trap, diffusion length 0.3 um | 0.28 0.27 0.72 0.72 0.87 0.94 |
| + bulk trap 0.1 um | 0.34 0.46 1.68 2.02 2.58 2.63 |
| + B immobile above 1e18 / 3e18 (crude clustering), trap 0.3 um | 0.33 0.34 2.1 ... / 0.28 0.27 0.73 ... |

- The deep spikes fix the interstitial diffusion length (a bulk trap, ~0.2-0.3 um).
- The shallow spikes cannot be matched with SUPREM's D_I C_I* (1.9e3 /cm/s at 815 C, Bracht's
  high-temperature value): releasing 5e13 through the surface needs I/I* ~ 1e3 for ~40 s, which
  destroys them.  Either D_I C_I* at 815 C is much larger (as TED-based extractions suggest), or the
  interstitials leave another way; these 1-2e19 spikes also cluster, which hides the difference.
- Needed: low-concentration marker data (no clustering) at several temperatures / doses, e.g. Stolk
  et al., J. Appl. Phys. 81, 6031 (1997), and a low-temperature D_I C_I* (Cowern et al.).
