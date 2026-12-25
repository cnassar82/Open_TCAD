NAME
    implant

SYNOPSIS
    Perform analytical (Gaussian, Pearson, dual-Pearson, tilted) ion implantation.

PARAMETERS
    dose               float   
        per centimeter squared
    energy             float   
        Kev
    impurity           switch   (default=true)
        identifiers for the different impurities
    silicon            boolean  [impurity]
        Select silicon material.
    arsenic            boolean  [impurity]
        Select arsenic impurity.
    phosphorus         boolean  [impurity]
        Select phosphorus impurity.
    boron              boolean  [impurity]
        Select boron impurity.
    gallium            boolean  [impurity]
        Select gallium impurity.
    antimony           boolean  [impurity]
        Select antimony impurity.
    bf2                boolean  [impurity]
        Select BF2 molecular implant species.
    cesium             boolean  [impurity]
        Select cesium impurity.
    beryllium          boolean  [impurity]
        Select beryllium impurity.
    magnesium          boolean  [impurity]
        Select magnesium impurity.
    selenium           boolean  [impurity]
        Select selenium impurity.
    isilicon           boolean  [impurity]
        Select silicon self-implant species.
    tin                boolean  [impurity]
        Select tin impurity.
    germanium          boolean  [impurity]
        Select germanium impurity.
    zinc               boolean  [impurity]
        Select zinc impurity.
    carbon             boolean  [impurity]
        Select carbon impurity.
    generic            boolean  [impurity]
        Boolean option under `impurity`.
    fluorine           boolean  [impurity] [NEW]
        Boolean option under `impurity`.
    plus.n             float    [NEW]
        excess interstitials per implanted ion (0: none)
    i311.thr           float    [NEW]
        Float parameter `i311.thr`.
    damage             boolean  (default=false)
        Calculate damage profiles
    max.damage         float    (default=1.0e22)
        Maximum damage
    dam.factor         float    [NEW]
        scale of the implant damage (default 1)
    model              switch   (default=1)
        distribution function
    gauss              boolean  [model]
        Boolean option under `model`.
    pearson            boolean  [model]
        Boolean option under `model`.
    dualpearson        boolean  [model] [NEW]
        Boolean option under `model`.
    montecarlo         boolean  [model] [NEW]
        Boolean option under `model`.
    n.ions             integer  (default=20000) [NEW]
        Monte Carlo number of simulated ions
    amorphous          boolean  (default=false) [NEW]
        montecarlo: treat silicon as amorphous (no channeling)
    mc.seed            integer  (default=1) [NEW]
        montecarlo: PRNG seed (deterministic across threads)
    mc.damage          boolean  (default=true) [NEW]
        montecarlo: dynamic damage accumulation and dechanneling
    mc.split           boolean  (default=true) [NEW]
        montecarlo: trajectory splitting in deep tails
    mc.temp            float    (default=300.0) [NEW]
        montecarlo: silicon temperature in Kelvin (thermal vibrations)
    ch.range           float    [NEW]
        Projected range of component 2 in microns
    ch.std.dev         float    [NEW]
        Standard deviation of component 2
    ch.gamma           float    [NEW]
        Float parameter `ch.gamma`.
    ch.kurtosis        float    [NEW]
        Float parameter `ch.kurtosis`.
    ratio              float    [NEW]
        Fraction of the dose in component 1
    dechannel          boolean  (default=true) [NEW]
        dualpearson: layers above the silicon reduce channeling
    range              float   
        Projected range in microns
    std.dev            float   
        Standard Deviation
    gamma              float   
        Float parameter `gamma`.
    kurtosis           float   
        Float parameter `kurtosis`.
    angle              float    (default=0.0)
        Angle from vertical
    rotation           float    (default=0.0) [NEW]
        Wafer rotation, degrees
    mult.rot           integer  (default=1) [NEW]
        Number of symmetric wafer rotations
