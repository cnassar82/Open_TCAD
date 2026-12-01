# Dry O2 oxidation of (100) silicon after Massoud, Plummer & Irene, JECS 132, 1745 (1985) (Open_TCAD, 2026-12-01).
# Use in a deck after 'initialize':  source <Open_TCAD>/suprem4/data/models/oxidation_massoud1985.mod
# Validation: decks/validation/oxidation_massoud1985 (Fig. 2, 800-1000 C, 15-600 A: 2.5-3 % rms at 800-950 C).
#
# B and B/A: the paper's Arrhenius fits for (100), break at 1000 C (Table III / eqs. p. 1751), in um2/min and
# um/min.  SUPREM's linear rate is for (111) times ori.fac (100: 0.595), so the prefactors are divided by 0.595
# (exact for (100); (111) then 1.68x (100) instead of the paper's 2.18x).  Valid below ~1000 A (the paper).
oxide dry par.l.0=1.70e5 par.l.e=2.22 par.h.0=0.131 par.h.e=0.68 p.break=1000
oxide dry orient=111 lin.l.0=1.235e4 lin.l.e=1.76 lin.h.0=5.93e9 lin.h.e=3.20 l.break=1000
# Thin regime, dX/dt += C exp(-X/L): fitted to Fig. 2 with the B, B/A above (L as SUPREM's default 69 A;
# E 2.20 vs 2.37 eV).  The fit needs a 15 A starting oxide (native 7 A + the unresolved fast first stage),
# so start dry oxidations on a 15 A oxide (e.g. the chemical oxide of the pre-furnace clean).
oxide dry orient=100 thinox.0=1.43e6 thinox.e=2.203 thinox.l=0.00684
