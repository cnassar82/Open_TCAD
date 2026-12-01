# Calibrated SUPREM-IV model set, 2026-11-30 (Open_TCAD).
# Use in a deck after 'initialize':   source <Open_TCAD>/suprem4/data/models/calibrated_2026.mod
# (the workbench "Start new deck" wizard can write these cards into the deck instead).
# Calibrated on UCB CMOS161 from literature and measurements other than the transistor curves:
# suprem4/doc/ucb_cmos161_benchmark.md.  Later cards in the deck override these.
#
# Point-defect diffusion with SUPREM's default interstitial injection: oxidation-enhanced diffusion
# (Carroll & Sturm); CMOS161 n-well sheet resistance 784 vs measured 770 ohm/sq (fermi: 916).
method two.dim
# Boron segregation Si/SiO2 and poly/SiO2, m(1100 C) ~0.40 (Fair & Tsai).
boron silicon /oxide Seg.0=875 Seg.E=0.91
boron poly /oxide Seg.0=875 Seg.E=0.91
# Activation kinetics (diffuse/active.c): tau = 4e-15 s exp(4.0 eV/kT), 5 s at 1050 C; active at once
# up to act.thresh.  CMOS161 S/D after the 5 s RTA: 36 / 85 vs measured 40 / 80 ohm/sq.
phosphorus silicon act.tau.0=4e-15 act.tau.E=4.0 act.thresh=1e20
boron silicon act.tau.0=4e-15 act.tau.E=4.0 act.thresh=1e19
# Active limit in implanted poly gates activated by an RTA (grain boundaries); CMOS161 gate C-V and
# poly sheet resistance.  Process dependent (grain size, doping method): override per process.
phosphorus poly act.poly=1.6e19
boron poly act.poly=4e19
