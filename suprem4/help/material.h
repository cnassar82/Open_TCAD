NAME
    material

SYNOPSIS
    Set generic material properties.

PARAMETERS
    which              switch   (default=1)
        one & only one material must be specified
    silicon            boolean  [which]
        Select silicon material.
    oxide              boolean  [which]
        Select silicon dioxide (SiO2) material.
    oxynitride         boolean  [which]
        Select oxynitride material.
    nitride            boolean  [which]
        Select silicon nitride (Si3N4) material.
    poly               boolean  [which]
        Select polysilicon material.
    photoresist        boolean  [which]
        Select photoresist material.
    aluminum           boolean  [which]
        Select aluminum material.
    gaas               boolean  [which]
        Select gallium arsenide material.
    titanium           boolean  [which] [NEW]
        Boolean option under `which`.
    tisi2              boolean  [which] [NEW]
        Boolean option under `which`.
    molybdenum         boolean  [which] [NEW]
        Boolean option under `which`.
    w2                 switch   (default=1)
        if oxide, one of wet/dry should be specified for viscosity
    wet                boolean  [w2]
        Boolean option under `w2`.
    dry                boolean  [w2]
        Boolean option under `w2`.
    Ni.0               float    (default=3.9e16)
        Pre exponential of Ni
    Ni.E               float    (default=0.605)
        Activation Energy of Ni
    Ni.Pow             float    (default=1.5)
        Power of the temperature
    eps                float    (default=13.1)
        relative permittivity
    visc.0             float   
        Viscosity prefactor g/(cm*s)
    visc.E             float   
        Viscosity energy (electron volts)
    visc.x             float   
        Artificial compressibility factor: 0-0.49999
    Young.m            float   
        Young's modulus(dynes/cm2)
    Poiss.r            float   
        Poisson's ratio
    lcte               string  
        linear coefficient of thermal expansion, /K
    intrin.sig         float   
        intrinsic stress, dynes/cm2
    amorph.thr         float    [NEW]
        damage (surviving Kinchin-Pease vacancies) amorphizing silicon, cm-3 (0 = off)
    sper.v0            float    [NEW]
        SPER velocity prefactor, cm/s
    sper.E             float    [NEW]
        SPER activation energy, eV
    sper.lat           float    [NEW]
        lateral / vertical SPER velocity ratio
    type               switch   (default=1)
        GaAs activation model parameters
    p.type             boolean  [type]
        Boolean option under `type`.
    n.type             boolean  [type]
        Boolean option under `type`.
    act.a              string  
        GaAs activation model parameter a
    act.b              string  
        GaAs activation model parameter b
