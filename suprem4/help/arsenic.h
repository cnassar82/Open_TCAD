NAME
    arsenic

SYNOPSIS
    Configure arsenic diffusivity, clustering, segregation, activation kinetics, and poly limits.

PARAMETERS
    model              switch   (default=1)
        active dopant type
    donor              boolean  [model]
        Boolean option under `model`.
    acceptor           boolean  [model]
        Boolean option under `model`.
    implanted          boolean 
        selects implanted vs. grown-in diffusion coefficients
    grown.in           boolean 
        Boolean parameter `grown.in`.
    Dix.0              float    (default=0.214)
        Pre-exponential constant for Vo cm2/sec
    Dix.E              float    (default=3.65)
        Activation energy for Vo diffusivity - eV
    Dim.0              float    (default=15.0)
        Pre-exponential constant for V- cm2/sec
    Dim.E              float    (default=4.08)
        Activation energy for V- diffusivity - eV
    Fi                 float    (default=0.05)
        Fractional Interstitialcy component
    Ctn.0              float    (default=-102.205)
        log of pre exponential clustering coeff
    Ctn.E              float    (default=0.33)
        Activation energy of clustering
    act.tau.0          float    [NEW]
        activation time constant prefactor, s (0 = instant)
    act.tau.E          float    [NEW]
        activation energy of the time constant, eV
    act.thresh         float    [NEW]
        concentration activated at once, cm-3
    spe.max            float    [NEW]
        active concentration left by solid-phase epitaxial regrowth of amorphous silicon (diffuse/sper.c)
    act.poly           float    [NEW]
        active limit in poly, cm-3
    material           switch   (default=1)
        material type
    silicon            boolean  [material]
        Select silicon material.
    oxide              boolean  [material]
        Select silicon dioxide (SiO2) material.
    oxynitride         boolean  [material]
        Select oxynitride material.
    nitride            boolean  [material]
        Select silicon nitride (Si3N4) material.
    poly               boolean  [material]
        Select polysilicon material.
    gas                boolean  [material]
        Select gas/ambient region.
    gaas               boolean  [material]
        Select gallium arsenide material.
    titanium           boolean  [material] [NEW]
        Boolean option under `material`.
    tisi2              boolean  [material] [NEW]
        Boolean option under `material`.
    molybdenum         boolean  [material] [NEW]
        Boolean option under `material`.
    mater              switch   (default=2)
        second material switch for segregation coefficients
    /silicon           boolean  [mater]
        Boolean option under `mater`.
    /oxide             boolean  [mater]
        Boolean option under `mater`.
    /oxynitride        boolean  [mater]
        Boolean option under `mater`.
    /nitride           boolean  [mater]
        Boolean option under `mater`.
    /poly              boolean  [mater]
        Boolean option under `mater`.
    /gas               boolean  [mater]
        Boolean option under `mater`.
    /gaas              boolean  [mater]
        Boolean option under `mater`.
    /titanium          boolean  [mater] [NEW]
        Boolean option under `mater`.
    /tisi2             boolean  [mater] [NEW]
        Boolean option under `mater`.
    /molybdenum        boolean  [mater] [NEW]
        Boolean option under `mater`.
    Seg.0              float    (default=1.0)
        Pre-exponential constant for Segregation
    Seg.E              float    (default=0.0)
        Activation energy for Segregation
    Trn.0              float    (default=1.0)
        Pre-exponential constant for transport cm/s
    Trn.E              float    (default=0.0)
        Activation energy for transport
    ss.clear           boolean  (default=false)
        reset the value list
    ss.temp            float   
        temperature half of solid solubility pair
    ss.conc            float   
        concentration half of solid solubility pair
