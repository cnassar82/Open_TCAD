# Transient enhanced diffusion (TED) of implanted boron, fitted point-defect settings (Open_TCAD, 2026-12-22).
# Use in a deck after 'initialize' (and after any other model file):
#     source <Open_TCAD>/suprem4/data/models/ted_boron.mod
# and give each implant that should cause TED its extra interstitials:
#     implant boron dose=2e14 energy=60 dualpearson plus.n=1
#
# Fitted 2026-12-01 to Packan & Plummer 1990, Stolk 1997, Cowern 1992 and Lim 1995.  Tested on Michel et al.,
# APL 50, 416 (1987), which was not used in the fit: boron depth at 1e17 cm-3 within 22 nm rms over 14 inert
# anneals, 800-1000 C.  Known error: the transient ends too early.
#
# Not a default on purpose: it replaces the surface rates that were fitted to oxidation, and weakens
# oxidation-enhanced diffusion.  Set it after the last oxidation of a flow, as decks/ucbcmos161 does from the LDD on.
# Not checked during oxidation, for other dopants, or in a full CMOS flow.
method two.dim
interst silicon Cstar.0=5.45005e17 Cstar.E=1.11691
interst silicon /gas Ksurf.0=7.5836e-3 Ksurf.E=0 Krat.0=0 Krat.E=0
interst silicon /oxide Ksurf.0=7.5836e-3 Ksurf.E=0 Krat.0=0 Krat.E=0
# Boron clusters: immobile above 1.9 n_i while interstitials are in excess.
boron silicon cl.ac=5e-9 cl.fac=1.9 cl.n=0
