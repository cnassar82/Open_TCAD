# SUPREM-IV Command Reference

Auto-generated from `suprem4/src/data/suprem.key` by `docs/tools/gen_command_ref.py`.
Covers **47 commands** (2 new commands and 235 new parameters tagged `NEW` relative to upstream SUPREM-IV.GS).

> **Tip:** In Open TCAD Wafer Fab, most common commands can be inserted and edited through the process wizards. This reference documents the underlying card syntax for users editing decks directly.

## Command Index

| Command | Summary |
|---|---|
| [`antimony`](#antimony) | Configure antimony diffusivity, clustering, segregation, activation kinetics, and poly limits. |
| [`arsenic`](#arsenic) | Configure arsenic diffusivity, clustering, segregation, activation kinetics, and poly limits. |
| [`beryllium`](#beryllium) | Configure beryllium diffusion and segregation parameters. |
| [`boron`](#boron) | Configure boron diffusivity, clustering, segregation, activation kinetics, and poly limits. |
| [`boundary`](#boundary) | Set boundary conditions along exposed or reflective edges of the structure. |
| [`carbon`](#carbon) | Configure carbon diffusion parameters. |
| [`cesium`](#cesium) | Configure cesium diffusion parameters. |
| [`contour`](#contour) | Draw iso-concentration or iso-value contour lines on a 2D plot. |
| [`cpulog`](#cpulog) | this card is for the logging of cpu data |
| [`deposit`](#deposit) | Deposit a conformal or planar material layer onto the top surface of the structure. |
| [`device`](#device) | Configure legacy device-solver options. |
| [`diffuse`](#diffuse) | Perform thermal diffusion, oxidation, or continuous temperature-ramp annealing. |
| [`echo`](#echo) | Print a message or evaluated expression to standard output. |
| [`etch`](#etch) | Remove material isotropically, directionally, by polygon, CMP, or all of a material. |
| [`generic`](#generic) | this card allows definitions of the generic impurity constants when these change - make sure diffuse_init code changes as well as command |
| [`germanium`](#germanium) | Configure germanium diffusion parameters. |
| [`gold`](#gold) | Configure gold diffusion and trap parameters. |
| [`implant`](#implant) | Perform analytical (Gaussian, Pearson, dual-Pearson, tilted) ion implantation. |
| [`initialize`](#initialize) | Initialize the simulation mesh, wafer orientation, and background doping (or read a structure file). |
| [`interstitial`](#interstitial) | Configure silicon self-interstitial diffusion, recombination, and {311} cluster kinetics. |
| [`isilicon`](#isilicon) | Configure implanted silicon damage/interstitial parameters. |
| [`line`](#line) | Define a 1D mesh grid line location and spacing along the X or Y axis. |
| [`magnesium`](#magnesium) | Configure magnesium diffusion and segregation parameters. |
| [`man`](#man) | Display online help for a SUPREM-IV command from the help directory. |
| [`material`](#material) | Set generic material properties. |
| [`method`](#method) | Configure numerical discretization, solvers, oxidation/diffusion models, and mesh limits. |
| [`mode`](#mode) | Select 1D or 2D simulation mode. |
| [`option`](#option) | Control interactive echoing, verbosity, and runtime diagnostic flags. |
| [`oxide`](#oxide) | Set silicon dioxide growth, viscosity, and stress parameters. |
| [`pause`](#pause) | it's nice to have one of these around |
| [`phosphorus`](#phosphorus) | Configure phosphorus diffusivity, clustering, segregation, activation kinetics, poly limits, and interface trapping. |
| [`plot.1d`](#plot1d) | Plot a 1D cross-section of the selected quantity. |
| [`plot.2d`](#plot2d) | Plot a 2D mesh, boundary, or contour visualization. |
| [`print.1d`](#print1d) | Print tabulated 1D cross-section values of the selected quantity. |
| [`printf`](#printf) | card for output of comments |
| [`profile`](#profile) | Read an external 1D doping profile file into the structure. |
| [`region`](#region) | Define a rectangular material region bounded by tagged mesh lines. |
| [`regrid`](#regrid) `NEW` | Adaptively refine or coarsen the mesh using solution gradients or geometry-core remeshing. |
| [`remesh`](#remesh) `NEW` | Rebuild or adapt the 2D mesh through the geometry core. |
| [`select`](#select) | Select an expression or doping/solution quantity for plotting, printing, or extraction. |
| [`selenium`](#selenium) | Configure selenium diffusion and segregation parameters. |
| [`stress`](#stress) | SUPREM-IV `stress` command. |
| [`structure`](#structure) | Write or read a SUPREM-IV structure file (.str) or export mesh/doping data. |
| [`tin`](#tin) | Configure tin diffusion parameters. |
| [`trap`](#trap) | Configure point-defect trap parameters. |
| [`vacancy`](#vacancy) | Configure silicon vacancy diffusion, equilibrium concentration, and recombination parameters. |
| [`zinc`](#zinc) | Configure zinc diffusion parameters. |

## `antimony`

Configure antimony diffusivity, clustering, segregation, activation kinetics, and poly limits.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.214` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `3.65` | Activation energy for Vo diffusivity - eV |
| `Dim.0` | `float` | `15.0` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `4.08` | Activation energy for V- diffusivity - eV |
| `Fi` | `float` | `0.05` | Fractional Interstitialcy component |
| `act.tau.0` `NEW` | `float` | — | activation time constant prefactor, s (0 = instant) |
| `act.tau.E` `NEW` | `float` | — | activation energy of the time constant, eV |
| `act.thresh` `NEW` | `float` | — | concentration activated at once, cm-3 |
| `spe.max` `NEW` | `float` | — | active concentration left by solid-phase epitaxial regrowth of amorphous silicon (diffuse/sper.c) |
| `act.poly` `NEW` | `float` | — | active limit in poly, cm-3 |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `arsenic`

Configure arsenic diffusivity, clustering, segregation, activation kinetics, and poly limits.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.214` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `3.65` | Activation energy for Vo diffusivity - eV |
| `Dim.0` | `float` | `15.0` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `4.08` | Activation energy for V- diffusivity - eV |
| `Fi` | `float` | `0.05` | Fractional Interstitialcy component |
| `Ctn.0` | `float` | `-102.205` | log of pre exponential clustering coeff |
| `Ctn.E` | `float` | `0.33` | Activation energy of clustering |
| `act.tau.0` `NEW` | `float` | — | activation time constant prefactor, s (0 = instant) |
| `act.tau.E` `NEW` | `float` | — | activation energy of the time constant, eV |
| `act.thresh` `NEW` | `float` | — | concentration activated at once, cm-3 |
| `spe.max` `NEW` | `float` | — | active concentration left by solid-phase epitaxial regrowth of amorphous silicon (diffuse/sper.c) |
| `act.poly` `NEW` | `float` | — | active limit in poly, cm-3 |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `beryllium`

Configure beryllium diffusion and segregation parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dip.0` | `float` | `0.0` | Pre-exponential constant for V+ cm2/sec |
| `Dip.E` | `float` | `0.0` | Activation energy for V+ diffusivity - eV |
| `Dipp.0` | `float` | `0.0` | Pre-exponential constant for V++ cm2/sec |
| `Dipp.E` | `float` | `0.0` | Activation energy for V++ diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `boron`

Configure boron diffusivity, clustering, segregation, activation kinetics, and poly limits.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.037` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `3.46` | Activation energy for Vo diffusivity - eV |
| `Dip.0` | `float` | `0.72` | Pre-exponential constant for V+ cm2/sec |
| `Dip.E` | `float` | `3.46` | Activation energy for V+ diffusivity - eV |
| `Fi` | `float` | `0.9` | Fractional Interstitialcy |
| `cl.ac` `NEW` | `float` | — | TED clustering (diffuse/active.c boron_clusters, species BCL): immobile inactive B above cl.fac x n_i under I supersaturation |
| `cl.fac` `NEW` | `float` | — | cluster threshold C_enh / n_i (Cowern 1990: ~1) |
| `cl.n` `NEW` | `float` | — | interstitials bound per clustered B atom |
| `cl.mmax` `NEW` | `float` | — | Float parameter `cl.mmax`. |
| `cl.sh` `NEW` | `float` | — | supersaturation I/I* at which the clusters are half filled (Mannino 2000: ~1e4) |
| `cl.kex` `NEW` | `float` | — | exchange rate of the cluster interstitial content, 1/s (0 = local equilibrium) |
| `act.tau.0` `NEW` | `float` | — | activation time constant prefactor, s (0 = instant) |
| `act.tau.E` `NEW` | `float` | — | activation energy of the time constant, eV |
| `act.thresh` `NEW` | `float` | — | concentration activated at once, cm-3 |
| `spe.max` `NEW` | `float` | — | active concentration left by solid-phase epitaxial regrowth of amorphous silicon (diffuse/sper.c) |
| `act.poly` `NEW` | `float` | — | active limit in poly, cm-3 |
| `trap.max` `NEW` | `float` | — | interface trap sites for boron, cm-2 (0 = off) |
| `trap.ch.0` `NEW` | `float` | — | half-filling boron concentration prefactor, cm-3 |
| `trap.ch.E` `NEW` | `float` | — | half-filling concentration activation energy, eV |
| `trap.k` `NEW` | `float` | — | trapping relaxation rate, 1/s (0 = local equilibrium) |
| `trap.h.0` `NEW` | `float` | — | trapping transport coefficient prefactor, cm/s |
| `trap.h.E` `NEW` | `float` | — | trapping transport coefficient activation, eV |
| `trap.r.0` `NEW` | `float` | — | detrap/trap ratio prefactor |
| `trap.r.E` `NEW` | `float` | — | detrap/trap ratio energy, eV, e/a = r.0 exp(+r.E/kT) |
| `trap.cmax.0` `NEW` | `float` | — | solid solubility / interface CMax prefactor, cm-3 |
| `trap.cmax.E` `NEW` | `float` | — | solid solubility / interface CMax activation, eV |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `boundary`

Set boundary conditions along exposed or reflective edges of the structure.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `xlo` | `string` | — | tag name |
| `xhi` | `string` | — | tag name |
| `ylo` | `string` | — | tag name |
| `yhi` | `string` | — | tag name |
| `type` | `switch` | `1` | type of boundary condition |
| `reflecting` _(in `type`)_ | `boolean` | `f` | Boolean option under `type`. |
| `exposed` _(in `type`)_ | `boolean` | `f` | Boolean option under `type`. |
| `backside` _(in `type`)_ | `boolean` | `f` | Boolean option under `type`. |
| `code` | `integer` | `-999` | Integer parameter `code`. |

## `carbon`

Configure carbon diffusion parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dip.0` | `float` | `0.0` | Pre-exponential constant for V+ cm2/sec |
| `Dip.E` | `float` | `0.0` | Activation energy for V+ diffusivity - eV |
| `Dipp.0` | `float` | `0.0` | Pre-exponential constant for V++ cm2/sec |
| `Dipp.E` | `float` | `0.0` | Activation energy for V++ diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `cesium`

Configure cesium diffusion parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `D.0` | `float` | `0.037` | Pre-exponential constant for Vo cm2/sec |
| `D.E` | `float` | `3.46` | Activation energy for Vo diffusivity - eV |
| `mobile` | `boolean` | `true` | Mobile species? |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `g.0` | `float` | `1.0` | Pre-exponential constant for detrapping cm/s |
| `g.E` | `float` | `0.0` | Activation energy for detrapping |

## `contour`

Draw iso-concentration or iso-value contour lines on a 2D plot.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `line.type` | `integer` | `1` | line type to draw in |
| `value` | `float` | — | value of isoconcentration line |
| `symb` | `integer` | — | symbol to put on line (0 == no symbol) |
| `print` | `boolean` | — | Boolean parameter `print`. |
| `label` | `boolean` | — | Boolean parameter `label`. |

## `cpulog`

this card is for the logging of cpu data

| Parameter | Type | Default | Description |
|---|---|---|---|
| `log` | `boolean` | `true` | cpu usage logging on/off |
| `cpufile` | `string` | — | file for cpu data |

## `deposit`

Deposit a conformal or planar material layer onto the top surface of the structure.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `material` | `switch` | `2` | material to be deposited |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `photoresist` _(in `material`)_ | `boolean` | — | Select photoresist material. |
| `aluminum` _(in `material`)_ | `boolean` | — | Select aluminum material. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `impurity` | `switch` | `1` | impurity type of doping in material, if any |
| `none` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `arsenic` _(in `impurity`)_ | `boolean` | — | Select arsenic impurity. |
| `antimony` _(in `impurity`)_ | `boolean` | — | Select antimony impurity. |
| `boron` _(in `impurity`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `impurity`)_ | `boolean` | — | Select gallium impurity. |
| `phosphorus` _(in `impurity`)_ | `boolean` | — | Select phosphorus impurity. |
| `beryllium` _(in `impurity`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `impurity`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `impurity`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `impurity`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `impurity`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `impurity`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `impurity`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `impurity`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `concentration` | `float` | `1.0e10` | concentration of doping |
| `thick` | `float` | `-999.0` | thickness of the new layer |
| `divisions` | `integer` | `1` | number of grid lines in this material |
| `space` | `float` | — | the minimum spacing between points on the new surface line |
| `square` | `boolean` | — | square up the sides?? |
| `temperature` | `float` | `0.0` | temperature of deposition |
| `pressure` | `float` | `0.0` | pressure of deposition |
| `time` | `float` | `0.0` | time of deposition |
| `file` | `string` | — | filename of string to deposit |

## `device`

Configure legacy device-solver options.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `init` | `boolean` | — | do an initial solution |
| `electron` | `boolean` | — | solve for electrons |
| `qfn` | `float` | — | fixed electron quasifermi level |
| `holes` | `boolean` | — | solve for holes |
| `qfp` | `float` | — | fixed hole quasifermi level |
| `width` | `float` | — | Float parameter `width`. |
| `movie` | `string` | — | String parameter `movie`. |

## `diffuse`

Perform thermal diffusion, oxidation, or continuous temperature-ramp annealing.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `temp` | `float` | — | degrees Kelvin |
| `time` | `float` | — | minutes |
| `ramp` | `boolean` | — | ramp variables (t.final / t.rate match TSUPREM-4/Athena; ramp/start/stop kept for compatibility) |
| `start` | `float` | — | start temperature (C) |
| `stop` | `float` | — | stop temperature (C) |
| `t.final` `NEW` | `float` | — | final temperature (C) |
| `t.rate` `NEW` | `float` | — | temperature ramp rate (C/min) |
| `max.dtemp` `NEW` | `float` | `5.0` | maximum temperature change per timestep during a ramp (C) |
| `ambient` | `switch` | `5` | Ambient gas type |
| `dryo2` _(in `ambient`)_ | `boolean` | `false` | Boolean option under `ambient`. |
| `weto2` _(in `ambient`)_ | `boolean` | `false` | Boolean option under `ambient`. |
| `nitrogen` _(in `ambient`)_ | `boolean` | `false` | Boolean option under `ambient`. |
| `ammonia` _(in `ambient`)_ | `boolean` | `false` | !not a capability, just looks good here |
| `argon` _(in `ambient`)_ | `boolean` | `false` | Boolean option under `ambient`. |
| `antimony` _(in `ambient`)_ | `boolean` | — | Select antimony impurity. |
| `arsenic` _(in `ambient`)_ | `boolean` | — | Select arsenic impurity. |
| `boron` _(in `ambient`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `ambient`)_ | `boolean` | — | Select gallium impurity. |
| `phosphorus` _(in `ambient`)_ | `boolean` | — | Select phosphorus impurity. |
| `beryllium` _(in `ambient`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `ambient`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `ambient`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `ambient`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `ambient`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `ambient`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `ambient`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `ambient`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `ambient`)_ | `boolean` | — | Boolean option under `ambient`. |
| `pressure` | `float` | `1.0` | partial pressure of active gas species (atm) or total pressure when gas flows are given |
| `f.n2` `NEW` | `float` | `0.0` | N2 carrier gas flow rate |
| `f.ar` `NEW` | `float` | `0.0` | Ar carrier gas flow rate |
| `f.o2` `NEW` | `float` | `0.0` | O2 gas flow rate |
| `f.h2` `NEW` | `float` | `0.0` | H2 gas flow rate (pyrogenic with O2) |
| `f.steam` `NEW` | `float` | `0.0` | H2O steam flow rate |
| `f.hcl` `NEW` | `float` | `0.0` | HCl gas flow rate |
| `solid.sol` | `boolean` | `false` | impurity concentration in the gas stream |
| `gas.conc` | `float` | `1e13` | gas concentration for predep |
| `continue` | `boolean` | — | value to specify the continuation of a previous diffusion |
| `gold.surf` | `float` | — | parameter for the initial gold surface concentration |
| `movie` | `string` | — | string to be executed at all time steps |

## `echo`

Print a message or evaluated expression to standard output.

_No parameters._

## `etch`

Remove material isotropically, directionally, by polygon, CMP, or all of a material.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `material` | `switch` | `3` | material to etch |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `photoresist` _(in `material`)_ | `boolean` | — | Select photoresist material. |
| `aluminum` _(in `material`)_ | `boolean` | — | Select aluminum material. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `spacing` | `float` | `-999.0` | Float parameter `spacing`. |
| `type_etch` | `switch` | `1` | type of etch input |
| `left` _(in `type_etch`)_ | `boolean` | — | etch left of the p1,p2 line |
| `right` _(in `type_etch`)_ | `boolean` | — | etch right of the p1,p2 line |
| `start` _(in `type_etch`)_ | `boolean` | — | first of a series of coordinates |
| `continue` _(in `type_etch`)_ | `boolean` | — | one of many of a series of coordinates |
| `done` _(in `type_etch`)_ | `boolean` | — | last of a series of coordinates |
| `dry` _(in `type_etch`)_ | `boolean` | — | straight down form the top |
| `isotropic` _(in `type_etch`)_ `NEW` | `boolean` | — | isotropic (wet) etch from the exposed surface |
| `cmp` _(in `type_etch`)_ `NEW` | `boolean` | — | planarize: remove every material above a plane |
| `physical` _(in `type_etch`)_ | `boolean` | — | not available: use dry or isotropic with thick |
| `r.silicon` _(in `type_etch.physical`)_ | `float` | `0.0` | etch rate for silicon |
| `r.oxide` _(in `type_etch.physical`)_ | `float` | `0.0` | etch rate for oxide |
| `r.oxynitride` _(in `type_etch.physical`)_ | `float` | `0.0` | etch rate for oxynitride |
| `r.nitride` _(in `type_etch.physical`)_ | `float` | `0.0` | etch rate for nitride |
| `r.poly` _(in `type_etch.physical`)_ | `float` | `0.0` | etch rate for polysilicon |
| `r.photoresist` _(in `type_etch.physical`)_ | `float` | `0.0` | etch rate for photoresist |
| `r.aluminum` _(in `type_etch.physical`)_ | `float` | `0.0` | etch rate for aluminum |
| `time` _(in `type_etch.physical`)_ | `float` | — | etch time |
| `all` _(in `type_etch`)_ | `boolean` | — | etch an entire material |
| `overpolish` `NEW` | `float` | `0.0` | CMP over-polish (um) |
| `selectivity` `NEW` | `float` | `0.0` | CMP selectivity polished:stop (0 = the stop is not polished) |
| `thick` | `float` | — | depth of a dry or isotropic etch |
| `x` | `float` | — | x value of a set of coords |
| `y` | `float` | — | y value of a set of coords |
| `p1.x` | `float` | `0` | x value in half a line |
| `p1.y` | `float` | `0` | y value in half a line |
| `p2.x` | `float` | `0` | x value in half a line |
| `p2.y` | `float` | `0` | y value in half a line |
| `file` | `string` | — | filename of string to etch |

## `generic`

this card allows definitions of the generic impurity constants when these change - make sure diffuse_init code changes as well as command

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dip.0` | `float` | `0.0` | Pre-exponential constant for V+ cm2/sec |
| `Dip.E` | `float` | `0.0` | Activation energy for V+ diffusivity - eV |
| `Dipp.0` | `float` | `0.0` | Pre-exponential constant for V++ cm2/sec |
| `Dipp.E` | `float` | `0.0` | Activation energy for V++ diffusivity - eV |
| `Dippp.0` | `float` | `0.0` | Pre-exponential constant for V+++ cm2/sec |
| `Dippp.E` | `float` | `0.0` | Activation energy for V+++ diffusivity - eV |
| `Dim.0` | `float` | `0.0` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `0.0` | Activation energy for V- diffusivity - eV |
| `Dimm.0` | `float` | `0.0` | Pre-exponential constant for V-- cm2/sec |
| `Dimm.E` | `float` | `0.0` | Activation energy for V-- diffusivity - eV |
| `Dimmm.0` | `float` | `0.0` | Pre-exponential constant for V--- cm2/sec |
| `Dimmm.E` | `float` | `0.0` | Activation energy for V--- diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `germanium`

Configure germanium diffusion parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dim.0` | `float` | `0.0` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `0.0` | Activation energy for V- diffusivity - eV |
| `Dimm.0` | `float` | `0.0` | Pre-exponential constant for V-- cm2/sec |
| `Dimm.E` | `float` | `0.0` | Activation energy for V-- diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `gold`

Configure gold diffusion and trap parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `K.0` | `float` | `0.037` | Pre-exponential constant for Vo cm2/sec |
| `K.E` | `float` | `3.46` | Activation energy for Vo diffusivity - eV |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |

## `implant`

Perform analytical (Gaussian, Pearson, dual-Pearson, tilted) ion implantation.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `dose` | `float` | — | per centimeter squared |
| `energy` | `float` | — | Kev |
| `impurity` | `switch` | `true` | identifiers for the different impurities |
| `silicon` _(in `impurity`)_ | `boolean` | — | Select silicon material. |
| `arsenic` _(in `impurity`)_ | `boolean` | — | Select arsenic impurity. |
| `phosphorus` _(in `impurity`)_ | `boolean` | — | Select phosphorus impurity. |
| `boron` _(in `impurity`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `impurity`)_ | `boolean` | — | Select gallium impurity. |
| `antimony` _(in `impurity`)_ | `boolean` | — | Select antimony impurity. |
| `bf2` _(in `impurity`)_ | `boolean` | — | Select BF2 molecular implant species. |
| `cesium` _(in `impurity`)_ | `boolean` | — | Select cesium impurity. |
| `beryllium` _(in `impurity`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `impurity`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `impurity`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `impurity`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `impurity`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `impurity`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `impurity`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `impurity`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `fluorine` _(in `impurity`)_ `NEW` | `boolean` | — | Boolean option under `impurity`. |
| `plus.n` `NEW` | `float` | — | excess interstitials per implanted ion (0: none) |
| `i311.thr` `NEW` | `float` | — | Float parameter `i311.thr`. |
| `damage` | `boolean` | `false` | Calculate damage profiles |
| `max.damage` | `float` | `1.0e22` | Maximum damage |
| `dam.factor` `NEW` | `float` | — | scale of the implant damage (default 1) |
| `model` | `switch` | `1` | distribution function |
| `gauss` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `pearson` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `dualpearson` _(in `model`)_ `NEW` | `boolean` | — | Boolean option under `model`. |
| `montecarlo` _(in `model`)_ `NEW` | `boolean` | — | Boolean option under `model`. |
| `n.ions` `NEW` | `integer` | `20000` | Monte Carlo number of simulated ions |
| `amorphous` `NEW` | `boolean` | `false` | montecarlo: treat silicon as amorphous (no channeling) |
| `mc.seed` `NEW` | `integer` | `1` | montecarlo: PRNG seed (deterministic across threads) |
| `mc.damage` `NEW` | `boolean` | `true` | montecarlo: dynamic damage accumulation and dechanneling |
| `mc.split` `NEW` | `boolean` | `true` | montecarlo: trajectory splitting in deep tails |
| `mc.temp` `NEW` | `float` | `300.0` | montecarlo: silicon temperature in Kelvin (thermal vibrations) |
| `ch.range` `NEW` | `float` | — | Projected range of component 2 in microns |
| `ch.std.dev` `NEW` | `float` | — | Standard deviation of component 2 |
| `ch.gamma` `NEW` | `float` | — | Float parameter `ch.gamma`. |
| `ch.kurtosis` `NEW` | `float` | — | Float parameter `ch.kurtosis`. |
| `ratio` `NEW` | `float` | — | Fraction of the dose in component 1 |
| `dechannel` `NEW` | `boolean` | `true` | dualpearson: layers above the silicon reduce channeling |
| `range` | `float` | — | Projected range in microns |
| `std.dev` | `float` | — | Standard Deviation |
| `gamma` | `float` | — | Float parameter `gamma`. |
| `kurtosis` | `float` | — | Float parameter `kurtosis`. |
| `angle` | `float` | `0.0` | Angle from vertical |
| `rotation` `NEW` | `float` | `0.0` | Wafer rotation, degrees |
| `mult.rot` `NEW` | `integer` | `1` | Number of symmetric wafer rotations |

## `initialize`

Initialize the simulation mesh, wafer orientation, and background doping (or read a structure file).

| Parameter | Type | Default | Description |
|---|---|---|---|
| `infile` | `string` | — | structure file for read |
| `conc` | `float` | — | background concentration |
| `impurity` | `switch` | `1` | background doping type |
| `arsenic` _(in `impurity`)_ | `boolean` | — | Select arsenic impurity. |
| `phosphorus` _(in `impurity`)_ | `boolean` | — | Select phosphorus impurity. |
| `boron` _(in `impurity`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `impurity`)_ | `boolean` | — | Select gallium impurity. |
| `antimony` _(in `impurity`)_ | `boolean` | — | Select antimony impurity. |
| `gold` _(in `impurity`)_ | `boolean` | — | Select gold impurity. |
| `beryllium` _(in `impurity`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `impurity`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `impurity`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `impurity`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `impurity`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `impurity`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `impurity`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `impurity`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `orient` | `integer` | `100` | Substrate crystal orientation, default 100 |
| `p.ori` | `integer` | `110` | Orientation of mask edges. Don't change this. |
| `line.data` | `boolean` | `f` | list locations of mesh lines? |
| `interval.r` | `float` | `1.5` | maximum interval ratio |
| `scale` | `float` | `1.0` | scale factor for incoming meshes |
| `flip.y` | `boolean` | `false` | invert the mesh |

## `interstitial`

Configure silicon self-interstitial diffusion, recombination, and {311} cluster kinetics.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `k311.0` `NEW` | `float` | — | {311} release rate, k311.0 exp(-k311.E / kT) (diffuse/Interst.c) |
| `k311.E` `NEW` | `float` | — | Float parameter `k311.E`. |
| `s311.0` `NEW` | `float` | — | reversible {311} clusters (Stolk 1997 Eq. 15): interstitial level pinned at S_e I*, S_e = s311.0 exp(s311.E/kT) |
| `s311.E` `NEW` | `float` | — | Float parameter `s311.E`. |
| `s311.rc` `NEW` | `float` | — | Float parameter `s311.rc`. |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `aluminum` _(in `material`)_ | `boolean` | — | Select aluminum material. |
| `photoresist` _(in `material`)_ | `boolean` | — | Select photoresist material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `D.0` | `float` | `1e-9` | cm2 / sec diffusion preexponential |
| `D.E` | `float` | `0.0` | eV - diffusion activation energy |
| `Kr.0` | `float` | `2.5e-17` | cm3 / sec preexponential for I-V recombination |
| `Kr.E` | `float` | `0.0` | eV - activation energy for I-V recombination |
| `Cstar.0` | `float` | `1e13` | cm-3 equilibrium concentration preexponential |
| `Cstar.E` | `float` | `0.0` | eV - activation of equilibrium concentration |
| `ktrap.0` | `float` | — | cm3 / sec preexponential for trap constant |
| `ktrap.E` | `float` | `0.0` | eV - activation energy for trap lifetime |
| `impurity` | `switch` | `1` | impurity type |
| `boron` _(in `impurity`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `impurity`)_ | `boolean` | — | Select gallium impurity. |
| `antimony` _(in `impurity`)_ | `boolean` | — | Select antimony impurity. |
| `arsenic` _(in `impurity`)_ | `boolean` | — | Select arsenic impurity. |
| `phosphorus` _(in `impurity`)_ | `boolean` | — | Select phosphorus impurity. |
| `beryllium` _(in `impurity`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `impurity`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `impurity`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `impurity`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `impurity`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `impurity`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `impurity`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `impurity`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `neu.0` | `float` | `1.0` | if an impurity is specified, these are the equilibrium coupling coefficients, if not they are the relative charge states concentrations |
| `neg.0` | `float` | `0.0` | Float parameter `neg.0`. |
| `dneg.0` | `float` | `0.0` | Float parameter `dneg.0`. |
| `tneg.0` | `float` | `0.0` | Float parameter `tneg.0`. |
| `pos.0` | `float` | `0.0` | Float parameter `pos.0`. |
| `dpos.0` | `float` | `0.0` | Float parameter `dpos.0`. |
| `tpos.0` | `float` | `0.0` | Float parameter `tpos.0`. |
| `neu.E` | `float` | `1.0` | activation energy |
| `neg.E` | `float` | `0.0` | Float parameter `neg.E`. |
| `dneg.E` | `float` | `0.0` | Float parameter `dneg.E`. |
| `tneg.E` | `float` | `0.0` | Float parameter `tneg.E`. |
| `pos.E` | `float` | `0.0` | Float parameter `pos.E`. |
| `dpos.E` | `float` | `0.0` | Float parameter `dpos.E`. |
| `tpos.E` | `float` | `0.0` | Float parameter `tpos.E`. |
| `mater` | `switch` | `2` | work on interface properties - neighbor material first |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `time.inj` | `boolean` | — | model choices for interface kinetics |
| `growth.inj` | `boolean` | — | Boolean parameter `growth.inj`. |
| `recomb` | `boolean` | — | Boolean parameter `recomb`. |
| `segregation` | `boolean` | — | Boolean parameter `segregation`. |
| `Ksurf.0` | `float` | `5.0e-6` | surface recombination velocity in cm/sec |
| `Ksurf.E` | `float` | `0.0` | surface recombination velocity activation |
| `Krat.0` | `float` | `0.0` | surface recombination velocity in cm/sec |
| `Krat.E` | `float` | `0.0` | surface recombination velocity activation |
| `Kpow.0` | `float` | `0.0` | power dependence of Ksurf on growth rate |
| `Kpow.E` | `float` | `0.0` | power dependence of Ksurf on growth rate |
| `vmole` | `float` | `5.0e22` | the atomic concentration of material being consumed |
| `theta.0` | `float` | `0.1` | fraction of atoms consumed injected preexponential |
| `theta.E` | `float` | `0.0` | fraction of atoms consumed injected activation |
| `Gpow.0` | `float` | `1.0` | power dependence of injection |
| `Gpow.E` | `float` | `0.0` | power dependence of injection |
| `A.0` | `float` | `1.0e10` | the preexponential injection constant |
| `A.E` | `float` | `0.0` | the activation injection constant |
| `t0.0` | `float` | `1.0` | preexponential time constant of injection |
| `t0.E` | `float` | `0.0` | activation time constant of injection |
| `Tpow.0` | `float` | `1.0` | preexponential power dependence |
| `Tpow.E` | `float` | `0.0` | activation power dependence |
| `rec.str` | `string` | — | formula for surface recombination |
| `inj.str` | `string` | — | formula for surface injection |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |

## `isilicon`

Configure implanted silicon damage/interstitial parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dim.0` | `float` | `0.0` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `0.0` | Activation energy for V- diffusivity - eV |
| `Dimm.0` | `float` | `0.0` | Pre-exponential constant for V-- cm2/sec |
| `Dimm.E` | `float` | `0.0` | Activation energy for V-- diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `line`

Define a 1D mesh grid line location and spacing along the X or Y axis.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `direction` | `switch` | `1` | Switch parameter `direction`. |
| `x.direction` _(in `direction`)_ | `boolean` | `f` | Boolean option under `direction`. |
| `y.direction` _(in `direction`)_ | `boolean` | `f` | Boolean option under `direction`. |
| `z.direction` _(in `direction`)_ | `boolean` | `f` | Boolean option under `direction`. |
| `location` | `float` | `0.0` | Float parameter `location`. |
| `spacing` | `float` | `-999.0` | Float parameter `spacing`. |
| `tag` | `string` | — | a name to call this line |

## `magnesium`

Configure magnesium diffusion and segregation parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dip.0` | `float` | `0.0` | Pre-exponential constant for V+ cm2/sec |
| `Dip.E` | `float` | `0.0` | Activation energy for V+ diffusivity - eV |
| `Dipp.0` | `float` | `0.0` | Pre-exponential constant for V++ cm2/sec |
| `Dipp.E` | `float` | `0.0` | Activation energy for V++ diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `man`

Display online help for a SUPREM-IV command from the help directory.

_No parameters._

## `material`

Set generic material properties.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `which` | `switch` | `1` | one & only one material must be specified |
| `silicon` _(in `which`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `which`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `which`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `which`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `which`)_ | `boolean` | — | Select polysilicon material. |
| `photoresist` _(in `which`)_ | `boolean` | — | Select photoresist material. |
| `aluminum` _(in `which`)_ | `boolean` | — | Select aluminum material. |
| `gaas` _(in `which`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `which`)_ `NEW` | `boolean` | — | Boolean option under `which`. |
| `tisi2` _(in `which`)_ `NEW` | `boolean` | — | Boolean option under `which`. |
| `molybdenum` _(in `which`)_ `NEW` | `boolean` | — | Boolean option under `which`. |
| `w2` | `switch` | `1` | if oxide, one of wet/dry should be specified for viscosity |
| `wet` _(in `w2`)_ | `boolean` | — | Boolean option under `w2`. |
| `dry` _(in `w2`)_ | `boolean` | — | Boolean option under `w2`. |
| `Ni.0` | `float` | `3.9e16` | Pre exponential of Ni |
| `Ni.E` | `float` | `0.605` | Activation Energy of Ni |
| `Ni.Pow` | `float` | `1.5` | Power of the temperature |
| `eps` | `float` | `13.1` | relative permittivity |
| `visc.0` | `float` | — | Viscosity prefactor g/(cm*s) |
| `visc.E` | `float` | — | Viscosity energy (electron volts) |
| `visc.x` | `float` | — | Artificial compressibility factor: 0-0.49999 |
| `Young.m` | `float` | — | Young's modulus(dynes/cm2) |
| `Poiss.r` | `float` | — | Poisson's ratio |
| `lcte` | `string` | — | linear coefficient of thermal expansion, /K |
| `intrin.sig` | `float` | — | intrinsic stress, dynes/cm2 |
| `amorph.thr` `NEW` | `float` | — | damage (surviving Kinchin-Pease vacancies) amorphizing silicon, cm-3 (0 = off) |
| `sper.v0` `NEW` | `float` | — | SPER velocity prefactor, cm/s |
| `sper.E` `NEW` | `float` | — | SPER activation energy, eV |
| `sper.lat` `NEW` | `float` | — | lateral / vertical SPER velocity ratio |
| `type` | `switch` | `1` | GaAs activation model parameters |
| `p.type` _(in `type`)_ | `boolean` | — | Boolean option under `type`. |
| `n.type` _(in `type`)_ | `boolean` | — | Boolean option under `type`. |
| `act.a` | `string` | — | GaAs activation model parameter a |
| `act.b` | `string` | — | GaAs activation model parameter b |

## `method`

Configure numerical discretization, solvers, oxidation/diffusion models, and mesh limits.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `impurity` | `switch` | `1` | which impurity does this apply to |
| `vacancies` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `interstitial` _(in `impurity`)_ | `boolean` | — | Select silicon self-interstitials. |
| `arsenic` _(in `impurity`)_ | `boolean` | — | Select arsenic impurity. |
| `phosphorus` _(in `impurity`)_ | `boolean` | — | Select phosphorus impurity. |
| `antimony` _(in `impurity`)_ | `boolean` | — | Select antimony impurity. |
| `boron` _(in `impurity`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `impurity`)_ | `boolean` | — | Select gallium impurity. |
| `oxidant` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `velocity` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `traps` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `gold` _(in `impurity`)_ | `boolean` | — | Select gold impurity. |
| `psi` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `cesium` _(in `impurity`)_ | `boolean` | — | Select cesium impurity. |
| `electron` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `holes` _(in `impurity`)_ | `boolean` | — | Select hole carrier concentration. |
| `circuit` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `beryllium` _(in `impurity`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `impurity`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `impurity`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `impurity`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `impurity`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `impurity`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `impurity`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `impurity`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `min.fill` | `boolean` | `true` | minimum degree reorder |
| `min.freq` | `float` | `1.25` | relative increase in l length before redoing |
| `blkmeth` | `switch` | `1` | iteration method for the entire system |
| `gauss` _(in `blkmeth`)_ | `boolean` | — | Boolean option under `blkmeth`. |
| `cg` _(in `blkmeth`)_ | `boolean` | — | Boolean option under `blkmeth`. |
| `back` | `integer` | `1` | number of back vectors |
| `init.time` | `float` | `0.1` | seconds |
| `factor` | `switch` | `1` | how often should we compute the LU decomposition |
| `time` _(in `factor`)_ | `boolean` | — | when the time step dictates it |
| `err` _(in `factor`)_ | `boolean` | — | when the error reduction indicates |
| `newton` _(in `factor`)_ | `boolean` | — | every newton iteration |
| `precondition` | `switch` | `1` | what is the preconditioner? |
| `diag` _(in `precondition`)_ | `boolean` | — | diagonal blocks |
| `knot` _(in `precondition`)_ | `boolean` | — | knot blocks - not available |
| `full.fac` _(in `precondition`)_ | `boolean` | — | full LU decomposition of everything |
| `trbdf` | `boolean` | — | how do we integrate diffusion |
| `formula` | `string` | — | a formula giving dt as f(t) |
| `defectm` | `switch` | `1` | how to handle defects |
| `fermi` _(in `defectm`)_ | `boolean` | — | defects are a function of fermi level only |
| `two.dim` _(in `defectm`)_ | `boolean` | — | full 2D numerical solution |
| `steady` _(in `defectm`)_ | `boolean` | — | full 2d steady state solution |
| `full.cpl` _(in `defectm`)_ | `boolean` | — | full 2d with completer defect dopant pairing |
| `oxidem` | `switch` | `1` | Switch parameter `oxidem`. |
| `erfc` _(in `oxidem`)_ | `boolean` | — | use the analytic oxide model |
| `erf1` _(in `oxidem`)_ | `boolean` | — | or one of the others... |
| `erf2` _(in `oxidem`)_ | `boolean` | — | Boolean option under `oxidem`. |
| `erfg` _(in `oxidem`)_ | `boolean` | — | Boolean option under `oxidem`. |
| `vertical` _(in `oxidem`)_ | `boolean` | — | compute the oxidant concentration and assume vertical growth |
| `compress` _(in `oxidem`)_ | `boolean` | — | assume the oxide is compressible |
| `viscous` _(in `oxidem`)_ | `boolean` | — | assume the oxide is viscous |
| `grid.oxide` | `float` | `0.1` | oxide spacing to use in the field region, in microns |
| `redo.oxide` | `float` | `10` | percent change concentration before redoing flow |
| `oxide.gdt` | `float` | `0.25` | maximum time step relative to grid change |
| `oxide.rel` | `float` | `1.0e-6` | relative error bound for velocities |
| `oxide.early` | `float` | `0.5` | earliest node can be removed |
| `oxide.late` | `float` | `0.9` | latest node can be removed |
| `ox.obfix` | `float` | `2` | cos-squared of worst angle before hacking |
| `gloop.imax` | `float` | `170` | worst intrusion angle, degrees |
| `gloop.emin` | `float` | `130` | tolerable extrusion angle, degrees |
| `gloop.emax` | `float` | `170` | worst extrusion angle, degrees |
| `grid.grain` | `float` | `0.1` | oxide spacing to use in the field region, in microns |
| `grain.gdt` | `float` | `0.25` | maximum time step relative to grid change |
| `verbose` | `boolean` | `true` | a parameter to control how much gets printed |
| `rel.error` | `float` | `1.0e-3` | relative error bound |
| `abs.error` | `float` | `1.0e10` | absolute error bound |
| `skip.sil` | `boolean` | `t` | skip silicon in stress computation? |
| `blk.itlim` | `integer` | `10` | Max iterations on blocks |
| `max.points` `NEW` | `integer` | — | maximum mesh points budget (0: unlimited) |
| `max.nodes` `NEW` | `integer` | — | alias for max.points (0: unlimited) |
| `keep.grid` `NEW` | `boolean` | — | keep the line grid: no automatic regrid (max.points still applies) |

## `mode`

Select 1D or 2D simulation mode.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `operation` | `switch` | `2` | One/Two Dimensional Mode |
| `one.dim` _(in `operation`)_ | `boolean` | — | Boolean option under `operation`. |
| `two.dim` _(in `operation`)_ | `boolean` | — | Boolean option under `operation`. |
| `three.dim` _(in `operation`)_ | `boolean` | — | Boolean option under `operation`. |

## `option`

Control interactive echoing, verbosity, and runtime diagnostic flags.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `terminal` | `string` | — | terminal type |
| `plot.file` | `string` | — | where output is to go if not the terminal |
| `file.save` | `string` | — | file to copy plot to |
| `stop.save` | `boolean` | — | quit saving and close save file |
| `on.save` | `boolean` | — | restart saving after a pause |
| `off.save` | `boolean` | — | turn off saving for a while |
| `verbose` | `switch` | `2` | the amount of output |
| `quiet` _(in `verbose`)_ | `boolean` | — | Boolean option under `verbose`. |
| `normal` _(in `verbose`)_ | `boolean` | — | Boolean option under `verbose`. |
| `chat` _(in `verbose`)_ | `boolean` | — | Boolean option under `verbose`. |
| `barf` _(in `verbose`)_ | `boolean` | — | Boolean option under `verbose`. |

## `oxide`

Set silicon dioxide growth, viscosity, and stress parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `orient` | `integer` | `100` | relevant orientation for the coefficient specified (111/110/100) |
| `dry` | `boolean` | `false` | whether the coefficient mentioned is for dry or wet oxidation. |
| `wet` | `boolean` | `false` | Boolean parameter `wet`. |
| `material` | `switch` | `2` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `1` | second material switch for segregation/surface coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `l.break` | `float` | — | B/A breakpoint - degrees Celsius |
| `lin.l.0` | `float` | — | B/A prefactor at low T - microns/minute |
| `lin.l.e` | `float` | — | B/A energy    at low T - eV |
| `lin.h.0` | `float` | — | B/A prefactor at highT - microns/minute |
| `lin.h.e` | `float` | — | B/A energy    at highT - eV |
| `p.break` | `float` | — | B   breakpoint - degrees Celsius |
| `par.l.0` | `float` | — | B   prefactor at low T - microns/minute |
| `par.l.e` | `float` | — | B   energy    at low T - eV |
| `par.h.0` | `float` | — | B   prefactor at highT - microns/minute |
| `par.h.e` | `float` | — | B   energy    at highT - eV |
| `thinox.0` | `float` | — | thin oxide coeff prefactor - microns/minute |
| `thinox.e` | `float` | — | thin oxide coeff energy    - eV |
| `thinox.l` | `float` | — | thin oxide coeff decay length - microns |
| `l.pdep` | `float` | — | pressure power law dependence of B/A |
| `p.pdep` | `float` | — | pressure power law dependence of B |
| `hcl.pc` | `float` | — | % of hcl in the ambient |
| `hclT` | `string` | — | list of columns (temperatures) in hcl model |
| `hclP` | `string` | — | list of rows    (hcl %'s) in hcl model |
| `hcl.par` | `string` | — | row major array of parabolic dependences |
| `hcl.lin` | `string` | — | row major array of linear dependences |
| `baf.dep` | `boolean` | — | B/A dependent on Fermi level? |
| `baf.ebk` | `float` | — | B/A(Ef): dimensionless ratio of d(Eg/dT / k) |
| `baf.pe` | `float` | — | B/A(Ef):        positive vacancy activation energy(Ev) |
| `baf.ppe` | `float` | — | B/A(Ef): double positive vacancy activation energy(Ev) |
| `baf.ne` | `float` | — | B/A(Ef):        negative vacancy activation energy(Ev) |
| `baf.nne` | `float` | — | B/A(Ef): double negative vacancy activation energy(Ev) |
| `baf.k0` | `float` | — | B/A(Ef): enhancement ratio prefactor |
| `baf.ke` | `float` | — | B/A(Ef): enhancement ratio activation energy(Ev) |
| `alpha` | `float` | — | ratio of atomic volume in material 1 to material 2 |
| `henry.coef` | `float` | — | solubility of oxidant in oxide (/cm3/atm) |
| `theta` | `float` | — | conc of O atoms incorporated in material (/cm3) |
| `diff.0` | `float` | — | Oxidant diffusivity prefactor (cm2/s) |
| `diff.e` | `float` | — | Oxidant diffusivity activation energy (eV) |
| `seg.0` | `float` | — | segregation prefactor (cm2/s) |
| `seg.E` | `float` | — | segregation energy (eV) |
| `trn.0` | `float` | — | interface transfer prefactor (cm2/s) |
| `trn.E` | `float` | — | interface transfer energy (eV) |
| `stress.dep` | `boolean` | `false` | Stress dependent coefficients? |
| `ori.dep` | `boolean` | `true` | Use local orientation? |
| `ori.fac` | `float` | `1.0` | B/A relative to 111 |
| `Vc` | `float` | — | Volume coefficient of viscosity reduction (cubic angstroms) |
| `Vr` | `float` | — | Volume coefficient of B/A reduction (cubic angstroms) |
| `Vd` | `float` | — | Volume coefficient of B   reduction (cubic angstroms) |
| `Dlim` | `float` | — | Maximum D increase, default 1 |
| `Vt` | `float` | — | Volume coefficient of B/A reduction (cubic angstroms) |
| `gamma` | `float` | — | surface tension coefficient |
| `initial` | `float` | `0.002` | initial oxide thickness (not 0!) - mu |
| `spread` | `float` | `1.0` | ratio of lateral to vertical spread |
| `mask.edge` | `float` | `-200` | oxide is to the right of mask.edge - mu |
| `nit.thick` | `float` | — | nitride thickness - mu |
| `erf.q` | `float` | — | q parameter for erf2 model - mu |
| `erf.delta` | `float` | — | delta paramter for erf2 model - mu |
| `erf.lbb` | `string` | — | Lbb model |
| `erf.h` | `string` | — | erf.h model |

## `pause`

it's nice to have one of these around

_No parameters._

## `phosphorus`

Configure phosphorus diffusivity, clustering, segregation, activation kinetics, poly limits, and interface trapping.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `3.85` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `3.66` | Activation energy for Vo diffusivity - eV |
| `Dim.0` | `float` | `4.44` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `4.00` | Activation energy for V- diffusivity - eV |
| `Dimm.0` | `float` | `4.44` | Pre-exponential constant for V- cm2/sec |
| `Dimm.E` | `float` | `4.00` | Activation energy for V- diffusivity - eV |
| `Dvx.0` | `float` | `3.85` | Pre-exponential constant for Vo cm2/sec |
| `Dvx.E` | `float` | `3.66` | Activation energy for Vo diffusivity - eV |
| `Dvm.0` | `float` | `4.44` | Pre-exponential constant for V- cm2/sec |
| `Dvm.E` | `float` | `4.00` | Activation energy for V- diffusivity - eV |
| `Dvmm.0` | `float` | `4.44` | Pre-exponential constant for V- cm2/sec |
| `Dvmm.E` | `float` | `4.00` | Activation energy for V- diffusivity - eV |
| `act.tau.0` `NEW` | `float` | — | activation time constant prefactor, s (0 = instant) |
| `act.tau.E` `NEW` | `float` | — | activation energy of the time constant, eV |
| `act.thresh` `NEW` | `float` | — | concentration activated at once, cm-3 |
| `spe.max` `NEW` | `float` | — | active concentration left by solid-phase epitaxial regrowth of amorphous silicon (diffuse/sper.c) |
| `trap.max` `NEW` | `float` | — | interface trap sites for phosphorus, cm-2 (0 = off) |
| `trap.ch.0` `NEW` | `float` | — | half-filling phosphorus concentration prefactor, cm-3 |
| `trap.ch.E` `NEW` | `float` | — | half-filling concentration activation energy, eV |
| `trap.k` `NEW` | `float` | — | trapping relaxation rate, 1/s (0 = local equilibrium) |
| `trap.h.0` `NEW` | `float` | — | trapping transport coefficient prefactor, cm/s (Oh & Ward P: 0.715) |
| `trap.h.E` `NEW` | `float` | — | trapping transport coefficient activation, eV (P: 1.75) |
| `trap.r.0` `NEW` | `float` | — | detrap/trap ratio prefactor (P: 4e-3) |
| `trap.r.E` `NEW` | `float` | — | detrap/trap ratio energy, eV, e/a = r.0 exp(+r.E/kT) (P: 0.37) |
| `trap.cmax.0` `NEW` | `float` | — | solid solubility prefactor, cm-3 |
| `trap.cmax.E` `NEW` | `float` | — | solid solubility activation, eV |
| `act.poly` `NEW` | `float` | — | active limit in poly, cm-3 |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `plot.1d`

Plot a 1D cross-section of the selected quantity.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `boundary` | `boolean` | — | draw material boundaries that are crossed |
| `clear` | `boolean` | `true` | clear the plot |
| `axis` | `boolean` | `true` | draw axes |
| `symb` | `integer` | — | place symbols on the data line |
| `line.type` | `integer` | `1` | color for the plot |
| `direction` | `switch` | `true` | specify the value at which to plot a cross section |
| `x.value` _(in `direction`)_ | `float` | — | draw a vertical line at this x |
| `y.value` _(in `direction`)_ | `float` | — | draw a horizontal line at this y |
| `x.min` | `float` | — | minimum value on the horizontal plot axis |
| `x.max` | `float` | — | maximum value on the horizontal plot axis |
| `y.min` | `float` | — | minimum value on the vertical plot axis |
| `y.max` | `float` | — | minimum value on the vertical plot axis |
| `mat1` | `switch` | `1` | use mat1 /mat2 |
| `notselected` _(in `mat1`)_ | `boolean` | — | Boolean option under `mat1`. |
| `reflect` _(in `mat1`)_ | `boolean` | — | Boolean option under `mat1`. |
| `backside` _(in `mat1`)_ | `boolean` | — | Boolean option under `mat1`. |
| `exposed` _(in `mat1`)_ | `boolean` | — | Boolean option under `mat1`. |
| `gas` _(in `mat1`)_ | `boolean` | — | Select gas/ambient region. |
| `oxide` _(in `mat1`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `nitride` _(in `mat1`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `silicon` _(in `mat1`)_ | `boolean` | — | Select silicon material. |
| `poly` _(in `mat1`)_ | `boolean` | — | Select polysilicon material. |
| `oxynitride` _(in `mat1`)_ | `boolean` | — | Select oxynitride material. |
| `aluminum` _(in `mat1`)_ | `boolean` | — | Select aluminum material. |
| `photoresist` _(in `mat1`)_ | `boolean` | — | Select photoresist material. |
| `gaas` _(in `mat1`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `mat1`)_ `NEW` | `boolean` | — | Boolean option under `mat1`. |
| `tisi2` _(in `mat1`)_ `NEW` | `boolean` | — | Boolean option under `mat1`. |
| `molybdenum` _(in `mat1`)_ `NEW` | `boolean` | — | Boolean option under `mat1`. |
| `mat2` | `switch` | `1` | use mat1 /mat2 |
| `/notselected` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/reflect` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/backside` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/exposed` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/gas` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/oxide` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/nitride` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/silicon` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/poly` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/oxynitride` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/aluminum` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/photoresist` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/gaas` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/titanium` _(in `mat2`)_ `NEW` | `boolean` | — | Boolean option under `mat2`. |
| `/tisi2` _(in `mat2`)_ `NEW` | `boolean` | — | Boolean option under `mat2`. |
| `/molybdenum` _(in `mat2`)_ `NEW` | `boolean` | — | Boolean option under `mat2`. |
| `/code` | `integer` | — | boundaries that are none of the above |
| `arclength` | `boolean` | `f` | use arclength for interface x coordinate |

## `plot.2d`

Plot a 2D mesh, boundary, or contour visualization.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `x.min` | `float` | `-1000.0` | minimum x value for plots |
| `x.max` | `float` | `1000.0` | maximum x value for plots |
| `y.min` | `float` | `-1000.0` | minimum y value for plots |
| `y.max` | `float` | `1000.0` | maximum y value for plots |
| `newwin` | `switch` | `1` | how? |
| `normal` _(in `newwin`)_ | `boolean` | — | Boolean option under `newwin`. |
| `zoom.in` _(in `newwin`)_ | `boolean` | — | Boolean option under `newwin`. |
| `zoom.out` _(in `newwin`)_ | `boolean` | — | Boolean option under `newwin`. |
| `pan` _(in `newwin`)_ | `boolean` | — | Boolean option under `newwin`. |
| `line.grid` | `integer` | `1` | line type for grid lines |
| `line.bound` | `integer` | `2` | line type for boundary lines |
| `vornoi` | `boolean` | `false` | plot vornoi triangles |
| `diamonds` | `boolean` | `false` | plot diamonds |
| `stress` | `boolean` | `false` | Boolean parameter `stress`. |
| `flow` | `boolean` | `false` | Boolean parameter `flow`. |
| `vmax` | `float` | `0` | Float parameter `vmax`. |
| `vleng` | `float` | `0` | Float parameter `vleng`. |
| `boundary` | `boolean` | — | material boundary |
| `grid` | `boolean` | — | draw the grid |
| `clear` | `boolean` | `true` | clear the screen |
| `axis` | `boolean` | `true` | draw an axis |
| `fill` | `boolean` | `false` | fill the screen with plot |

## `print.1d`

Print tabulated 1D cross-section values of the selected quantity.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `direction` | `switch` | `true` | specify the value at which to plot a cross section |
| `x.value` _(in `direction`)_ | `float` | — | draw a vertical line at this x |
| `y.value` _(in `direction`)_ | `float` | — | draw a horizontal line at this y |
| `layers` | `boolean` | — | integrate data and compile region thicknesses |
| `x.min` | `float` | — | minimum value on the horizontal plot axis |
| `x.max` | `float` | — | minimum value on the horizontal plot axis |
| `mat1` | `switch` | `1` | use mat1 /mat2 |
| `reflect` _(in `mat1`)_ | `boolean` | — | Boolean option under `mat1`. |
| `backside` _(in `mat1`)_ | `boolean` | — | Boolean option under `mat1`. |
| `exposed` _(in `mat1`)_ | `boolean` | — | Boolean option under `mat1`. |
| `oxide` _(in `mat1`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `nitride` _(in `mat1`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `silicon` _(in `mat1`)_ | `boolean` | — | Select silicon material. |
| `poly` _(in `mat1`)_ | `boolean` | — | Select polysilicon material. |
| `oxynitride` _(in `mat1`)_ | `boolean` | — | Select oxynitride material. |
| `aluminum` _(in `mat1`)_ | `boolean` | — | Select aluminum material. |
| `photoresist` _(in `mat1`)_ | `boolean` | — | Select photoresist material. |
| `mat2` | `switch` | `1` | use mat1 /mat2 |
| `/reflect` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/backside` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/exposed` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/oxide` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/nitride` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/silicon` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/poly` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/oxynitride` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/aluminum` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `/photoresist` _(in `mat2`)_ | `boolean` | — | Boolean option under `mat2`. |
| `format` | `string` | — | format for data values, default %-16e |
| `arclength` | `boolean` | `f` | use arclength for interface x coordinate |

## `printf`

card for output of comments

_No parameters._

## `profile`

Read an external 1D doping profile file into the structure.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `impurity` | `switch` | `1` | background doping type |
| `arsenic` _(in `impurity`)_ | `boolean` | — | Select arsenic impurity. |
| `phosphorus` _(in `impurity`)_ | `boolean` | — | Select phosphorus impurity. |
| `boron` _(in `impurity`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `impurity`)_ | `boolean` | — | Select gallium impurity. |
| `antimony` _(in `impurity`)_ | `boolean` | — | Select antimony impurity. |
| `interstitial` _(in `impurity`)_ | `boolean` | — | Select silicon self-interstitials. |
| `i311` _(in `impurity`)_ `NEW` | `boolean` | — | Boolean option under `impurity`. |
| `vacancy` _(in `impurity`)_ | `boolean` | — | Select silicon vacancies. |
| `beryllium` _(in `impurity`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `impurity`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `impurity`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `impurity`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `impurity`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `impurity`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `impurity`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `impurity`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `infile` | `string` | — | Input filename. |
| `offset` | `float` | — | the amount of displacement added to the data |

## `region`

Define a rectangular material region bounded by tagged mesh lines.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `xlo` | `string` | — | tag name |
| `xhi` | `string` | — | tag name |
| `ylo` | `string` | — | tag name |
| `yhi` | `string` | — | tag name |
| `mater` | `switch` | `1` | region material type |
| `silicon` _(in `mater`)_ | `boolean` | `f` | Select silicon material. |
| `oxide` _(in `mater`)_ | `boolean` | `f` | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `mater`)_ | `boolean` | `f` | Select oxynitride material. |
| `nitride` _(in `mater`)_ | `boolean` | `f` | Select silicon nitride (Si3N4) material. |
| `poly` _(in `mater`)_ | `boolean` | `f` | Select polysilicon material. |
| `photoresist` _(in `mater`)_ | `boolean` | `f` | Select photoresist material. |
| `aluminum` _(in `mater`)_ | `boolean` | `f` | Select aluminum material. |
| `gaas` _(in `mater`)_ | `boolean` | `f` | Select gallium arsenide material. |
| `titanium` _(in `mater`)_ `NEW` | `boolean` | `f` | Boolean option under `mater`. |
| `tisi2` _(in `mater`)_ `NEW` | `boolean` | `f` | Boolean option under `mater`. |
| `molybdenum` _(in `mater`)_ `NEW` | `boolean` | `f` | Boolean option under `mater`. |

## `regrid`

`NEW` in Open TCAD.

Adaptively refine or coarsen the mesh using solution gradients or geometry-core remeshing.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `hmax` `NEW` | `float` | `0.5` | largest element size (um) |
| `scale` `NEW` | `float` | `1.0` | multiplies the current element sizes |
| `decades` `NEW` | `float` | `0.25` | max dopant change per element (log10) |
| `coarsen` `NEW` | `float` | `0.0` | max growth factor in flat silicon (0: off) |
| `hgrad` `NEW` | `float` | `1.3` | max size ratio of neighbouring elements |
| `hmin` `NEW` | `float` | `0.0` | smallest size the dopant refinement may reach (um, 0: the local finest) |
| `device` `NEW` | `boolean` | — | device mesh: keep the geometry, add a structured silicon layer under thin gate dielectrics |
| `surf.first` `NEW` | `float` | `0.001` | device: depth of the first silicon row under the gate dielectric (um) |
| `surf.depth` `NEW` | `float` | `0.025` | device: depth of the structured silicon layer (um) |
| `dpsi` `NEW` | `float` | `0.0` | device: refine junctions to this equilibrium-potential step per element (V, 0: off) |

## `remesh`

`NEW` in Open TCAD.

Rebuild or adapt the 2D mesh through the geometry core.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `material` `NEW` | `switch` | `1` | material regions to remesh |
| `silicon` _(in `material`)_ `NEW` | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ `NEW` | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `all` _(in `material`)_ `NEW` | `boolean` | — | Apply operation to the entire region/material. |

## `select`

Select an expression or doping/solution quantity for plotting, printing, or extraction.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `z` | `string` | — | vector expression |
| `title` | `string` | — | plot title |
| `label` | `string` | — | z axis label |
| `temp` | `float` | — | degrees Kelvin |

## `selenium`

Configure selenium diffusion and segregation parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dim.0` | `float` | `0.0` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `0.0` | Activation energy for V- diffusivity - eV |
| `Dimm.0` | `float` | `0.0` | Pre-exponential constant for V-- cm2/sec |
| `Dimm.E` | `float` | `0.0` | Activation energy for V-- diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `stress`

SUPREM-IV `stress` command.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `temp1` | `float` | — | Degrees Celsius |
| `temp2` | `float` | — | Degrees Celsius |
| `nel` | `integer` | — | nodes/element (6 or 7) |
| `ubc3` | `string` | — | String parameter `ubc3`. |
| `ubc4` | `string` | — | String parameter `ubc4`. |
| `ubc5` | `string` | — | String parameter `ubc5`. |
| `ubc6` | `string` | — | String parameter `ubc6`. |
| `ubc7` | `string` | — | String parameter `ubc7`. |
| `ubc8` | `string` | — | String parameter `ubc8`. |
| `ubc9` | `string` | — | String parameter `ubc9`. |
| `vbc3` | `string` | — | String parameter `vbc3`. |
| `vbc4` | `string` | — | String parameter `vbc4`. |
| `vbc5` | `string` | — | String parameter `vbc5`. |
| `vbc6` | `string` | — | String parameter `vbc6`. |
| `vbc7` | `string` | — | String parameter `vbc7`. |
| `vbc8` | `string` | — | String parameter `vbc8`. |
| `vbc9` | `string` | — | String parameter `vbc9`. |

## `structure`

Write or read a SUPREM-IV structure file (.str) or export mesh/doping data.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `infile` | `string` | — | filename of old mesh |
| `outfile` | `string` | — | filename for storage |
| `pisces` | `string` | — | filename for pisces output |
| `show` | `boolean` | `f` | plot the electrodes |
| `backside.y` | `float` | `0.0` | y-location of backside contact |
| `scale` | `float` | `1.0` | scale factor for incoming iggi meshes |
| `flip.y` | `boolean` | `false` | invert the mesh |
| `mirror` | `boolean` | `f` | reflect the grid about an edge |
| `rlswitch` _(in `mirror`)_ | `switch` | `1` | one at a time please |
| `right` _(in `mirror.rlswitch`)_ | `boolean` | — | Boolean option under `mirror.rlswitch`. |
| `left` _(in `mirror.rlswitch`)_ | `boolean` | — | Boolean option under `mirror.rlswitch`. |
| `tbswitch` _(in `mirror`)_ | `switch` | `1` | one at a time please |
| `top` _(in `mirror.tbswitch`)_ | `boolean` | — | Boolean option under `mirror.tbswitch`. |
| `bottom` _(in `mirror.tbswitch`)_ | `boolean` | — | Boolean option under `mirror.tbswitch`. |
| `mat` | `switch` | `1` | one at a time, please |
| `reflect` _(in `mat`)_ | `boolean` | — | Boolean option under `mat`. |
| `backside` _(in `mat`)_ | `boolean` | — | Boolean option under `mat`. |
| `exposed` _(in `mat`)_ | `boolean` | — | Boolean option under `mat`. |
| `oxide` _(in `mat`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `nitride` _(in `mat`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `silicon` _(in `mat`)_ | `boolean` | — | Select silicon material. |
| `poly` _(in `mat`)_ | `boolean` | — | Select polysilicon material. |
| `oxynitride` _(in `mat`)_ | `boolean` | — | Select oxynitride material. |
| `aluminum` _(in `mat`)_ | `boolean` | — | Select aluminum material. |
| `photoresist` _(in `mat`)_ | `boolean` | — | Select photoresist material. |
| `imagetool` | `string` | — | filename for Imagetool output |
| `x.min` | `float` | `-10000.0` | minimum x value for plots |
| `x.max` | `float` | `10000.0` | maximum x value for plots |
| `y.min` | `float` | `-10000.0` | minimum y value for plots |
| `y.max` | `float` | `10000.0` | maximum y value for plots |
| `z.min` | `float` | `-10000.0` | minimum z value for plotx |
| `z.max` | `float` | `10000.0` | maximum z value for plots |
| `mac` | `boolean` | `f` | output for a Macintosh-II |
| `clear` | `boolean` | `f` | clear counter |
| `count` | `boolean` | `f` | increment counter |
| `simpl` | `string` | — | filename for SIMPL-2 output |
| `header` | `string` | — | header file for SIMPL-2 |

## `tin`

Configure tin diffusion parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dim.0` | `float` | `0.0` | Pre-exponential constant for V- cm2/sec |
| `Dim.E` | `float` | `0.0` | Activation energy for V- diffusivity - eV |
| `Dimm.0` | `float` | `0.0` | Pre-exponential constant for V-- cm2/sec |
| `Dimm.E` | `float` | `0.0` | Activation energy for V-- diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |

## `trap`

Configure point-defect trap parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `aluminum` _(in `material`)_ | `boolean` | — | Select aluminum material. |
| `photoresist` _(in `material`)_ | `boolean` | — | Select photoresist material. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `enable` | `boolean` | — | Boolean parameter `enable`. |
| `total` | `float` | — | total trap concentration |
| `frac.0` | `float` | — | fraction at equilibrium filled |
| `frac.E` | `float` | — | fraction at equilibrium filled |

## `vacancy`

Configure silicon vacancy diffusion, equilibrium concentration, and recombination parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `aluminum` _(in `material`)_ | `boolean` | — | Select aluminum material. |
| `photoresist` _(in `material`)_ | `boolean` | — | Select photoresist material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `D.0` | `float` | `1e-9` | cm2 / sec diffusion preexponential |
| `D.E` | `float` | `0.0` | eV - diffusion activation energy |
| `Kr.0` | `float` | `2.5e-17` | cm3 / sec preexponential for I-V recombination |
| `Kr.E` | `float` | `0.0` | eV - activation energy for I-V recombination |
| `Cstar.0` | `float` | `1e13` | cm-3 equilibrium concentration preexponential |
| `Cstar.E` | `float` | `0.0` | eV - activation of equilibrium concentration |
| `ktrap.0` | `float` | — | cm3 / sec preexponential for trap constant |
| `ktrap.E` | `float` | `0.0` | eV - activation energy for trap lifetime |
| `impurity` | `switch` | `1` | material type |
| `boron` _(in `impurity`)_ | `boolean` | — | Select boron impurity. |
| `gallium` _(in `impurity`)_ | `boolean` | — | Select gallium impurity. |
| `antimony` _(in `impurity`)_ | `boolean` | — | Select antimony impurity. |
| `arsenic` _(in `impurity`)_ | `boolean` | — | Select arsenic impurity. |
| `phosphorus` _(in `impurity`)_ | `boolean` | — | Select phosphorus impurity. |
| `beryllium` _(in `impurity`)_ | `boolean` | — | Select beryllium impurity. |
| `magnesium` _(in `impurity`)_ | `boolean` | — | Select magnesium impurity. |
| `selenium` _(in `impurity`)_ | `boolean` | — | Select selenium impurity. |
| `isilicon` _(in `impurity`)_ | `boolean` | — | Select silicon self-implant species. |
| `tin` _(in `impurity`)_ | `boolean` | — | Select tin impurity. |
| `germanium` _(in `impurity`)_ | `boolean` | — | Select germanium impurity. |
| `zinc` _(in `impurity`)_ | `boolean` | — | Select zinc impurity. |
| `carbon` _(in `impurity`)_ | `boolean` | — | Select carbon impurity. |
| `generic` _(in `impurity`)_ | `boolean` | — | Boolean option under `impurity`. |
| `neu.0` | `float` | `1.0` | if an impurity is specified, these are the equilibrium coupling coefficients, if not they are the relative charge states concentrations |
| `neg.0` | `float` | `0.0` | Float parameter `neg.0`. |
| `dneg.0` | `float` | `0.0` | Float parameter `dneg.0`. |
| `tneg.0` | `float` | `0.0` | Float parameter `tneg.0`. |
| `pos.0` | `float` | `0.0` | Float parameter `pos.0`. |
| `dpos.0` | `float` | `0.0` | Float parameter `dpos.0`. |
| `tpos.0` | `float` | `0.0` | Float parameter `tpos.0`. |
| `neu.E` | `float` | `1.0` | and the activation energy's |
| `neg.E` | `float` | `0.0` | Float parameter `neg.E`. |
| `dneg.E` | `float` | `0.0` | Float parameter `dneg.E`. |
| `tneg.E` | `float` | `0.0` | Float parameter `tneg.E`. |
| `pos.E` | `float` | `0.0` | Float parameter `pos.E`. |
| `dpos.E` | `float` | `0.0` | Float parameter `dpos.E`. |
| `tpos.E` | `float` | `0.0` | Float parameter `tpos.E`. |
| `mater` | `switch` | `2` | work on interface properties - neighbor material first |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `time.inj` | `boolean` | — | model choices for interface kinetics |
| `growth.inj` | `boolean` | — | Boolean parameter `growth.inj`. |
| `recomb` | `boolean` | — | Boolean parameter `recomb`. |
| `segregation` | `boolean` | — | Boolean parameter `segregation`. |
| `Ksurf.0` | `float` | `5.0e-6` | surface recombination velocity in cm/sec |
| `Ksurf.E` | `float` | `0.0` | surface recombination velocity activation |
| `Krat.0` | `float` | `0.0` | surface recombination velocity in cm/sec |
| `Krat.E` | `float` | `0.0` | surface recombination velocity activation |
| `Kpow.0` | `float` | `0.0` | power dependence of Ksurf on growth rate |
| `Kpow.E` | `float` | `0.0` | power dependence of Ksurf on growth rate |
| `vmole` | `float` | `5.0e22` | the atomic concentration of material being consumed |
| `theta.0` | `float` | `0.1` | fraction of atoms consumed injected preexponential |
| `theta.E` | `float` | `0.0` | fraction of atoms consumed injected activation |
| `Gpow.0` | `float` | `1.0` | power dependence of injection |
| `Gpow.E` | `float` | `0.0` | power dependence of injection |
| `A.0` | `float` | `1.0e10` | the preexponential injection constant |
| `A.E` | `float` | `0.0` | the activation injection constant |
| `t0.0` | `float` | `1.0` | preexponential time constant of injection |
| `t0.E` | `float` | `0.0` | activation time constant of injection |
| `Tpow.0` | `float` | `1.0` | preexponential power dependence |
| `Tpow.E` | `float` | `0.0` | activation power dependence |
| `rec.str` | `string` | — | formula for surface recombination |
| `inj.str` | `string` | — | formula for surface injection |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |

## `zinc`

Configure zinc diffusion parameters.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `model` | `switch` | `1` | active dopant type |
| `donor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `acceptor` _(in `model`)_ | `boolean` | — | Boolean option under `model`. |
| `implanted` | `boolean` | — | selects implanted vs. grown-in diffusion coefficients |
| `grown.in` | `boolean` | — | Boolean parameter `grown.in`. |
| `Dix.0` | `float` | `0.0` | Pre-exponential constant for Vo cm2/sec |
| `Dix.E` | `float` | `0.0` | Activation energy for Vo diffusivity - eV |
| `Dip.0` | `float` | `0.0` | Pre-exponential constant for V+ cm2/sec |
| `Dip.E` | `float` | `0.0` | Activation energy for V+ diffusivity - eV |
| `Dipp.0` | `float` | `0.0` | Pre-exponential constant for V++ cm2/sec |
| `Dipp.E` | `float` | `0.0` | Activation energy for V++ diffusivity - eV |
| `Fi` | `float` | `0.0` | Fractional Interstitialcy |
| `material` | `switch` | `1` | material type |
| `silicon` _(in `material`)_ | `boolean` | — | Select silicon material. |
| `oxide` _(in `material`)_ | `boolean` | — | Select silicon dioxide (SiO2) material. |
| `oxynitride` _(in `material`)_ | `boolean` | — | Select oxynitride material. |
| `nitride` _(in `material`)_ | `boolean` | — | Select silicon nitride (Si3N4) material. |
| `poly` _(in `material`)_ | `boolean` | — | Select polysilicon material. |
| `gas` _(in `material`)_ | `boolean` | — | Select gas/ambient region. |
| `gaas` _(in `material`)_ | `boolean` | — | Select gallium arsenide material. |
| `titanium` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `tisi2` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `molybdenum` _(in `material`)_ `NEW` | `boolean` | — | Boolean option under `material`. |
| `mater` | `switch` | `2` | second material switch for segregation coefficients |
| `/silicon` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxide` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/oxynitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/nitride` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/poly` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/gaas` _(in `mater`)_ | `boolean` | — | Boolean option under `mater`. |
| `/titanium` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/tisi2` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `/molybdenum` _(in `mater`)_ `NEW` | `boolean` | — | Boolean option under `mater`. |
| `Seg.0` | `float` | `1.0` | Pre-exponential constant for Segregation |
| `Seg.E` | `float` | `0.0` | Activation energy for Segregation |
| `Trn.0` | `float` | `1.0` | Pre-exponential constant for transport cm/s |
| `Trn.E` | `float` | `0.0` | Activation energy for transport |
| `ss.clear` | `boolean` | `false` | reset the value list |
| `ss.temp` | `float` | — | temperature half of solid solubility pair |
| `ss.conc` | `float` | — | concentration half of solid solubility pair |
