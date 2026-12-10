NAME
    oxide

SYNOPSIS
    Set silicon dioxide growth, viscosity, and stress parameters.

PARAMETERS
    orient             integer  (default=100)
        relevant orientation for the coefficient specified (111/110/100)
    dry                boolean  (default=false)
        whether the coefficient mentioned is for dry or wet oxidation.
    wet                boolean  (default=false)
        Boolean parameter `wet`.
    material           switch   (default=2)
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
    mater              switch   (default=1)
        second material switch for segregation/surface coefficients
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
    l.break            float   
        B/A breakpoint - degrees Celsius
    lin.l.0            float   
        B/A prefactor at low T - microns/minute
    lin.l.e            float   
        B/A energy    at low T - eV
    lin.h.0            float   
        B/A prefactor at highT - microns/minute
    lin.h.e            float   
        B/A energy    at highT - eV
    p.break            float   
        B   breakpoint - degrees Celsius
    par.l.0            float   
        B   prefactor at low T - microns/minute
    par.l.e            float   
        B   energy    at low T - eV
    par.h.0            float   
        B   prefactor at highT - microns/minute
    par.h.e            float   
        B   energy    at highT - eV
    thinox.0           float   
        thin oxide coeff prefactor - microns/minute
    thinox.e           float   
        thin oxide coeff energy    - eV
    thinox.l           float   
        thin oxide coeff decay length - microns
    l.pdep             float   
        pressure power law dependence of B/A
    p.pdep             float   
        pressure power law dependence of B
    hcl.pc             float   
        % of hcl in the ambient
    hclT               string  
        list of columns (temperatures) in hcl model
    hclP               string  
        list of rows    (hcl %'s) in hcl model
    hcl.par            string  
        row major array of parabolic dependences
    hcl.lin            string  
        row major array of linear dependences
    baf.dep            boolean 
        B/A dependent on Fermi level?
    baf.ebk            float   
        B/A(Ef): dimensionless ratio of d(Eg/dT / k)
    baf.pe             float   
        B/A(Ef):        positive vacancy activation energy(Ev)
    baf.ppe            float   
        B/A(Ef): double positive vacancy activation energy(Ev)
    baf.ne             float   
        B/A(Ef):        negative vacancy activation energy(Ev)
    baf.nne            float   
        B/A(Ef): double negative vacancy activation energy(Ev)
    baf.k0             float   
        B/A(Ef): enhancement ratio prefactor
    baf.ke             float   
        B/A(Ef): enhancement ratio activation energy(Ev)
    alpha              float   
        ratio of atomic volume in material 1 to material 2
    henry.coef         float   
        solubility of oxidant in oxide (/cm3/atm)
    theta              float   
        conc of O atoms incorporated in material (/cm3)
    diff.0             float   
        Oxidant diffusivity prefactor (cm2/s)
    diff.e             float   
        Oxidant diffusivity activation energy (eV)
    seg.0              float   
        segregation prefactor (cm2/s)
    seg.E              float   
        segregation energy (eV)
    trn.0              float   
        interface transfer prefactor (cm2/s)
    trn.E              float   
        interface transfer energy (eV)
    stress.dep         boolean  (default=false)
        Stress dependent coefficients?
    ori.dep            boolean  (default=true)
        Use local orientation?
    ori.fac            float    (default=1.0)
        B/A relative to 111
    Vc                 float   
        Volume coefficient of viscosity reduction (cubic angstroms)
    Vr                 float   
        Volume coefficient of B/A reduction (cubic angstroms)
    Vd                 float   
        Volume coefficient of B   reduction (cubic angstroms)
    Dlim               float   
        Maximum D increase, default 1
    Vt                 float   
        Volume coefficient of B/A reduction (cubic angstroms)
    gamma              float   
        surface tension coefficient
    initial            float    (default=0.002)
        initial oxide thickness (not 0!) - mu
    spread             float    (default=1.0)
        ratio of lateral to vertical spread
    mask.edge          float    (default=-200)
        oxide is to the right of mask.edge - mu
    nit.thick          float   
        nitride thickness - mu
    erf.q              float   
        q parameter for erf2 model - mu
    erf.delta          float   
        delta paramter for erf2 model - mu
    erf.lbb            string  
        Lbb model
    erf.h              string  
        erf.h model
