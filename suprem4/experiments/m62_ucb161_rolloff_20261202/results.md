# m62 PMOS roll-off (2026-12-02)

All: B activation kinetics on (30f74b3), endpoint spacer etch (gate oxide kept as S/D implant screen) + UCB
10 nm oxide etch before Ti (silicide2.in), P trap 1e14, P act.poly 9e18, van Dort QM restricted to
|net doping| < 1e19 (genius ddm_solver.cc; the L = 2 um first run oscillated at a source corner and hit
maxit at every bias: elec/ abandoned, elec_r2/ is the result).

| | Vt(0) | Vt(1) | Vt(3) | g1/g2 |
|---|---|---|---|---|
| Fig. 18b L=2 | -0.602 | -0.856 | -1.158 | 0.556/0.519 |
| sim L=2 (elec_r2) | -0.597 | -0.845 | -1.141 (sweep to 1.8 V at write-up) | 0.543/0.509 |
| Fig. 18b L=0.4 | -0.567 | -0.765 | -0.960 | 0.433/0.367 |
| sim L=0.4 dual S/D | -0.572 | -0.784 | -0.997 | 0.463/0.397 |
| sim L=0.4 single S/D | -0.573 | -0.784 | -1.000 | 0.461/0.399 |

- Roll-off Vbs=0: 25 mV (meas 35); Vbs=3: 144 mV (meas 198). S/D channelling tail has no effect on Vt.
- m59's L=0.4 (-0.533) carried ~1e17 numerically leaked boron in the channel (thin_film_conform, see
  m60 strayb.py); m62 channels are clean (<= 3e15) by luck of the mesh.
- Open: short-channel body effect too strong (g at 0.4 um falls 20 % vs 30 % measured); thin-film leak fix.
