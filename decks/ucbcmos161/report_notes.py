"""Workbench report notes for the CMOS161 NMOS deck (build_decks.py writes them as '#|' lines).

Markdown with workbench/deck_report.py directives; paths relative to the run case (the NMOS
folder with the checkpoints).  report/ there is written by compare.py --report.  Cut (um): field
0-1.5 | source contact 2.15-3.35 | gate 4.05-4.45 | drain contact 5.15-6.35 | field 7.05-8.55.
"""

NOTES = {
    'title': """
        # UCB CMOS161 NMOS

        Process and device simulation of the n-channel transistor of the UC Berkeley 0.35 um CMOS
        baseline run CMOS161 (A. Horvath, S. Parsa, H.-Y. Wong, *0.35 um CMOS process on six-inch
        wafers, Baseline Report IV*, UCB/ERL M05/15, 2005).

        **Why this run:** the report has, for the same wafers, (a) SRP profiles, C-V, Id-Vg and the
        Table 8 parameters, and (b) UCB's own TSUPREM4 deck (Appendix C) and MEDICI decks
        (Appendix D) with their results.  It is the only data set with both measurement and an
        industry simulator on known inputs, so it checks this flow and its calibration.

        - Flow: the Appendix B run sheet, split group wafers 1-3 (n-well 1e13, NMOS Vt BF2 4e12,
          PMOS Vt P 2e12), the simulated target group of Table 4.
        - Masks: from the TSUPREM4 deck (0.4 um gate, 1.2 um contacts 0.7 um from the gate).
        - Reference curves: extracted exactly from the report's vector charts
          (decks/ucbcmos161/reference/cmos161_figures.json).
        - Models (calibrated from literature and independent measurements, not the transistor
          curves; suprem4/doc/ucb_cmos161_benchmark.md): point-defect diffusion (method two.dim,
          calibrated OED theta.0=0.35), Fair-Tsai high-C P vacancy split, Lindhard-Meyer
          screen-oxide angular dechanneling, boron segregation m(1100 C) ~0.40 (Fair & Tsai),
          bare-Si P evaporation (Trn.0=0.60), activation kinetics after the short RTA (act.tau),
          and poly activation limits 1.35e19 P / 4e19 B (act.poly).  Checks: S/D 39 / 71-83 vs
          40 / 80 ohm/sq, Xj 0.22 / 0.30 vs 0.25 / 0.26 um, Xw 2.58 vs 2.60 um.
        """,

    'initial': """
        ## 1. Starting wafer (App. B 0-3)

        p-type <100>, 36-63 ohm-cm: 3e14 cm-3 boron, as UCB's TSUPREM4 deck.  The 250 A initial
        oxide (950 C, 30 min dry + 20 min N2) is stripped before the first pad oxide; UCB's deck
        leaves it out.
        """,

    'wells': """
        ## 2. Twin wells (App. B 3-13)

        - 250 A pad oxide + 180 nm nitride (thinner than CMOS180's 220 nm).
        - N-well: phosphorus 150 keV, 1e13 (this cut is masked).  P-well: boron 60 keV, 5e12.
        - Drive-in: a 60 min ramp from 750 to 1100 C, then 150 min dry O2 and 15 min N2 at 1100 C.
          SUPREM-IV has no ramp card, so the ramp is four 15 min steps at the segment mid
          temperatures (UCB: `diffusion time=60 temp=750 t.final=1100 inert`).  The 15 A
          chemical oxide of the pre-furnace clean covers the bare silicon during the N2 ramp.

        @profile wells.str 4.25 0 4.25 5 field=NetDoping scale=log samples=400 title="Net doping after the well drive-in, x = 4.25 um (future channel)"
        """,

    'locos': """
        ## 3. LOCOS (App. B 14-19)

        Pad oxide + 180 nm nitride, active photo, p-well field implant (boron 80 keV, 2e13), then
        1000 C 2 h wet O2 + 20 min N2 (target 550 nm; UCB measured 520 nm, their TSUPREM4 gave
        600 nm).

        @structure locos.str window=0,4,-0.8,0.8 mesh=1 title="Field oxide and bird's beak (source side)"
        """,

    'nitride_strip': """
        ## 4. Nitride strip, sacrificial and screen oxides (App. B 20-22)

        10:1 HF, hot phosphoric, BHF; 250 A sacrificial oxide (900 C 40 min dry), stripped; 250 A
        screen oxide (900 C 40 min dry + 15 min N2).  UCB's deck grew 130 A here (measured 200 A)
        and deposited 60 A to make up.

        @structure nitride_strip.str window=0,8.55,-0.8,0.8 title="After the nitride and pad oxide strip"
        """,

    'threshold': """
        ## 5. NMOS Vt implant (App. B 23-24)

        BF2 50 keV, 4e12 through the screen oxide.

        @profile threshold.str 4.25 -0.05 4.25 1 field=Boron scale=log samples=400 title="Boron down the channel after the Vt implant"
        """,

    'gate_oxide': """
        ## 6. Gate oxide and poly (App. B 27)

        The run sheet's 850 C 30 min dry oxidation grows ~65 A here; UCB's TSUPREM4 grew 67 A and
        added 14 A to reach the measured 80 A.  This deck oxidizes 42.5 min to grow ~80 A (Table 8:
        8 nm), then 30 min N2 at 900 C and 250 nm undoped poly.
        """,

    'gate': """
        ## 7. Gate (App. B 28-29)

        @structure gate.str window=3.4,5.1,-0.5,0.4 mesh=1 title="0.4 um poly gate and mesh"
        """,

    'ldd': """
        ## 8. N-LDD and junction regrid (App. B 32-33)

        Arsenic 30 keV, 5e13 in two halves at +7 / -7 degrees.  The mesh is regenerated on the
        dopant gradient (`regrid decades=0.5 hmin=0.005`) before the remaining thermal steps.

        @structure ldd.str field=NetDoping scale=log window=3.4,5.1,-0.4,0.4 mesh=1 title="Net doping (log10) at the gate after the LDD implant"
        """,

    'spacers': """
        ## 9. Spacers (App. B 34-35)

        4250 A TEOS (run sheet 4000-4500 A for a 3000 A spacer), 900 C 30 min, anisotropic etch to
        endpoint with overetch, which clears the gate oxide over source and drain.  UCB's deck
        deposited and etched 0.30 um.

        @structure spacers.str window=3.2,5.3,-0.7,0.4 title="Oxide spacers"
        """,

    'rta': """
        ## 10. N+ implant and RTA (App. B 39-41)

        Phosphorus 40 keV, 3e15 into source, drain and gate; RTA 900 C 10 s + 1050 C 5 s in N2.

        @structure rta.str field=NetDoping scale=log window=1,7.6,-0.7,1 title="Net doping (log10) after the RTA"
        """,

    'silicide': """
        ## 11. Titanium silicide (App. B 42): end of the simulated flow

        Sputter clean, 300 A Ti, RTA 650 C 15 s, piranha strip.  TiSi2 forms on source, drain and
        gate.  The flow stops here: PSG (whose 900 C 10 s densification moves dopants ~1 nm),
        contacts and metal are not simulated; the device simulation contacts the source/drain
        silicide directly, as UCB's MEDICI contacted the silicon.

        @structure silicide.str window=3.2,5.3,-0.7,0.4 title="TiSi2 on source, drain and gate"
        @structure silicide.str title="Final NMOS structure"
        @structure silicide.str field=NetDoping scale=log window=1,7.6,-0.7,1.2 title="Net doping (log10 |Nd - Na|, cm-3)"

        # Doping profiles vs SRP and TSUPREM4

        Source/drain cuts through the source contact (x = 2.75 um), depth from the top of the
        silicide; channel cuts through the gate, placed so the silicon surface sits at the gate
        oxide dip of the SRP (UCB aligned their TSUPREM4 curve the same way).  The PMOS panels are
        the PMOS run of the same flow.

        @image report/profiles.png title="Figs. 6-9: this work vs SRP (measured) and UCB's TSUPREM4"

        @value report/comparison.json process.nmos.xj_um_from_surface.ours title="NMOS S/D junction, this work (SRP 0.25, TSUPREM4 0.46)" unit=um
        @value report/comparison.json process.pmos.xj_um_from_surface.ours title="PMOS S/D junction, this work (SRP 0.26, TSUPREM4 0.34)" unit=um
        @value report/comparison.json process.nmos.well_depth_um.ours title="NMOS p-well depth (Table 8: 3.6)" unit=um
        @value report/comparison.json process.pmos.well_depth_um.ours title="PMOS n-well depth (Table 8: 2.6)" unit=um

        # Electrical characteristics vs measurement and MEDICI

        Genius drift-diffusion on the final structures (the CMOS180 export): TiSi2 source and
        drain electrodes with the measured contact resistance (Table 8: 198 / 40 ohm um), the poly
        a doped semiconductor contacted by its TiSi2 (gate depletion), QF = 1e10 cm-2 (as UCB's
        MEDICI), Lucent mobility, Boltzmann statistics.  UCB's MEDICI used concentration + HP field
        mobility, SRH, Auger and band-to-band tunnelling.  Currents are scaled to the drawn
        W = 2.5 um.  Measured and MEDICI curves are put through the same Table 8 extraction as
        this work (compare.py).

        @image report/idvg.png title="Figs. 11-12: Id-Vg at |Vd| = 50 mV and 3.3 V"
        @image report/body.png title="Fig. 15: linear Id-Vg at |Vbs| = 0-3 V"
        @image report/idvd.png title="Fig. 17: Id-Vd at |Vg| = 1-4 V"

        # Gate C-V and poly depletion (Fig. 10)

        The middle of the 100 x 100 um capacitor is one-dimensional: a C-V column (run.py
        --layout cv) goes through the same process.  In the device model (cv.py) the poly stays a
        doped semiconductor (Genius PolySi), contacted by its silicide, so gate depletion is
        included.  The curve is quasi-static: the gate charge from Gauss's law in the oxide at each
        bias, C = dQ/dVg (Genius's AC solver fails in this build).

        - Accumulation matches (4.12 vs 4.15 fF/um2): the 8 nm oxide is right.
        - With SUPREM's poly doping (1.2e20, all active) inversion returns to 4.1: no depletion.
        - With the active poly doping capped at 2e19, inversion follows the measured 3.5-3.6 and
          its slope: the same effective gate doping as UCB's quantum-mechanical fit, and consistent
          with the measured poly sheet resistance (200 ohm/sq, ~3x that of fully active poly).
          SUPREM-IV activated all poly dopant; real poly keeps much of it inactive at grain
          boundaries.  The act.poly model (1.6e19 phosphorus) now does this in SUPREM.

        @image report/cv.png title="Fig. 10: measured C-V, UCB's QMCV fit, and this work with three active poly levels"

        ## Table 8 parameters

        One extraction for everything (compare.py).  The Table 8 method (linear extrapolation at
        maximum gm, K, gamma) needs linear-scale data, so the measured values come from Fig. 15;
        applied there it reproduces Table 8 (NMOS Vt 0.64 / K 70 vs 0.67 / 68, PMOS 0.55 / 30 vs
        0.57 / 28).  Figs. 11-12 are log charts: constant-current Vt (0.1 uA x W/L at |Vd| = 50 mV),
        SS (1e-9 to 1e-7 A), Ion and leakage are compared there for measured, MEDICI and this work.

        @value report/comparison.json electrical.nmos.ours.Vt_V title="NMOS Vt, this work (measured 0.64, Table 8 0.67)" unit=V
        @value report/comparison.json electrical.nmos.ours.K_uA_V2 title="NMOS K, this work (measured 70, Table 8 68)" unit=uA/V2
        @value report/comparison.json electrical.nmos.ours.gamma1 title="NMOS gamma 1 V, this work (measured 0.46)" unit=V^0.5
        @value report/comparison.json electrical.nmos.ours.Vt_cc_V title="NMOS constant-current Vt, this work (measured 0.71)" unit=V
        @value report/comparison.json electrical.nmos.medici.Vt_cc_V title="NMOS constant-current Vt, UCB MEDICI" unit=V
        @value report/comparison.json electrical.nmos.ours.SS_mV_dec title="NMOS SS, this work (measured 91)" unit=mV/dec
        @value report/comparison.json electrical.nmos.ours.Ion_A_per_um title="NMOS Ion, this work (measured 3.0e-4, MEDICI 6.1e-4)" unit=A/um
        @value report/comparison.json electrical.pmos.ours.Vt_V title="PMOS |Vt|, this work (measured 0.55, Table 8 0.57)" unit=V
        @value report/comparison.json electrical.pmos.ours.K_uA_V2 title="PMOS K, this work (measured 30, Table 8 28)" unit=uA/V2
        @value report/comparison.json electrical.pmos.ours.gamma1 title="PMOS gamma 1 V, this work (measured 0.40)" unit=V^0.5
        @value report/comparison.json electrical.pmos.ours.Vt_cc_V title="PMOS constant-current |Vt|, this work (measured 0.63, MEDICI 0.67)" unit=V
        @value report/comparison.json electrical.pmos.ours.Ion_A_per_um title="PMOS Ion, this work (measured 1.9e-4, MEDICI 3.4e-4)" unit=A/um
        """,
}
