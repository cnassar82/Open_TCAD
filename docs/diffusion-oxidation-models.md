# Diffusion and Oxidation Models

SUPREM-IV has four models for how dopants diffuse and seven for how oxide grows. This page explains what each one solves, when to use it, and what range its parameters can realistically have. The dopant diffusivities themselves are on the [Calibration Parameters](calibration-parameters.md) page.

You choose both with the `method` card, one option of each kind:

```text
method two.dim viscous
```

The choice stays active until another `method` card changes it. Without one, SUPREM-IV uses `method fermi vertical`.

## Choosing a Model

| Step | Use | Why |
|---|---|---|
| Long inert anneal or drive-in | `fermi` | Point defects are at equilibrium, and it is the fastest |
| Drive-in in O₂ or steam | `two.dim` | Oxidation injects interstitials, which speed up boron and phosphorus |
| Short anneal after an implant | `two.dim` with `plus.n` on the implant | Implant damage speeds up diffusion |
| Gate, pad or screen oxide on a flat surface | `vertical` | Growth is one-dimensional |
| LOCOS, trench liner | `viscous` | Oxide flows around the corner |
| Oxide on polysilicon (gate reoxidation) | `compress` | The only model that oxidizes polysilicon |

As on the calibration page, a **hard limit** is where the model or the physics breaks, and a **realistic range** is the span of published values and simulator defaults. A dagger (†) marks an engineering estimate.

## Diffusion Models

Dopants move by pairing with point defects: interstitials (I) and vacancies (V). A dopant's diffusivity therefore scales with how many defects there are compared with equilibrium:

$$
D = D_I\,\frac{C_I}{C_I^*} + D_V\,\frac{C_V}{C_V^*}
$$

$D_I$ and $D_V$ are the parts of the dopant's own diffusivity that use each defect, and $C^*$ is the equilibrium concentration. The four models differ only in how they find $C_I/C_I^*$ and $C_V/C_V^*$.

| Model | Point defects | OED | TED |
|---|---|---|---|
| `fermi` | $C_I = C_I^*$ and $C_V = C_V^*$ everywhere | no | no |
| `two.dim` | Solved over time | yes | yes, with `plus.n` |
| `steady` | Solved, but assumed to settle instantly | yes | no |
| `full.cpl` | As `two.dim`, and the dopants also carry defects with them | yes | yes, with `plus.n` |

OED is oxidation-enhanced diffusion, and TED is transient-enhanced diffusion after an implant. Doping still changes the diffusivity in all four models, through the $n/n_i$ and $p/n_i$ terms.

### The Point-Defect Equations

`two.dim` solves one equation for each defect. For interstitials:

$$
\frac{\partial C_I}{\partial t} = \nabla\cdot\left(d_I\, C_I^*\,\nabla\frac{C_I}{C_I^*}\right)
 - k_r\left(C_I C_V - C_I^* C_V^*\right) - R_{trap} + G_{311}
$$

The terms are, in order: diffusion, recombination with vacancies, capture by traps in the crystal, and release from implant damage. At the surface, oxidation injects interstitials and the interface absorbs them:

$$
d_I\, C_I^*\,\frac{\partial}{\partial n}\frac{C_I}{C_I^*} = \theta N_{Si}\, v - K_I\left(C_I - C_I^*\right),
\qquad
K_I = K_{surf}\left[1 + K_{rat}\left(\frac{v}{v_{max}}\right)^{K_{pow}}\right]
$$

$v$ is the oxidation speed and $v_{max}$ its value on bare silicon. The injected fraction $\theta$ is explained under [Interstitial Injection During Oxidation](calibration-parameters.md#interstitial-injection-during-oxidation-theta).

- `steady` drops the $\partial C_I/\partial t$ term.
- `full.cpl` adds the defects carried by diffusing dopant pairs. SUPREM-IV prints a warning that its parameters were never fully extracted, so treat it as a research tool.

### What Difference It Makes

These 1D runs show how far boron reaches, measured at 10¹⁷ cm⁻³:

| Model | 30 min at 1000 °C in N₂ | 30 min at 1000 °C in dry O₂ | 10 min at 800 °C, `plus.n=1` |
|---|---|---|---|
| As implanted | 256 nm | 256 nm | 196 nm |
| `fermi` | 319 nm | 319 nm | 196 nm |
| `two.dim` | 319 nm | 342 nm | 725 nm |
| `steady` | 319 nm | stopped with an error | 196 nm |
| `full.cpl` | 319 nm | 342 nm | 745 nm |

The first two columns use 10¹³ cm⁻² at 50 keV, and the last uses 10¹⁴ cm⁻² at 30 keV, both with `pearson`.

- **In an inert anneal all four agree**, so `fermi` is enough.
- **During oxidation** `two.dim` adds the OED that `fermi` misses.
- **After an implant** only `two.dim` and `full.cpl` give TED. The 725 nm comes from the default point-defect values and is much too deep; see the fitted settings below.
- **`steady` can fail at the start of an oxidation.** In these 1D runs at 1000 °C it stopped on bare silicon and with 2 nm of oxide, but ran with 5 nm or more. A small 2D run on bare silicon also worked.

### Turning On TED

TED is off unless you ask for it: `plus.n` is 0 by default. The UCB CMOS161 and CMOS180 and the RIT 100 nm examples set it.

```text
implant boron dose=1e14 energy=30 dualpearson plus.n=1
```

`plus.n` is the number of extra interstitials left behind per implanted ion. If the dose is above `i311.thr`, they are stored in {311} defects and released with

$$
G_{311} = k_{311}\, C_{311}, \qquad k_{311} = k_0\, e^{-E/kT}
$$

Below that dose they are free from the start. Two optional models refine this:

- **Reversible {311} defects** (`interst silicon s311.0=…`) let the defects recapture interstitials as well as release them.
- **Boron clusters** (`boron silicon cl.ac=…`) hold boron in place where it is above about $n_i$ and interstitials are in excess, as seen in the immobile peak after an anneal.

!!! warning "TED matches measurements only with the fitted settings below"
    The default point-defect values were fitted to oxidation, not to implants, and they make TED far too strong. In a deck that needs TED, load the fitted settings after `initialize`:

    ```text
    source <Open_TCAD>/suprem4/data/models/ted_boron.mod
    ```

    The file sets the equilibrium interstitial level (`Cstar`), a constant surface absorption (`Ksurf`) and boron clusters (`cl.ac`).

    They were fitted to four published experiments and then tested on a fifth, by Michel et al. [1], that was not used in the fit. Depth of boron at 10¹⁷ cm⁻³, for 60 keV and 2 × 10¹⁴ cm⁻²:

    | Anneal | Measured | Fitted settings | Default settings |
    |---|---|---|---|
    | None | 458 nm | – | – |
    | 35 min at 800 °C | 577 nm | 580 nm | 1188 nm |
    | 15 s at 950 °C | 508 nm | 499 nm | 1136 nm |

    Over all 14 anneals, from 800 to 1000 °C, the fitted settings are within 22 nm (rms). The simulated TED ends too early, so the shortest anneals come out up to 30 nm too deep and the longest at 800 °C up to 40 nm too shallow.

    These runs start from the measured as-implanted profile. If you simulate the implant, use `dualpearson`, which includes the channeling tail: it gives a 123 nm shift for the 800 °C anneal, against 119 nm measured. Plain `pearson` leaves the tail out and gives 213 nm.

    These settings are for boron in inert anneals. They have not been checked during oxidation or for other dopants. The UCB CMOS161 deck uses the point-defect values from the LDD implant on, where every anneal is in nitrogen, and not before. They also weaken oxidation-enhanced diffusion (at 1000 °C in dry O₂, from 22 to 14 nm of extra boron depth in 30 min), which is why they are not the default. Do not use them in steps that oxidize.

### Point-Defect Parameters

| Parameter | Card | Default at 1000 °C | Hard limit | Realistic range |
|---|---|---|---|---|
| Interstitial transport $d_I C_I^*$ | `interst silicon D.0 D.E Cstar.0 Cstar.E` | 3.2 × 10⁶ cm⁻¹s⁻¹ | > 0 | within 2× of the default |
| Interstitial diffusivity $d_I$ | `D.0=1.03e6 D.E=3.22` | 1.8 × 10⁻⁷ cm²/s | > 0 | 3 × 10⁻¹¹ to 2 × 10⁻⁷ cm²/s |
| Equilibrium level $C_I^*$ | `Cstar.0=3.11e19 Cstar.E=1.58` | 1.7 × 10¹³ cm⁻³ | > 0 | 2 × 10¹³ to 1 × 10¹⁷ cm⁻³ |
| Surface absorption, no growth | `/oxide Ksurf.0=1.204e-3 Ksurf.E=0.4392` | 2.2 × 10⁻⁵ cm/s | ≥ 0 | 2 × 10⁻⁵ to 1 × 10⁻² cm/s† |
| Increase during growth | `/oxide Krat.0=6.794e8 Krat.E=1.513` | 700× | ≥ 0 | 1 to 2000×† |
| Trap density | `trap silicon total` | 2 × 10¹⁸ cm⁻³ | ≥ 0 | 10¹⁶ to 2 × 10¹⁸ cm⁻³† |
| Extra interstitials per ion | `implant plus.n` | 0 | ≥ 0 | about 1 for B; 2 to 4 for As |
| Dose where {311} defects form | `implant i311.thr` | 5 × 10¹² cm⁻² | ≥ 0 | about 5 × 10¹² cm⁻² |
| {311} release energy | `interst k311.0=9.6e15 k311.E=3.8` | 3.8 eV | > 0 | 3.6 to 4.0 eV |

- **Change `D` and `Cstar` together.** Experiments agree on the product $d_I C_I^*$, which sets how much dopants diffuse. They disagree by a factor of thousands on the two separate values, which only set how fast the defects spread. If you raise one, lower the other by the same factor.
- **`plus.n`** starts at 1 because each implanted ion that takes a lattice site leaves one silicon atom over. Heavy ions leave more. The range is from the Hobler–Moroz formula in TSUPREM-4 [2].
- **`i311.thr` and `k311`** are from Stolk et al., who saw no {311} defects below 5 × 10¹² cm⁻² and measured 3.8 ± 0.2 eV [3].
- **Trap density** depends on the wafer. Carbon is a strong trap, so epitaxial silicon needs a lower value than Czochralski.

## Oxidation Models

### How Fast Oxide Grows

`vertical`, `compress` and `viscous` solve for the oxidant inside the oxide. The fitted-formula models use the same growth law directly. On a flat surface it is Deal–Grove growth plus a thin-oxide term from Massoud:

$$
\frac{dx}{dt} = \frac{B}{A + 2x} + C\, e^{-x/L}
$$

- **$B/A$, the linear rate**, controls thin oxides, where the reaction at the silicon surface is the bottleneck.
- **$B$, the parabolic rate**, controls thick oxides, where the oxidant has to diffuse through the oxide first.
- **$C e^{-x/L}$** speeds up the first 20 nm or so. It applies to dry O₂ only.

One nanometre of silicon becomes 2.2 nm of oxide, so about 45 % of the oxide thickness lies below the original surface.

| <100> silicon at 1000 °C | $B$ | $B/A$ | Oxide after 60 min |
|---|---|---|---|
| Dry O₂ | 1.7 × 10⁻⁴ µm²/min | 7.5 × 10⁻⁴ µm/min | 48 nm |
| Steam | 5.7 × 10⁻³ µm²/min | 1.3 × 10⁻² µm/min | 411 nm |

The simulator matches this equation within 1 % from 900 to 1100 °C, dry and wet.

### Growth-Rate Parameters

Each rate is a prefactor and an activation energy. `.l` applies below the break temperature and `.h` above it.

| Parameter | Card | Default | Hard limit | Realistic range |
|---|---|---|---|---|
| $B$, dry | `oxide dry orient=111 par.h.0 par.h.e` | 12.87 µm²/min, 1.23 eV | > 0 | 1.7 to 2.8 × 10⁻⁴ µm²/min at 1000 °C; 1.0 to 2.2 eV |
| $B/A$, dry | `oxide dry orient=111 lin.h.0 lin.h.e` | 1.04 × 10⁵ µm/min, 2.0 eV | > 0 | 7 to 9 × 10⁻⁴ µm/min† at 1000 °C on <100>; 1.5 to 2.8 eV |
| $B$, wet, above 950 °C | `oxide wet par.h.0 par.h.e` | 7.0 µm²/min, 0.78 eV | > 0 | $B$ within 20 %† |
| $B/A$, wet, above 900 °C | `oxide wet orient=111 lin.h.0 lin.h.e` | 2.95 × 10⁶ µm/min, 2.05 eV | > 0 | $B/A$ within 20 %† |
| <100> rate compared with <111> | `oxide orient=100 ori.fac` | 0.595 | > 0 | 0.46 to 0.6 |
| Thin-oxide rate $C$, <100> | `oxide dry orient=100 thinox.0 thinox.e` | 2.7 nm/min at 1000 °C | ≥ 0 | 2 to 4 nm/min† at 1000 °C |
| Thin-oxide length $L$ | `thinox.l` | 6.9 nm (<100>) | > 0 | 6 to 8 nm |
| Pressure exponent of $B/A$ | `oxide dry l.pdep`, `oxide wet l.pdep` | 0.75 dry, 1.0 wet | ≥ 0 | 0.7 to 1.0† |

- **Fit thickness, not energies.** One oxide thickness fixes one rate at one temperature. Fit `thinox.0` to oxides below 20 nm and `lin.h.0` to thicker ones.
- **The energy depends on the temperature range.** Massoud et al. found a break near 950 °C: 2.2 eV below it and 1.0 eV above it for $B$, and 1.8 and 2.8 eV for $B/A$ on <100> silicon [4]. The defaults use one energy for the whole range.
- **The default dry oxides are too thin.** Against Massoud's measured curves on <100> silicon (15 to 600 Å), the rms error is 22 % at 800 °C, 16 % at 850 °C and 5 to 8 % from 900 to 1000 °C. For thin dry oxides, add `source <Open_TCAD>/suprem4/data/models/oxidation_massoud1985.mod`, which brings it to about 3 % (5 % at 1000 °C). It expects a 15 Å starting oxide.
- **Do not change** `henry.coef`, `theta` or `alpha` on the `oxide` card. They are physical constants or are cancelled inside the model. (This `theta` is not the interstitial `theta.0`.)

Three effects change the rate further, and are on by default:

| Effect | Example from the simulator |
|---|---|
| **Heavy doping** speeds up $B/A$ (Ho and Plummer), mostly in n+ silicon and at low temperature | 20 min at 900 °C on 2 × 10²⁰ cm⁻³ phosphorus: 27 nm instead of 8.5 nm dry, 212 nm instead of 53 nm wet |
| **Partial pressure** of the oxidant, from `pressure=` or the gas flows | 10 % O₂ in N₂, 60 min at 1000 °C: 14 nm instead of 48 nm |
| **Chlorine** in dry O₂, from `f.hcl=` | 3 % HCl, 60 min at 1000 °C: 62 nm instead of 48 nm |

### How the Oxide Moves

New oxide takes up more room than the silicon it replaces, so it pushes the old oxide away. The models differ in how they work out that motion.

| Model | How the oxide moves | Oxidizes poly |
|---|---|---|
| `vertical` | Straight up only | no |
| `compress` | Flows as a compressible material | **yes** |
| `viscous` | Flows as a nearly incompressible liquid; can include stress | no |
| `erfc`, `erf1`, `erf2`, `erfg` | Bird's beak shape from a formula | no |

This table compares them on a LOCOS edge: 60 min in steam at 1000 °C, with 20 nm of pad oxide and 100 nm of nitride.

| Model | Field oxide | Oxide 0.1 µm under the mask | Oxide 0.2 µm under the mask | Run time |
|---|---|---|---|---|
| `vertical` | 420 nm | 275 nm | 177 nm | 16 s |
| `compress` | 421 nm | 290 nm | 188 nm | 10 s |
| `viscous` | 421 nm | 297 nm | 190 nm | 16 s |
| `viscous` with stress | 420 nm | 207 nm | 129 nm | 73 s |
| `erfc` | 431 nm | 86 nm | 43 nm | 8 s |

- **The field oxide does not depend on the model**, so choose the model for the shape at the edges.
- **Stress matters more than the flow model here.** The first three models give nearly the same bird's beak, and only stress makes it shorter.
- **`erfc` and the other formulas do not see the nitride in your structure.** They take the mask edge from `oxide mask.edge=` and the starting thickness from `oxide initial=`. Use them for rough estimates only.
- **`compress` is the only choice for poly.** After 20 min in steam at 900 °C it grew 72 nm on polysilicon. The others left the poly unchanged.

### Stress During Oxidation

At a corner or under nitride, new oxide is squeezed, and that slows its own growth. With `method viscous` you can turn this on:

```text
oxide stress.dep=t Vc=300 Vr=15 Vd=75 Vt=0
```

Three rates then depend on stress. $\sigma_n$ is the stress normal to the silicon surface (negative when squeezed), $p$ the pressure and $\tau$ the shear stress:

$$
k_s = k_{s0}\, e^{\sigma_n V_r/kT}, \qquad
D = D_0\, e^{-p V_d/kT}, \qquad
\mu = \mu_0\,\frac{\tau V_c/2kT}{\sinh\left(\tau V_c/2kT\right)}
$$

They are the reaction at the silicon surface, the diffusion of oxidant through the oxide, and the viscosity of the oxide. Each $V$ is an activation volume: the larger it is, the more sensitive that rate is to stress.

| Parameter | Default | Hard limit | Realistic range |
|---|---|---|---|
| `Vc`, viscosity | 0 (off) | ≥ 0 | 170 to 300 Å³ |
| `Vr`, surface reaction | 0 (off) | ≥ 0 | 12 to 30 Å³ |
| `Vd`, oxidant diffusion | 0 (off) | ≥ 0 | 6 to 75 Å³ |
| `Vt`, reaction, stress along the surface | 0 (off) | ≥ 0 | 0 |
| `Dlim`, largest speed-up of diffusion in tension | 1.0 | ≥ 1 | 1.0 to 1.2 |
| Oxide viscosity (`material oxide visc.0 visc.E`) at 1000 °C | 1.8 × 10¹⁴ poise wet, 6.4 × 10¹⁶ dry | > 0 | 10¹⁴ to 10¹⁵† wet, 10¹⁵ to 10¹⁷† dry |

- **It is off by default**, and the LOCOS run took about four times as long with it on. The table above used `Vr=15 Vd=25`.
- **Fit `Vr` and `Vd` to a measured bird's beak** and keep `Vc` fixed. The published values for `Vr` and `Vd` differ from tool to tool because they absorb errors of the flow model.
- The TSUPREM-4 defaults are `Vc=300 Vr=15 Vd=75 Vt=0`, with a limit of 1.2 [2].

### Numerical Settings

These change accuracy and speed, not physics:

| Setting | Default | Advice |
|---|---|---|
| `grid.oxide` | 0.1 µm | Thickness of each new oxide layer. Use a quarter of the final oxide or less; the decks use 0.02 to 0.05 |
| `oxide.rel` | 1e-6 | Tolerance of the `viscous` solver. The decks use 1e-2 for speed |
| `oxide.gdt` | 0.25 | Largest time step, as a fraction of the time to grow one layer |

## Which Models the Example Decks Use

| Deck | `method` |
|---|---|
| `ucbcmos161`, `ucbcmos161_3d`, `ucbcmos180`, `ucbcmos180_sti`, `rit_advcmos100` | `two.dim viscous` |
| `rit_advcmos2014`, `rit_pmos150` | `fermi vertical` |
| `rit_subcmos2014` | `fermi vertical`, with `viscous` for one part of the flow |
| `rit_npn1991` | `fermi viscous` |
| `rit_siog_tft` | `fermi` |

Decks that use `fermi` have no OED, so `theta.0` has no effect in them.

## Sources

The equations come from the simulator source code, and the simulated values from runs of the shipped version. Ranges without a number combine TSUPREM-4's defaults [2] with the published values collected in `suprem4/doc/advanced_oxidation_models.md`. The two transport ranges ($d_I$ and $C_I^*$) compare the SUPREM-IV and TSUPREM-4 defaults with [5], extrapolated from 920 to 1000 °C.

1. A. E. Michel et al., "Rapid annealing and the anomalous diffusion of ion implanted boron into silicon," *Appl. Phys. Lett.* 50, 416 (1987).
2. [Taurus TSUPREM-4 User Guide Z-2007.03](https://sites.ecse.rpi.edu/courses/S23/ECSE-6300/supplements/TSuprem4_Manual.pdf), Chapter 3 and Appendix A.
3. P. A. Stolk et al., "Physical mechanisms of transient enhanced dopant diffusion in ion-implanted silicon," *J. Appl. Phys.* 81, 6031 (1997).
4. H. Z. Massoud, J. D. Plummer and E. A. Irene, "Thermal oxidation of silicon in dry oxygen," *J. Electrochem. Soc.* 132, 2685 (1985).
5. S. Matsumoto et al., [Determination of diffusivities of Si self-diffusion and Si self-interstitials using isotopically enriched single- or multi-³⁰Si epitaxial layers](https://www.cambridge.org/core/journals/mrs-online-proceedings-library-archive/article/abs/determination-of-diffusivities-of-si-selfdiffusion-and-si-selfinterstitials-using-isotopically-enriched-singleor-multi30si-epitaxial-layers/004881138ACD51DE12621207B7D2700C), MRS Proceedings.
6. C. P. Ho and J. D. Plummer, "Si/SiO₂ interface oxidation kinetics: a physical model for the influence of high substrate doping levels," *J. Electrochem. Soc.* 126, 1516 and 1523 (1979).
