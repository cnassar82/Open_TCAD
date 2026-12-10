NAME
    interstitial

SYNOPSIS
    Configure silicon self-interstitial diffusion, recombination, and {311} cluster kinetics.

PARAMETERS
    k311.0             float    [NEW]
        {311} release rate, k311.0 exp(-k311.E / kT) (diffuse/Interst.c)
    k311.E             float    [NEW]
        Float parameter `k311.E`.
    s311.0             float    [NEW]
        reversible {311} clusters (Stolk 1997 Eq. 15): interstitial level pinned at S_e I*, S_e = s311.0 exp(s311.E/kT)
    s311.E             float    [NEW]
        Float parameter `s311.E`.
    s311.rc            float    [NEW]
        Float parameter `s311.rc`.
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
    aluminum           boolean  [material]
        Select aluminum material.
    photoresist        boolean  [material]
        Select photoresist material.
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
    D.0                float    (default=1e-9)
        cm2 / sec diffusion preexponential
    D.E                float    (default=0.0)
        eV - diffusion activation energy
    Kr.0               float    (default=2.5e-17)
        cm3 / sec preexponential for I-V recombination
    Kr.E               float    (default=0.0)
        eV - activation energy for I-V recombination
    Cstar.0            float    (default=1e13)
        cm-3 equilibrium concentration preexponential
    Cstar.E            float    (default=0.0)
        eV - activation of equilibrium concentration
    ktrap.0            float   
        cm3 / sec preexponential for trap constant
    ktrap.E            float    (default=0.0)
        eV - activation energy for trap lifetime
    impurity           switch   (default=1)
        impurity type
    boron              boolean  [impurity]
        Select boron impurity.
    gallium            boolean  [impurity]
        Select gallium impurity.
    antimony           boolean  [impurity]
        Select antimony impurity.
    arsenic            boolean  [impurity]
        Select arsenic impurity.
    phosphorus         boolean  [impurity]
        Select phosphorus impurity.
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
    neu.0              float    (default=1.0)
        if an impurity is specified, these are the equilibrium coupling coefficients, if not they are the relative charge states concentrations
    neg.0              float    (default=0.0)
        Float parameter `neg.0`.
    dneg.0             float    (default=0.0)
        Float parameter `dneg.0`.
    tneg.0             float    (default=0.0)
        Float parameter `tneg.0`.
    pos.0              float    (default=0.0)
        Float parameter `pos.0`.
    dpos.0             float    (default=0.0)
        Float parameter `dpos.0`.
    tpos.0             float    (default=0.0)
        Float parameter `tpos.0`.
    neu.E              float    (default=1.0)
        activation energy
    neg.E              float    (default=0.0)
        Float parameter `neg.E`.
    dneg.E             float    (default=0.0)
        Float parameter `dneg.E`.
    tneg.E             float    (default=0.0)
        Float parameter `tneg.E`.
    pos.E              float    (default=0.0)
        Float parameter `pos.E`.
    dpos.E             float    (default=0.0)
        Float parameter `dpos.E`.
    tpos.E             float    (default=0.0)
        Float parameter `tpos.E`.
    mater              switch   (default=2)
        work on interface properties - neighbor material first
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
    time.inj           boolean 
        model choices for interface kinetics
    growth.inj         boolean 
        Boolean parameter `growth.inj`.
    recomb             boolean 
        Boolean parameter `recomb`.
    segregation        boolean 
        Boolean parameter `segregation`.
    Ksurf.0            float    (default=5.0e-6)
        surface recombination velocity in cm/sec
    Ksurf.E            float    (default=0.0)
        surface recombination velocity activation
    Krat.0             float    (default=0.0)
        surface recombination velocity in cm/sec
    Krat.E             float    (default=0.0)
        surface recombination velocity activation
    Kpow.0             float    (default=0.0)
        power dependence of Ksurf on growth rate
    Kpow.E             float    (default=0.0)
        power dependence of Ksurf on growth rate
    vmole              float    (default=5.0e22)
        the atomic concentration of material being consumed
    theta.0            float    (default=0.1)
        fraction of atoms consumed injected preexponential
    theta.E            float    (default=0.0)
        fraction of atoms consumed injected activation
    Gpow.0             float    (default=1.0)
        power dependence of injection
    Gpow.E             float    (default=0.0)
        power dependence of injection
    A.0                float    (default=1.0e10)
        the preexponential injection constant
    A.E                float    (default=0.0)
        the activation injection constant
    t0.0               float    (default=1.0)
        preexponential time constant of injection
    t0.E               float    (default=0.0)
        activation time constant of injection
    Tpow.0             float    (default=1.0)
        preexponential power dependence
    Tpow.E             float    (default=0.0)
        activation power dependence
    rec.str            string  
        formula for surface recombination
    inj.str            string  
        formula for surface injection
    Seg.0              float    (default=1.0)
        Pre-exponential constant for Segregation
    Seg.E              float    (default=0.0)
        Activation energy for Segregation
    Trn.0              float    (default=1.0)
        Pre-exponential constant for transport cm/s
    Trn.E              float    (default=0.0)
        Activation energy for transport
