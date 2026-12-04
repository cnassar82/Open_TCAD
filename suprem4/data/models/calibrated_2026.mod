# Calibrated SUPREM-IV model set, 2026-12-03 (Open_TCAD).
# Use in a deck after 'initialize':   source <Open_TCAD>/suprem4/data/models/calibrated_2026.mod
# (the workbench "Start new deck" wizard writes these cards into new decks by default).
# Calibrated on UCB CMOS161 1D SRP profiles (Figs. 6-9), Table 8 Xj/Rs/Xw, Fig. 10 gate C-V
# (with van Dort QM), and Vt implant splits (Figs. 19-20).  These silicon physics parameters
# are also the SUPREM-IV defaults in suprem4/data/modelrc (along with Lindhard-Meyer
# screen-oxide angular dechanneling in implant/pearson.c).  Later cards in a deck override these.
#
# Point-defect diffusion with calibrated oxidation-enhanced diffusion (OED):
method two.dim
interst silicon /oxide theta.0=0.35 theta.E=0.5481
interst poly /oxide theta.0=0.35 theta.E=0.5481
# Fair-Tsai high-C phosphorus vacancy split: keep intrinsic Dix 100% interstitial for OED,
# move charged high-C Dim/Dimm to vacancies (Dvm/Dvmm) to eliminate unphysical P-I RTA burst.
phosphorus silicon Dim.0=0.0 Dim.E=4.00 Dvm.0=4.44 Dvm.E=4.00
phosphorus silicon Dimm.0=0.0 Dimm.E=4.37 Dvmm.0=44.2 Dvmm.E=4.37
# Phosphorus diffusivity in SiO2 (Ghezzo & Brown / TSUPREM-4): prevents spurious N+ poly
# P penetration through 10-15 nm gate oxides during 1000 C S/D anneals.
phosphorus oxide Dix.0=7.23 Dix.E=4.44
# Phosphorus surface evaporation transport on bare silicon/poly during inert ramps.
phosphorus silicon /gas Trn.0=0.60 Trn.E=1.99
phosphorus poly /gas Trn.0=0.60 Trn.E=1.99
# Boron segregation Si/SiO2 and poly/SiO2, m(1100 C) ~0.40 (Fair & Tsai), and calibrated
# boron diffusivity: conserve intrinsic D_int = Dix.0 + Dip.0 = 0.757 (3.46 eV) for well drives
# while keeping high-C Dip.0=0.41 (CMOS161 1D Fig. 6 Xj & 2D P-LDD).
boron silicon /oxide Seg.0=875 Seg.E=0.91
boron poly /oxide Seg.0=875 Seg.E=0.91
boron silicon Dix.0=0.347 Dix.E=3.46 Dip.0=0.41 Dip.E=3.46
# Activation kinetics (diffuse/active.c): tau = act.tau.0 exp(4.0 eV/kT); active at once
# up to act.thresh.  CMOS161 S/D after 5 s 1050 C RTA: ~39 / 71-83 vs measured 40 / 80 ohm/sq.
phosphorus silicon act.tau.0=4e-15 act.tau.E=4.0 act.thresh=1e20
boron silicon act.tau.0=2e-15 act.tau.E=4.0 act.thresh=1e19
# Active limit in implanted poly gates activated by an RTA (grain boundaries); CMOS161 gate C-V
# (van Dort QM) and poly sheet resistance.  Process dependent (grain size, doping method): override per process.
phosphorus poly act.poly=1.35e19
boron poly act.poly=4e19
