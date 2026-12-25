# Calibration Parameters

This page explains each parameter of the UCB CMOS161 process calibration: what it does physically, the equation SUPREM-IV solves with it, and the range a real wafer allows. The cards are at the top of `decks/ucbcmos161/process.in`.

Most of them are also SUPREM-IV's built-in defaults (`suprem4/data/modelrc`). Since 2026-12-25 that includes the boron segregation `Seg` and the interstitial injection `theta`, which were fitted together and belong together. Transient enhanced diffusion stays off unless a deck turns it on (`plus.n` on the implants); this deck does. The four UCB decks (`ucbcmos161`, `ucbcmos161_3d`, `ucbcmos180`, `ucbcmos180_sti`) set the values of 2026-12-25 themselves. The RIT and Polito decks keep the segregation they were fitted with (`41.44` at `0.5127` eV; `rit_advcmos100`: `1126` at `0.91` eV), so their results do not change.

## How to Read the Parameters

Most parameters come in pairs. `.0` is a prefactor and `.E` an activation energy in eV, and together they give a value that depends on temperature:

$$
X(T) = X_0 \, e^{-E/kT}, \qquad k = 8.617\times10^{-5}\ \text{eV/K}
$$

- **Judge the value at the process temperature, not the prefactor.** `theta.0=5.711` does not mean that more silicon is injected than is oxidized. At 1000 °C it means 0.97 %.
- **The two numbers of a pair are not independent.** At 1050 °C, changing `.E` by 0.1 eV has the same effect as changing `.0` by a factor of 2.4. To change `.E` and keep the value at a reference temperature $T_r$, use $X_0' = X_0\, e^{(E'-E)/kT_r}$.

Each section below gives two kinds of limit:

- **Hard limit:** the model or the physics breaks beyond it.
- **Realistic range:** the span of published values and simulator defaults. A dagger (†) marks an engineering estimate, used where there were not enough published values.

### Overview

| Cards | What they control | Value at 1000 °C | Fit them to |
|---|---|---|---|
| [`theta`](#interstitial-injection-during-oxidation-theta) | Interstitials injected by oxidation | 0.97 % of oxidized Si | Well depth after an oxidizing drive-in |
| [`Dim`, `Dimm`, `Dvm`, `Dvmm`](#phosphorus-diffusion-at-high-concentration-dim-dimm-dvm-dvmm) | Phosphorus diffusion at high doping | 5× intrinsic at 10²⁰ cm⁻³ | N+ junction depth |
| [`phosphorus oxide Dix`](#phosphorus-diffusion-in-oxide-dix) | Phosphorus passing through oxide | 1.9 × 10⁻¹⁷ cm²/s | Flat band and $V_T$ under an n+ gate |
| [`/gas Trn`](#phosphorus-evaporation-gas-trn) | Phosphorus lost from bare surfaces | 8.0 × 10⁻⁹ cm/s | Dose left after an inert anneal |
| [`Seg`](#boron-segregation-at-the-oxide-seg) | Boron split between Si and SiO₂ | $m$ = 0.26 | Surface boron, NMOS $V_T$ and body effect |
| [`/oxide Trn`](#boron-transport-across-the-oxide-interface-trn) | How fast that split is reached | 1.7 × 10⁻⁷ cm/s | PMOS $\Delta L$ after a short RTA |
| [`boron Dix`, `Dip`](#boron-diffusion-in-silicon-dix-dip) | Boron diffusion | 1.5 × 10⁻¹⁴ cm²/s intrinsic | P-well and P+ junction depth |
| [`act.tau`, `act.thresh`](#dopant-activation-in-silicon-acttau-actthresh) | Activation speed in short anneals | $\tau$ = 27 s (P), 14 s (B) | S/D sheet resistance after the RTA |
| [`act.poly`](#active-doping-in-polysilicon-actpoly) | Active doping in poly gates | not temperature dependent | Gate C–V in inversion |

## Interstitial Injection During Oxidation: `theta`

```text
interst silicon /oxide theta.0=5.711 theta.E=0.70
interst poly    /oxide theta.0=5.711 theta.E=0.70
```

When silicon oxidizes, a small fraction $\theta$ of the consumed atoms does not end up in the oxide. These atoms are pushed into the crystal as interstitials. Boron and phosphorus diffuse with the help of interstitials, so they move faster under a growing oxide. This is oxidation-enhanced diffusion (OED).

The injected flux is

$$
g = \theta(T)\, N_{Si}\, v, \qquad \theta(T) = \theta_0\, e^{-\theta_E/kT}
$$

where $N_{Si} = 5\times10^{22}\ \text{cm}^{-3}$ and $v$ is the speed at which the silicon surface recedes. The surface also absorbs interstitials, at a rate $K_I$, and the balance sets how far their concentration $C_I$ rises above the equilibrium value $C_I^*$:

$$
\mathbf{J}_I\cdot\mathbf{n} + K_I\,(C_I - C_I^*) = g
$$

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `theta.0` | 5.711 | $0 \le \theta(T) \le 1$ | 0.1† to 2 with `theta.E=0.5481`; higher with a higher energy |
| `theta.E` | 0.70 eV | ≥ 0 | 0 to 1 eV† |
| $\theta$ at 1000 °C | 0.97 % | | 0.07 % to 1.4 % |

**Raising it** gives deeper wells and lower surface doping after oxidizing steps. Inert anneals do not change.

- The original SUPREM-IV value is `theta.0=1.97`, fitted to many OED experiments. In a 30 min dry oxidation at 850 °C this set raises $C_I/C_I^*$ at the surface to 12, the built-in value until 2026-12-25 (0.35 at 0.5481 eV) to 3.9, and 1.97 to 18. Carroll and Sturm measured 11.5 [1]; at 750 °C they measured about 24, where this set gives 22. We assumed dry oxygen, because the abstract does not give the ambient.
- The measured n-well profile fixes $\theta$ at 1100 °C (1.54 %). The electrical data alone do not fix the energy: 0.60 to 0.70 eV fit equally well, each with its own `Seg`, and Carroll and Sturm's data choose 0.70 eV.
- It needs `method two.dim` or `full.cpl`. With `method fermi`, interstitials stay at equilibrium and `theta` has no effect.
- The `poly` card has no effect in this deck. SUPREM-IV oxidizes polysilicon only with `method compress`, and the deck uses `viscous`.

## Phosphorus Diffusion at High Concentration: `Dim`, `Dimm`, `Dvm`, `Dvmm`

```text
phosphorus silicon Dim.0=0.0  Dim.E=4.00  Dvm.0=4.44  Dvm.E=4.00
phosphorus silicon Dimm.0=0.0 Dimm.E=4.37 Dvmm.0=44.2 Dvmm.E=4.37
```

A phosphorus atom moves by pairing with a point defect, either an interstitial or a vacancy. In heavily doped n-type silicon the extra electrons charge those defects and make pairs more common, so phosphorus diffuses faster where it is more concentrated:

$$
D_P = \left[D_{ix} + D_{im}\frac{n}{n_i} + D_{imm}\left(\frac{n}{n_i}\right)^2\right]\frac{C_I}{C_I^*}
    + \left[D_{vx} + D_{vm}\frac{n}{n_i} + D_{vmm}\left(\frac{n}{n_i}\right)^2\right]\frac{C_V}{C_V^*}
$$

In the names, `i` and `v` stand for interstitial and vacancy. `x`, `m` and `mm` stand for a neutral, singly negative and doubly negative defect. $n$ is the electron concentration and $n_i$ the intrinsic one, about $7\times10^{18}\ \text{cm}^{-3}$ at 1000 °C.

The neutral term is not in the card list because it keeps its default, `Dix.0=3.85 Dix.E=3.66`. At 1000 °C and $n = 10^{20}\ \text{cm}^{-3}$ ($n/n_i = 14$), the three active terms are:

| Term | Contribution to $D_P$ |
|---|---|
| Neutral, `Dix` | 1.3 × 10⁻¹⁴ cm²/s |
| Singly charged, `Dvm` | 0.9 × 10⁻¹⁴ cm²/s |
| Doubly charged, `Dvmm` | 4.4 × 10⁻¹⁴ cm²/s |

**What the calibration changes.** The numbers 4.44 and 44.2 are Fair's published values [2]. Original SUPREM-IV and TSUPREM-4 assign them to interstitials (`Dim`, `Dimm`). This set moves them to vacancies (`Dvm`, `Dvmm`). In an inert anneal at equilibrium both choices give the same diffusion. They differ when interstitials are in excess, during oxidation or after an implant: with the vacancy assignment, the heavily doped N+ region does not get the full interstitial boost, which prevents an unrealistic burst of diffusion in the RTA.

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `Dvm.0` + `Dim.0` | 4.44 + 0 cm²/s | each ≥ 0 | sum 2 to 9† at 4.00 eV |
| `Dvmm.0` + `Dimm.0` | 44.2 + 0 cm²/s | each ≥ 0 | sum 22† to 175 at 4.37 eV |
| `Dvm.E`, `Dim.E` | 4.00 eV | > 0 | 3.4 to 4.4 eV |
| `Dvmm.E`, `Dimm.E` | 4.37 eV | > 0 | 3.4 to 4.4 eV |

**Raising `Dvm.0` or `Dvmm.0`** deepens the N+ junction and flattens its top. Lightly doped regions such as the n-well barely change.

- The sum is what a junction depth measures. The split between `i` and `v` is a modeling choice, and only OED or transient-enhanced diffusion data can test it.
- 175 is the value fitted for the emitter in `decks/rit_npn1991`, four times Fair's.
- `Dim.E` and `Dimm.E` have no effect while their prefactors are 0.

## Phosphorus Diffusion in Oxide: `Dix`

```text
phosphorus oxide Dix.0=7.23 Dix.E=4.44
```

This sets how fast phosphorus travels through SiO₂. It decides whether phosphorus from an n+ poly gate can cross the gate oxide into the channel:

$$
D_{ox} = D_{ix,0}\, e^{-D_{ix,E}/kT}, \qquad \text{distance} \approx \sqrt{D_{ox}\, t}
$$

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `Dix.0` | 7.23 cm²/s | ≥ 0 | set by $D_{ox}$ below |
| `Dix.E` | 4.44 eV | > 0 | 3.5 to 4.5 eV |
| $D_{ox}$ at 1000 °C | 1.9 × 10⁻¹⁷ cm²/s | | 1 × 10⁻¹⁷ to 1 × 10⁻¹⁶ cm²/s |

**Raising it** lets more phosphorus through a thin gate oxide, which lowers the NMOS $V_T$.

- The value is from Ghezzo and Brown's review [3] and is also the TSUPREM-4 default. The original SUPREM-IV pair, `7.6e-3` and `3.5`, is 5.5 times faster at 1000 °C.
- The range is for dry thermal oxide. Oxide heavily doped with phosphorus behaves like a glass and is much faster.

## Phosphorus Evaporation: `/gas Trn`

```text
phosphorus silicon /gas Trn.0=0.60 Trn.E=1.99
phosphorus poly    /gas Trn.0=0.60 Trn.E=1.99
```

Phosphorus evaporates from a bare silicon or poly surface during an inert anneal. The loss is proportional to the surface concentration $C_s$:

$$
F = h\, C_s, \qquad h = T_{rn,0}\, e^{-T_{rn,E}/kT}
$$

At 1000 °C, $h = 8.0\times10^{-9}$ cm/s. A surface held at $10^{19}\ \text{cm}^{-3}$ then loses about $5\times10^{12}\ \text{cm}^{-2}$ per minute.

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `Trn.0` | 0.60 cm/s | ≥ 0 (0 = sealed surface) | 0 to 1.5 cm/s at 1.99 eV |
| `Trn.E` | 1.99 eV | ≥ 0 | 1.8 to 2.3 eV |

**Raising it** removes more dose from uncapped surfaces, which raises sheet resistance.

- 1.5 is the original SUPREM-IV and TSUPREM-4 value, for a clean surface. A thin native oxide slows evaporation, so a real furnace step falls between 0 and 1.5.
- The energy agrees with a measured sublimation energy for phosphorus on silicon of 199 ± 22 kJ/mol, or 2.06 ± 0.23 eV [4].
- It acts only where silicon or poly touches the gas. Any oxide or nitride cap turns it off.

## Boron Segregation at the Oxide: `Seg`

```text
boron silicon /oxide Seg.0=89.7 Seg.E=0.64
boron poly    /oxide Seg.0=89.7 Seg.E=0.64
```

Boron prefers oxide to silicon. At equilibrium the concentrations on the two sides of the interface have a fixed ratio, the segregation coefficient $m$:

$$
m = \left.\frac{C_{Si}}{C_{SiO_2}}\right|_{eq} = S_0\, e^{-S_E/kT}
$$

With $m < 1$, a growing oxide draws boron out of the silicon and leaves the surface depleted. The effect is stronger at low temperature:

| $m$ at | 900 °C | 1000 °C | 1100 °C | 1200 °C |
|---|---|---|---|---|
| **Built-in default** — Fair and Tsai, wet or near-dry O₂ [5] (`89.7`, `0.64` eV) | 0.16 | 0.26 | 0.40 | 0.58 |
| Intermediate fit of 2026-12-25 before `PolySi` BGN was restored (`23.34`, `0.4812` eV) | 0.20 | 0.29 | 0.40 | 0.53 |
| Set of 2026-12-23 (`41.44`, `0.5127` eV), in most RIT and the Polito decks | 0.26 | 0.39 | 0.54 | 0.73 |
| Built-in default until 2026-12-25 (`875`, `0.91` eV) | 0.11 | 0.22 | 0.40 | 0.67 |
| Original SUPREM-IV (`1126`, `0.91` eV) | 0.14 | 0.28 | 0.51 | 0.87 |
| Fair and Tsai, truly dry O₂ [5] | 0.51 | 0.67 | 0.83 | 1.0 |

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `Seg.0` | 89.7 | > 0 (0 blocks all transport) | set by $m$ below |
| `Seg.E` | 0.64 eV | | 0.33 to 0.91 eV |
| $m$ at 1100 °C | 0.40 | > 0 | 0.4 to 0.8 |
| $m$ at 900 °C | 0.16 | > 0 | 0.1 to 0.5 |

**Raising `Seg.0`** keeps more boron at the silicon surface, which raises the NMOS $V_T$ and body effect.

- Only a trace of water (about 20 ppm) moves a dry oxidation to the wet values [5], so the wet row suits most furnaces.
- **Both 900 °C and 1100 °C are Fair and Tsai's published values [5].** Earlier on 2026-12-25, while `PolySi` bandgap narrowing was still turned off, `Seg` at 900 °C had been fitted to `0.20` (`23.34 / 0.4812 eV`). Once `PolySi` BGN (`+34 mV`) was restored and 2D NMOS was compared against the **wide-device** BSIM3 SPICE card (removing the 30–37 mV LOCOS narrow-width `K3` shift that a 2D cut does not include), `0.20` sat +13 to +42 mV too high across body biases, whereas Fair and Tsai's published `0.16` matches 0.4 µm wide-device $V_T(V_B)$ within 9.9 mV RMS (`−9 / +17 / −5 / 0 mV` at $V_B = 0\text{–}3\,\text{V}$) and lowers the 1D Gate C–V rms from 0.089 to 0.083 fF/µm². The PMOS does not depend on it. The fit holds with `theta.0=5.711 theta.E=0.70`.
- UCB CMOS150 still has NMOS thresholds that are too low with either value; it was not used for the fit.
- An oxide that does not grow takes little boron, whatever $m$ is, because boron hardly moves in it: 0.2 nm in 30 min at 900 °C. SUPREM-IV follows that depth until the dopant has crossed the mesh cell at the interface, so the loss no longer depends on the height of the oxide's rows. For a BF₂ extension (1e14 cm⁻², 10 keV through 7.5 nm oxide, 30 min at 900 °C) it is 6 to 7 %, and 5 % when resolved exactly. With $m$ = 0.16 the exact loss is about 3 %, and with 0.51 there is none.
- **Why the default before that (875, 0.91 eV) was replaced.** Until 2026-12-23 a growing oxide took only about half the boron that $m$ asks for, and `875` was chosen with this error. The oxide now holds $C_{Si}/m$ throughout, so the old value would take too much boron from the silicon surface.

## Boron Transport Across the Oxide Interface: `Trn`

```text
boron silicon /oxide Trn.0=1.66e-7 Trn.E=0.0
boron poly    /oxide Trn.0=1.66e-7 Trn.E=0.0
```

`Seg` sets the final split of boron between silicon and oxide. `Trn` sets how fast the interface gets there. The flux from silicon into oxide is

$$
F = \frac{h}{\sqrt{m}}\left(C_{Si} - m\, C_{SiO_2}\right), \qquad h = T_{rn,0}\, e^{-T_{rn,E}/kT}
$$

and it stops when $C_{Si} = m\,C_{SiO_2}$. In time $t$ the interface can exchange the boron held in about $\sqrt{m}\,h\,t$ of oxide. With the earlier `1e-8` that is 0.3 nm in a 5 s RTA at 1050 °C, and about 60 nm in 30 min at 900 °C; the default is 17 times faster. Boron's slow diffusion in the oxide limits the exchange further (see [`Seg`](#boron-segregation-at-the-oxide-seg)): equilibrium holds at the interface, not through the whole oxide.

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `Trn.0` | 1.66 × 10⁻⁷ cm/s | ≥ 0 (0 = blocked) | 1 × 10⁻⁸† to 1.7 × 10⁻⁷ cm/s |
| `Trn.E` | 0 eV | ≥ 0 | 0 in published sets; a real interface jump is thermally activated |

**Raising it** returns more implanted boron from the screen oxide to the silicon during the RTA. In this process that spreads the P-LDD under the gate and increases the PMOS $\Delta L$. Since 2026-12-23 the oxide's own diffusion limits this: in a 1D test of the P-LDD, transport 17 times faster changed the boron left in the silicon by less than 1 %.

- Below about 1 × 10⁻¹⁰ cm/s, even a 30 min furnace step at 900 °C no longer reaches equilibrium at the interface.
- 1.66 × 10⁻⁷ cm/s is the published default (0.1 µm/min in TSUPREM-4). Until 2026-12-23 this deck used `1e-8`.

!!! warning "This value depends on the oxide mesh"
    Boron diffuses only about 0.08 nm inside oxide in 5 s at 1050 °C, so in reality very little can reach the interface. A simulated oxide layer 2 nm thick gives up its boron much too easily. This test puts 8 nm of oxide doped to 10²⁰ cm⁻³ on silicon and lists the boron found in the silicon:

    | `Trn.0` | Oxide layers | After 5 s at 1050 °C | After 60 min more |
    |---|---|---|---|
    | 1.66e-7 | 4 (default) | 6.8 × 10¹² cm⁻² | 2.3 × 10¹³ cm⁻² |
    | 1.66e-7 | 32 | 1.4 × 10¹² cm⁻² | 2.2 × 10¹³ cm⁻² |
    | 1e-8 | 4 (default) | 2.2 × 10¹² cm⁻² | 2.3 × 10¹³ cm⁻² |
    | 1e-8 | 32 | 1.1 × 10¹² cm⁻² | 2.2 × 10¹³ cm⁻² |

    Most of what `1e-8` corrects is the coarse oxide mesh. Treat it as an effective value for RTA steps with the default four layers, not as a material constant, and check it again if you change the oxide mesh.

## Boron Diffusion in Silicon: `Dix`, `Dip`

```text
boron silicon Dix.0=0.347 Dix.E=3.46 Dip.0=0.41 Dip.E=3.46
```

Boron also diffuses by pairing with point defects. Its diffusivity has a neutral part and a part that grows with the hole concentration $p$:

$$
D_B = \left(D_{ix} + D_{ip}\frac{p}{n_i}\right)\left[F_i\frac{C_I}{C_I^*} + (1-F_i)\frac{C_V}{C_V^*}\right]
$$

$F_i = 0.94$ is the share that moves with interstitials, a default that this set does not change. Only active boron moves. Boron that is clustered or not yet activated stays in place.

In lightly doped silicon $p = n_i$, so only the sum matters: $D_{ix,0} + D_{ip,0} = 0.757$ cm²/s, Fair's published value [2]. The split decides how much faster heavily doped P+ regions diffuse.

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `Dix.0` + `Dip.0` | 0.757 cm²/s | each ≥ 0 | 0.5 to 0.8 cm²/s at 3.46 eV |
| `Dip.0` share of the sum | 54 % | 0 to 100 % | 45 % to 95 % |
| `Dix.E`, `Dip.E` | 3.46 eV | > 0 | 3.4 to 3.7 eV† |

**Raising `Dix.0`** deepens every boron profile. **Raising `Dip.0`** mainly deepens P+ junctions and the P-LDD.

- Fair and TSUPREM-4 put 95 % in the hole-dependent part (0.037 + 0.72). The SUPREM-IV.GS manual uses 45 % (0.28 + 0.23).
- To change the P+ junction without moving the wells, change the split and keep the sum.
- Until 2026-12-23 the UCB CMOS161 deck lowered both values about three times for the 900 °C TEOS anneal, to stand for fluorine from the BF₂ implant. It no longer does; boron clusters (`cl.ac`) act there now. `decks/rit_npn1991` raises both by 1.7 to fit its base.

## Dopant Activation in Silicon: `act.tau`, `act.thresh`

```text
phosphorus silicon act.tau.0=4e-15 act.tau.E=4.0 act.thresh=1e20
boron      silicon act.tau.0=2e-15 act.tau.E=4.0 act.thresh=1e19
```

An implanted atom conducts only after it settles on a lattice site. Up to the concentration `act.thresh` ($C_{th}$) this happens at once. Above it, the active concentration $C_a$ approaches its equilibrium value $C_{eq}$ with a time constant $\tau$:

$$
\frac{dC_a}{dt} = \frac{C_{eq} - C_a}{\tau}, \qquad \tau = \tau_0\, e^{+\tau_E/kT}
$$

The sign in the exponent is positive, so activation is faster when hotter. $C_{eq}$ is the full concentration, up to the solid solubility. After a time $t$, a fraction $1 - e^{-t/\tau}$ of the way to equilibrium is done.

| $\tau$ at | 900 °C | 1000 °C | 1050 °C | 1100 °C |
|---|---|---|---|---|
| Phosphorus | 10 min | 27 s | 6.9 s | 1.9 s |
| Boron | 5 min | 14 s | 3.4 s | 1.0 s |
| TSUPREM-4 default, all dopants | 15 min | 34 s | 8.0 s | 2.1 s |

| | Phosphorus | Boron | Hard limit | Realistic range |
|---|---|---|---|---|
| `act.tau.0` | 4 × 10⁻¹⁵ s | 2 × 10⁻¹⁵ s | ≥ 0 (0 = instant activation) | set by $\tau$ below |
| `act.tau.E` | 4.0 eV | 4.0 eV | > 0 | 3.6 to 4.7 eV |
| $\tau$ at 1050 °C | 6.9 s | 3.4 s | | 1 to 20 s† |
| `act.thresh` | 10²⁰ cm⁻³ | 10¹⁹ cm⁻³ | ≤ solid solubility | P: 2 × 10¹⁹ to 3.6 × 10²⁰; B: 9 × 10¹⁸ to 1.5 × 10²⁰ |

**Raising `act.tau.0`** leaves less dopant active after an RTA, which raises S/D sheet resistance. **Raising `act.thresh`** lowers it.

- Measured activation energies are 4.1 eV for phosphorus and 4.7 eV for boron [6]. TSUPREM-4 uses 4.2 eV for both.
- The lower end of the `act.thresh` range is TSUPREM-4's rule (1 × $n_i$ for boron and 2 × $n_i$ for phosphorus, at 1050 °C). The upper end is the solid solubility at 1050 °C. A higher threshold turns the model off.
- One anneal cannot fix both `act.tau.0` and `act.tau.E`. Keep the energy and fit the prefactor, unless you have sheet resistances at two temperatures.

!!! warning "Amorphizing implants bypass these cards"
    If an implant turns the surface amorphous, the layer regrows at the start of the next anneal and its dopant becomes active at once, up to `spe.max` (5 × 10²⁰ cm⁻³ for phosphorus). The deck's N+ implant (40 keV, 3 × 10¹⁵ cm⁻²) does this and its P+ implant does not. The amorphization model was added after these values were fitted. In a 1D column of each source/drain, with the deck's RTA:

    | Sheet resistance (Ω/sq) | N+ | P+ |
    |---|---|---|
    | No kinetics (`act.tau.0=0`) | 28 | 49 |
    | Kinetics, amorphization turned off | **39** | – |
    | Kinetics, as shipped | 33 | **77** |
    | Measured (Table 8) | 40 | 80 |

    The boron values still fit. The N+ sheet resistance no longer responds much to `act.tau.0`: ten times the set value gives only 36 Ω/sq, against 61 with amorphization turned off. Changing `spe.max` between 2.5 × 10²⁰ and 10²¹ cm⁻³ makes no difference. Lowering it to 10²⁰ brings back 39 Ω/sq, but that is below the usual level after regrowth (about 5 × 10²⁰).

## Active Doping in Polysilicon: `act.poly`

```text
phosphorus poly act.poly=1.35e+19
boron      poly act.poly=4e+19
```

In polysilicon many dopant atoms sit at grain boundaries, where they do not conduct. Even a heavily implanted gate is therefore only partly active, and a thin layer of it depletes when the transistor turns on. `act.poly` ($L$) limits the active concentration. The limit is soft: above $L$, the active concentration keeps rising slowly with the total concentration $C$:

$$
C_a = \begin{cases} C & C \le L \\[4pt] L\left[1 + 0.1\,\ln\!\left(10\,\dfrac{C}{L} - 9\right)\right] & C > L \end{cases}
$$

With $1.2\times10^{20}\ \text{cm}^{-3}$ of dopant in the gate, this set gives $1.9\times10^{19}$ active for phosphorus and $5.2\times10^{19}$ for boron. Compare those values with a gate C–V measurement, not the card values.

| | Set value | Hard limit | Realistic range |
|---|---|---|---|
| `phosphorus poly act.poly` | 1.35 × 10¹⁹ cm⁻³ | ≤ total doping and solid solubility (0 = off) | 5 × 10¹⁸† to 1 × 10²⁰ cm⁻³ |
| `boron poly act.poly` | 4 × 10¹⁹ cm⁻³ | same | 5 × 10¹⁸† to 1 × 10²⁰ cm⁻³ |

**Raising it** reduces gate depletion. The inversion capacitance and drive current rise, and $|V_T|$ and gate sheet resistance fall.

- Implanted gates usually stay below 10²⁰ cm⁻³ active [7]. UCB's own fit to this wafer's C–V gave about 2 × 10¹⁹ cm⁻³ for the n+ gate, which agrees with the value above.
- It depends on the process, through the grain size, the poly deposition and the last anneal. Refit it for each process.

## Not in This Set

- **Phosphorus interface trap:** the deck also has a `phosphorus silicon trap.max=1.4e14 …` card, which removes active phosphorus at the Si/SiO₂ interface (Oh & Ward 1998 monolayer capacity is 6.8e14 cm⁻²). See [Process Modeling](process-modeling.md#point-defects-ted-activation-and-interface-trapping).
- **Boron interface trap:** off, because the deck does not set `trap.max` on `boron`.

## Sources

The published values come from the papers below. TSUPREM-4 defaults come from Appendix A of the [Taurus TSUPREM-4 User Guide Z-2007.03](https://sites.ecse.rpi.edu/courses/S23/ECSE-6300/supplements/TSuprem4_Manual.pdf), converted to cm and seconds, and original SUPREM-IV values from the `modelrc` this project started from and the SUPREM-IV.GS manual. The simulated values on this page come from 1D runs of the shipped simulator.

1. M. S. Carroll and J. C. Sturm, [Quantitative measurement of interstitial flux and surface super-saturation during oxidation of silicon](https://www.cambridge.org/core/journals/mrs-online-proceedings-library-archive/article/quantitative-measurement-of-interstitial-flux-and-surface-supersaturation-during-oxidation-of-silicon/8BF54F49DC96A6743A49812F478705E4), MRS Proceedings.
2. R. B. Fair, in *Impurity Doping Processes in Silicon*, ed. F. F. Y. Wang, North-Holland, 1981 (as used by TSUPREM-4).
3. M. Ghezzo and D. M. Brown, "Diffusivity summary of B, Ga, P, As, and Sb in SiO₂," *J. Electrochem. Soc.* 120, 146 (1973) (as used by TSUPREM-4).
4. P. E. Thompson et al., [Phosphorus doping of silicon at substrate temperatures above 600 °C](https://www.nist.gov/publications/phosphorus-doping-silicon-substrate-temperatures-above-600-degc), *Thin Solid Films* (2009).
5. R. B. Fair and J. C. C. Tsai, [Theory and direct measurement of boron segregation in SiO₂ during dry, near dry, and wet O₂ oxidation](https://scholars.duke.edu/publication/687620), *J. Electrochem. Soc.* 125, 2050 (1978).
6. A. Mokhberi et al., [A comparative study of dopant activation in boron, BF₂, arsenic, and phosphorus implanted silicon](https://doi.org/10.1109/TED.2002.1013274), *IEEE Trans. Electron Devices* 49, 1183 (2002).
7. UC Berkeley EE130, Lecture 23, Spring 2003 (poly gate depletion).
