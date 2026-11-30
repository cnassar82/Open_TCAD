"""Workbench report notes for the CMOS180 NMOS decks (build_decks.py writes them as '#|' lines).

Each entry follows the checkpoint of the same name; 'title' opens the deck.  The text is Markdown
for workbench/deck_report.py, with its @structure / @profile / @value / @image directives.  Paths
are relative to the run case (the folder holding the .str checkpoints); report/ in that folder is
written by report.py (I-V plots, SRA overlay, metrics), report_assets/ beside this file holds the
figures taken from the report PDF.  str.format fields: split, isolation, well_p, well_b, vt_bf2.

Cut coordinates (um): source contact 2.0-3.5, gate 5.5-5.8, drain contact 7.8-9.3; the channel
cut is x = 5.65, the source/drain cut x = 2.75.
"""

NOTES = {
    'title': """
        # UCB CMOS180 NMOS, {split} split

        Process and device simulation of the n-channel transistor of the UC Berkeley 0.35 um CMOS
        baseline, run CMOS180 (L. Petho, A. Pongracz, *0.35 um CMOS process on six-inch wafers,
        Baseline Report VI*, UCB/EECS-2008-168, 2008).  The flow follows the run sheet of
        Appendix B step by step ("App. B n" below); isolation is {isolation}.

        - **Cut:** a 2D slice along the channel, 11.3 um wide: field | source | 0.3 um gate | drain
          | field.  The gate is the 0.3 um drawn length of the Table 6 devices (W/L = 2.5/0.3);
          contacts are 1.5 um holes 2.0 um from the gate, and metal lines are 3.5 um (App. D, E).
          The report has no artwork, so these masks are assumed.
        - **Tools:** SUPREM-IV with the geometry core (process) and Genius (drift-diffusion
          device simulation).
        - **Measured data:** Table 6 and the SRA profiles (Figs. 3-4) were measured on the LOCOS
          wafers; the five STI wafers failed at poly lithography.  The LOCOS split is therefore
          the one to compare with measurement.
        """,

    'initial': """
        ## 1. Starting wafer (App. B 0)

        p-type <100> silicon, 20-60 ohm-cm.  The simulation uses 5.5e14 cm-3 boron (~24 ohm-cm):
        the flat substrate level of both SRA profiles in Fig. 3.  The simulated depth is 10 um.
        """,

    'wells': """
        ## 2. Twin wells (App. B 7-17)

        - 250 A pad oxide and 2200 A nitride, then the NWELL photo.  The NMOS cut stays under
          nitride and resist, so the n-well implant (phosphorus, {well_p}, 1e13) does not reach it.
        - Nitride and pad oxide strip, then a new pad oxide and nitride.  The PWELL photo opens
          this cut: boron, {well_b}, 5e12, at 7 degrees tilt (all implants, Table 4).
        - Well drive-in: 1100 C, 150 min dry O2, with N2 ramps (800 -> 1075 C) before and a 15 min
          N2 anneal after.
        - The wafer enters this furnace from an HF dewet, so the N2 ramp would see bare silicon.
          With the stock silicon/gas transport, bare silicon loses dopant to the gas.  The deck
          deposits the 15 A chemical oxide that the pre-furnace clean leaves.
        - BHF strips the drive-in oxide.

        Net doping down the future channel after the drive-in:

        @profile wells.str 5.65 0 5.65 5 field=NetDoping scale=log samples=400 title="Net doping after the well drive-in, x = 5.65 um"
        """,

    'pad_nitride': """
        ## 3. Pad oxide and LOCOS nitride (App. B 18)

        250 A pad oxide (1000 C 21 min dry + 15 min N2) under the LOCOS mask nitride.  The run
        sheet says "Target: 200 A".  This is read as 2000 A, because a 200 A film cannot hold off a
        5500 A field oxidation.
        """,

    'active': """
        ## 4. Active area (App. B 19-20)

        The ACTIVE photo and nitride etch open the field regions (x < 1.5 and x > 9.8 um).

        @structure active.str window=0,11.3,-0.4,0.4 title="Nitride opened over the field"
        """,

    'field_implant': """
        ## 5. Field implant (App. B 21-22)

        The PFIELD photo covers the active area with resist.  Boron (80 keV, 2e13) goes into the
        p-well field, to keep the field threshold above the supply.

        @structure field_implant.str field=Boron scale=log window=0,4,-1.2,1.2 title="Field boron (log10 cm-3) at the source-side field edge"
        """,

    'locos': """
        ## 6. LOCOS field oxidation (App. B 23)

        1000 C, 120 min wet O2, then 20 min N2; the target is 5500 A.  The viscous oxide model
        forms the bird's beak under the nitride edge.  Field boron segregates into the growing
        oxide.

        @structure locos.str window=0,4,-0.8,0.8 mesh=1 title="Field oxide and bird's beak (source side)"
        @structure locos.str field=Boron scale=log window=0,4,-0.8,1.2 title="Boron (log10 cm-3) under the field oxide"
        """,

    'nitride_strip': """
        ## 7. Nitride strip (App. B 24)

        A 10:1 HF dip removes the oxynitride skin, hot phosphoric acid removes the nitride (~4 h),
        and HF removes the pad oxide to dewet.

        @structure nitride_strip.str window=0,11.3,-0.8,0.8 title="After the nitride and pad oxide strip"
        """,

    'trench': """
        ## 4. Trench etch (App. B 19-20)

        The STI photo opens the field.  The etch goes through the nitride, the pad oxide and 1.5 um
        of silicon.

        @structure trench.str window=0,4,-0.4,1.8 title="Trench at the source-side field"
        """,

    'liner': """
        ## 5. Trench liner (App. B 21)

        250 A thermal liner: 1000 C, 21 min dry O2, then 15 min N2.

        @structure liner.str window=0,4,-0.4,1.8 mesh=1 title="Liner oxide"
        """,

    'fill': """
        ## 6. TEOS fill (App. B 22)

        2 um TEOS (P-5000).

        @structure fill.str window=0,11.3,-2.4,1.8 title="Trench fill"
        """,

    'cmp': """
        ## 7. CMP (App. B 23)

        CMP removes the 2 um of TEOS and stops on the nitride.  Next, HF and hot phosphoric acid
        strip the nitride and the pad oxide (App. B 24).

        @structure cmp.str window=0,11.3,-0.4,1.8 title="After CMP"
        """,

    'screen_oxide': """
        ## 8. Sacrificial and screen oxides (App. B 25-26)

        - Sacrificial oxide: 250 A, 900 C 40 min dry.  It is stripped in 25:1 HF.
        - Screen oxide: 250 A, 900 C 40 min dry, then 15 min N2.
        """,

    'threshold': """
        ## 9. NMOS threshold adjust (App. B 27-28)

        BF2, 50 keV, {vt_bf2} cm-2 (Table 1), through the screen oxide.

        @profile threshold.str 5.65 -0.05 5.65 1 field=Boron scale=log samples=400 title="Boron down the channel after the Vt implant"
        """,

    'gate_oxide': """
        ## 10. Gate oxide (App. B 31)

        - The screen oxide is stripped in 25:1 HF.
        - The run sheet gives 850 C, 30 min dry O2, then 30 min N2 at 900 C.  That grows 65 A here,
          as in the 2005 TSUPREM4 deck ("simulated 67A, real 80A").
        - The measured oxide is 7.7 nm (Table 6), so the deck oxidizes for 40 min and grows 77 A.
        """,

    'gate': """
        ## 11. Polysilicon gate (App. B 31d-33)

        2500 A undoped LPCVD poly, patterned to 0.3 um.  The poly is doped later by the N+
        source/drain implant.

        @structure gate.str window=4.6,6.7,-0.5,0.4 mesh=1 title="Gate stack and mesh"
        """,

    'ldd': """
        ## 12. N-LDD and junction regrid (App. B 36-37)

        - Arsenic, 30 keV, 5e13.  The implant is done in two halves, at +7 and -7 degrees tilt
          (rotation 0 and 180 degrees), so each gate edge is shadowed once.
        - Before the remaining thermal steps, the deck regenerates the mesh on the dopant gradient
          (`regrid decades=0.5 hmin=0.005`): no element spans more than half a decade of
          concentration, down to a 50 A minimum spacing.  This resolves the gate-edge junctions
          for the device simulation.

        @structure ldd.str field=NetDoping scale=log window=4.6,6.7,-0.4,0.4 mesh=1 title="Net doping (log10) and the regridded mesh at the gate"
        """,

    'spacers': """
        ## 13. Spacers (App. B 38-39)

        - 4000 A TEOS, then a 900 C, 30 min N2 anneal.
        - Anisotropic spacer etch to endpoint plus overetch: 0.42 um.  This also clears the ~80 A
          of gate oxide over the source and drain, so the Ti of step 46 reacts with the silicon
          there.

        @structure spacers.str window=4.3,7,-0.7,0.4 title="Oxide spacers"
        """,

    'source_drain': """
        ## 14. N+ source/drain and gate (App. B 42-43)

        Phosphorus, 40 keV, 3e15, self-aligned to the spacers.  The same implant dopes the poly
        gate.

        @structure source_drain.str field=NetDoping scale=log window=1,10.3,-0.7,1 title="Net doping (log10) after the N+ implant"
        """,

    'rta': """
        ## 15. Activation RTA (App. B 45)

        450 C 30 s, 900 C 10 s, 1050 C 5 s.  This is the last high-temperature step; it sets the
        junctions.

        @structure rta.str field=NetDoping scale=log window=4.3,7,-0.7,0.6 title="Net doping (log10) at the gate after the RTA"
        """,

    'silicide': """
        ## 16. Titanium silicide (App. B 46)

        - Ar sputter clean.
        - 300 A Ti.
        - Two-step RTA in N2: 450 C 20 s, then 650 C 15 s.
        - Piranha strip of the unreacted Ti.

        TiSi2 forms on the source, the drain and the gate (the TSUPREM-4 silicide model).

        @structure silicide.str window=4.3,7,-0.7,0.4 title="TiSi2 on source, drain and gate"
        """,

    'psg': """
        ## 17. PSG (App. B 47)

        7000 A PSG and a densification RTA (450 C 30 s, 900 C 10 s), which also forms C54 TiSi2.
        The phosphorus in the glass is not modelled.

        @structure psg.str title="After the PSG"
        """,

    'contacts': """
        ## 18. Contacts (App. B 48-49)

        Contact etch through the PSG to the silicide: 1.5 um holes, 2.0 um from the gate.

        @structure contacts.str title="Contact holes"
        """,

    'metal1': """
        ## 19. Metal 1 (App. B 50-53)

        6000 A Al/2% Si, patterned into 3.5 um lines.  The Ti liner is omitted.  The 400 C sinter
        is not simulated: dopants do not move at 400 C.

        @structure metal1.str title="Final NMOS structure"
        @structure metal1.str window=4.3,7,-0.7,0.6 mesh=1 title="Final mesh at the gate (device simulation mesh)"

        # Final doping

        @structure metal1.str field=NetDoping scale=log window=1,10.3,-0.7,1.2 title="Net doping (log10 |Nd - Na|, cm-3)"

        Vertical cut through the source/drain.  The silicon surface is under the TiSi2 at about
        y = 0.16 um; the junction is the dip.

        @profile metal1.str 2.75 0.1 2.75 0.8 field=NetDoping scale=log samples=500 title="Source/drain, x = 2.75 um"

        @value report/xj.json nmos.xj_um title="Simulated S/D junction depth (Table 6: 0.24 um)" unit=um

        Down the channel (x = 5.65 um): the Vt implant near the surface, then the p-well.

        @profile metal1.str 5.65 0.1 5.65 4 field=NetDoping scale=log samples=500 title="Channel, x = 5.65 um"

        Lateral cut 20 nm under the silicon surface, through the source, channel and drain.

        @profile metal1.str 4.5 0.18 6.8 0.18 field=NetDoping scale=log samples=500 title="Lateral, y = 0.18 um"

        ## Comparison with SRA (Fig. 3)

        Spreading-resistance profile of the p-well monitor (EECS-2008-168, Fig. 3), and the
        simulated channel profile with points read from that figure:

        @image report_assets/fig3_pwell_sra.png title="EECS-2008-168 Fig. 3: p-well SRA (carrier concentration)"
        @image report/pwell_vs_sra.png title="Simulated net doping under the channel vs Fig. 3 points (read by eye)"

        # Electrical characteristics

        - **Export:** the final structure goes to Genius (decks/ucbcmos180/prepare_electrical.py).
          Each TiSi2 region is merged into the Al or poly electrode it touches.  The body is an
          ohmic boundary at the wafer back.  Interfaces carry QF = 1e10 cm-2, the poly gate work
          function is 4.17 eV, and mobility uses the Lucent model (with field dependence).
        - **Statistics:** Boltzmann.  With Fermi-Dirac statistics the LOCOS NMOS equilibrium
          stalls in Genius.  On the STI NMOS, the two differ by 1 mV in Vt and 1 % in K.
        - **Sweeps (Table 6 conditions):**
          - linear Id-Vg at Vd = 50 mV for Vbs = 0, -1 and -3 V;
          - saturation Id-Vg at Vd = 3.3 V.
        - **Extraction** (decks/ucbcmos180/electrical_analyze.py):
          - Vt: linear extrapolation at maximum gm, minus Vd/2;
          - K = muCox from gm_max;
          - gamma at Vsb = 1 V and 3 V, with phiB from Table 6's substrate concentration;
          - SS: the steepest decade;
          - leakage: Id at Vg = 0, Vd = 3.3 V.

        @image report/idvg_lin.png title="Linear Id-Vg, Vd = 50 mV, Vbs = 0 / -1 / -3 V"
        @image report/idvg_log.png title="Subthreshold: linear (Vd = 50 mV) and saturation (Vd = 3.3 V)"
        @image report/vt_body.png title="Body effect: Vt vs source-body bias"

        ## Extracted parameters vs Table 6

        @value report/metrics.json nmos.Vt_V title="Vt (Table 6: 0.54 V)" unit=V
        @value report/metrics.json nmos.SS_mV_dec title="Subthreshold swing (Table 6: 79)" unit=mV/dec
        @value report/metrics.json nmos.K_uA_V2 title="K = muCox (Table 6: 74)" unit=uA/V2
        @value report/metrics.json nmos.gamma1 title="gamma at 1 V (Table 6: 0.18)" unit=V^0.5
        @value report/metrics.json nmos.gamma2 title="gamma at 3 V (Table 6: 0.15)" unit=V^0.5
        @value report/metrics.json nmos.leak_A_per_um title="Leakage at 3.3 V (Table 6: 3.2e-10)" unit=A/um
        @value report/metrics.json nmos.Ion_A_per_um title="Id at Vg = Vd = 3.3 V" unit=A/um

        ## Discussion

        - **Vt and SS** are close to Table 6.  SS is a few mV/dec steeper than measured; the
          simulation has a single interface charge and no traps.
        - **K is about twice Table 6.**  Genius's mobility already includes the transverse-field
          degradation.  Table 6 also gives nearly equal K for the NMOS and PMOS (74 and 69), which
          is unusual for electron vs hole mobility.  That suggests Table 6's K uses a different
          W/L, Leff or definition, rather than pointing to a missing model here.
        - **Body effect (gamma)** is higher than measured.  The simulated p-well is more heavily
          doped near the surface than the SRA.
        - **The junctions are deeper than Table 6's 0.24 um.**  The depth is measured from the
          silicon surface under the silicide.  Table 6's measurement reference is not stated.
        - **Leakage** is below the measured value.  The 2D cut has no area or perimeter junction
          leakage, and no gate-induced drain leakage (GIDL) model.
        """,
}
