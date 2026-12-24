# Meshing and `keep.grid`: findings for the manual

Working notes from 24 December 2026, kept so that `docs/meshing.md` can be updated from them. Every number is measured;
"open" marks what is not settled. Engine: v0.4 (`a9d81ec`) or `release/v0.45`.

## 1. An oxidation needs fine silicon rows as deep as the silicon it consumes

Wafer: PMOS of `rit_subcmos2014`, phosphorus 9.5e12 cm⁻², 125 keV, then 50 min wet oxidation at 1000 °C (consumes about 0.15 µm of silicon).
Phosphorus left in the silicon under the gate, after this step (1e12 cm⁻²):

| Mesh | `maskgrid spac` 0.47 | 0.50 | 0.53 |
|---|---|---|---|
| Automatic rebuilds (the deck today) | 9.33 | 9.11 | 8.92 |
| `keep.grid` from the first card | 8.30 | 8.29 | 8.29 |
| Reference: channel column, rows 4 to 5 times finer | | 8.29 | |

- The dose is right after the implant on every mesh (9.42 to 9.46) and until the wet oxidation starts. The error comes from the oxidation.
- Cause: the deck asks for rows of 10 nm at the surface. The rebuild after `initialize` replaces them by rows of 30 to 40 nm, whatever the
  `line y` cards say. The oxide takes up too little phosphorus from such elements, and how much depends on the mesh.
- `keep.grid` was also faster here: 41 s instead of 67 s.

## 2. `keep.grid` from the first card is not enough for a whole CMOS flow

Channel column of the same PMOS through the whole flow. Boron within 0.1 µm of the surface (1e12 cm⁻²):

| Setting | After the VT implants | After the gate oxide | After the last anneal |
|---|---|---|---|
| Automatic rebuilds | 2.02 | 1.50 | 1.06 |
| `keep.grid` after the gate oxide | 2.02 | 1.50 | 1.05 |
| A: `keep.grid` from the first card to the end | 1.90 | **1.16** | **0.89** |
| B: as A, plus one `regrid` after the field oxide | 2.01 | 1.53 | 1.08 |
| C: `keep.grid` from the first card, switched off after the field oxide | 1.90 | **1.21** | **0.90** |
| **D: as A, with 10 nm rows down to 0.5 µm** | **2.08** | **1.65** | 1.11 |
| Reference: 2.5 nm rows down to 0.6 µm | 2.08 | 1.65 | 1.11 |

- The thick oxides consume the fine surface rows. With `keep.grid` nothing replaces them, so the threshold implants and the gate oxidation meet rows of
  25 nm and more, and the gate oxide takes too much boron.
- Switching `keep.grid` off (C) does not help: it does not rebuild anything by itself, and the next automatic rebuild comes only after the thin oxides.
  An explicit `regrid` (B) does, because it works at once and also with `keep.grid` on. It is still 7 % below the reference after the gate oxide.
- **Best so far: fine rows as deep as the flow consumes silicon, plus `keep.grid` from the first card (D).** Boron agrees with the reference within
  0.3 % after every step, phosphorus within 3 % (0 to 0.1 µm) and 0.5 % (0 to 0.6 µm). In the deck: `line y loc=0 spac=0.01`, `line y loc=0.5 spac=0.01`,
  `line y loc=1 spac=0.2`. The whole flow in the column took 63 s, against 108 s for today's deck.

**In 2D the order turns round: B is the setting to use, D is not.** Whole wafers, three lateral grids (0.47, 0.50, 0.53 µm), GitHub run 51657119948.
Linear threshold, lowest to highest, and its spread:

| Device | Automatic rebuilds | B: `keep.grid`, one `regrid` after the field oxide | D: `keep.grid`, 10 nm rows to 0.5 µm |
|---|---|---|---|
| NMOS 1 µm | 0.465 to 0.472 V, 7 mV | 0.500 to 0.504 V, 4 mV | 0.502 to 0.505 V, 3 mV |
| NMOS 2 µm | 0.496 to 0.502 V, 6 mV | 0.536 to 0.537 V, 2 mV | 0.532 to 0.536 V, 4 mV |
| PMOS 1 µm | −0.731 to −0.817 V, 86 mV | −0.633 to −0.665 V, 33 mV | −0.408 to −0.451 V, 43 mV |
| PMOS 2 µm | −0.759 to −0.822 V, 62 mV | −0.669 to −0.689 V, **20 mV** | −0.545 to −0.671 V, **126 mV** |
| Run time, four devices | 74 to 114 min | 130 to 164 min | 143 to 194 min |

- D agrees with the column up to the gate oxide. In the nitrogen anneal after the poly implant (0.47 µm grid) the boron of the whole wafer then grows by
  2.7 %, and by 7 % under the gate; nothing supplies it, so it is a copying error. That anneal also takes the mesh from 8,300 to 25,900 points (section 4). B loses 0.6 % there.
- B after the last anneal, 2 µm PMOS on two grids, dose to 0.6 µm: phosphorus 1 % above the fine column (automatic rebuilds: 13 to 15 %), boron 7 % above
  (26 to 30 %). The 7 % appear in the last anneal; the cause is not known.
- Lesson: a column shows which step loses dopant, but a setting has to be tested on the whole wafer.
- `rit_subcmos2014` uses B since 24 December 2026.

## 3. `keep.grid` after the gate oxide: which decks gain

Largest difference in linear threshold between runs that differ only in the lateral grid (−6 %, 0, +6 %):

| Deck, device | Automatic rebuilds | `keep.grid` after the gate oxide | after the reoxidation |
|---|---|---|---|
| `rit_subcmos2014` NMOS 1 µm / 2 µm | 7 / 6 mV | 1 / 4 mV (two grids) | |
| `rit_subcmos2014` PMOS 1 µm / 2 µm | 86 / 62 mV | 49 / 9 mV (two grids) | |
| `rit_advcmos2014` NMOS / PMOS | 23 / 17 mV | 9 / 11 mV | 11 / 6 mV |
| `rit_advcmos100` NMOS / PMOS | 7 / 5 mV | 0 mV / one grid failed in Genius | |

- What is left in the Sub-CMOS PMOS comes from section 1: the dose is already different before the gate oxide.
- The setting also moves the threshold itself: Sub-CMOS NMOS +35 mV. Compare with data again after such a change.
- `rit_advcmos2014` gains a little; its spread is already about 20 mV. The PMOS threshold moves by −17 mV (after the gate oxide) or −20 mV (after the reoxidation) on average.
- `rit_advcmos100` has no problem to fix, so it does not need the setting.

## 4. `max.points` and the layers in the gate oxide

- Before an anneal without oxidation SUPREM-IV splits thin oxides (up to 30 nm, between poly and silicon) into at least 4 layers. The elements stay about
  as wide as they are tall, so on the Sub-CMOS wafers (15 nm oxide) this makes **16,000 to 17,000 splits: from about 10,000 to 28,000 points**,
  whatever `max.points` says. The limit is only checked afterwards.
- With the old limit of 10,000 the wafers were therefore rebuilt 22 to 28 times after the gate oxide. With 25,000 (rebuild above 27,500) two of four wafers
  were still rebuilt once.
- More is not better. With 40,000 the next anneal added up to 11,800 more splits, and one or two of the four wafers stopped on each of the three grids
  ("diffusion retry budget exhausted" in the two logs that were read). One stop was repeated here: the solver fails at one silicon point under the gate
  oxide (vacancies, residual 1e8 to 4e16 in two iterations) at every time step from 60 s down to 0.5 s. The silicon there consists of slivers 2 to 4 nm
  wide and 40 to 60 nm tall, because the splits along the oxide also split the silicon below. `keep.grid` leaves them as they are; a rebuild would remove them.
- So with `keep.grid`, set the limit for the size of the wafer after the layering (here 25,000 to 30,000), and have fine silicon rows at the surface before it.
- UCB CMOS161 and CMOS180 with a higher limit from the start (shortest devices): thresholds +1 mV (NMOS) and −4 and −7 mV (PMOS), twice the run time.
  Not worth changing.
- Open, engine: layers that are only thin across the oxide, not along it, would need a few hundred points instead of 17,000 and make no slivers.
  This changes the mesh of every MOS deck, so it needs the barrier test (`run_thin_film_barrier.py`) and a rerun of the examples.

- The simple change (`keep.grid` after the gate oxide, `max.points=25000`) is not robust either: with 0.5 µm lateral grid spacing the
  1 µm PMOS stopped at the first long diffusion after the gate oxide ("diffusion retry budget exhausted"). The layering had taken it to
  27,579 points, just above the 27,500 limit, and the rebuild left silicon triangles with angles down to 3 degrees (12,000 of 46,000 below
  20 degrees). The other eleven wafers of that test ran. A limit close to the size after the layering is a trap: either stay well below it
  (many rebuilds, as today) or well above it.

## 5. Checks worth describing in the manual

- Run the deck a second time with `maskgrid spac` changed by 6 %. If the threshold moves by more than about 20 mV, the mesh decides the result.
- For the channel, a 1D-like column (`"point": [x, y]` in `layout/devices.json`) runs the whole flow in about a minute and shows which step goes wrong.
  Compare the dose in the silicon after every step with a column that has much finer rows.
