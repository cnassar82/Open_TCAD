NAME
    method

SYNOPSIS
    Configure numerical discretization, solvers, oxidation/diffusion models, and mesh limits.

PARAMETERS
    impurity           switch   (default=1)
        which impurity does this apply to
    vacancies          boolean  [impurity]
        Boolean option under `impurity`.
    interstitial       boolean  [impurity]
        Select silicon self-interstitials.
    arsenic            boolean  [impurity]
        Select arsenic impurity.
    phosphorus         boolean  [impurity]
        Select phosphorus impurity.
    antimony           boolean  [impurity]
        Select antimony impurity.
    boron              boolean  [impurity]
        Select boron impurity.
    gallium            boolean  [impurity]
        Select gallium impurity.
    oxidant            boolean  [impurity]
        Boolean option under `impurity`.
    velocity           boolean  [impurity]
        Boolean option under `impurity`.
    traps              boolean  [impurity]
        Boolean option under `impurity`.
    gold               boolean  [impurity]
        Select gold impurity.
    psi                boolean  [impurity]
        Boolean option under `impurity`.
    cesium             boolean  [impurity]
        Select cesium impurity.
    electron           boolean  [impurity]
        Boolean option under `impurity`.
    holes              boolean  [impurity]
        Select hole carrier concentration.
    circuit            boolean  [impurity]
        Boolean option under `impurity`.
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
    min.fill           boolean  (default=true)
        minimum degree reorder
    min.freq           float    (default=1.25)
        relative increase in l length before redoing
    blkmeth            switch   (default=1)
        iteration method for the entire system
    gauss              boolean  [blkmeth]
        Boolean option under `blkmeth`.
    cg                 boolean  [blkmeth]
        Boolean option under `blkmeth`.
    back               integer  (default=1)
        number of back vectors
    init.time          float    (default=0.1)
        seconds
    factor             switch   (default=1)
        how often should we compute the LU decomposition
    time               boolean  [factor]
        when the time step dictates it
    err                boolean  [factor]
        when the error reduction indicates
    newton             boolean  [factor]
        every newton iteration
    precondition       switch   (default=1)
        what is the preconditioner?
    diag               boolean  [precondition]
        diagonal blocks
    knot               boolean  [precondition]
        knot blocks - not available
    full.fac           boolean  [precondition]
        full LU decomposition of everything
    trbdf              boolean 
        how do we integrate diffusion
    formula            string  
        a formula giving dt as f(t)
    defectm            switch   (default=1)
        how to handle defects
    fermi              boolean  [defectm]
        defects are a function of fermi level only
    two.dim            boolean  [defectm]
        full 2D numerical solution
    steady             boolean  [defectm]
        full 2d steady state solution
    full.cpl           boolean  [defectm]
        full 2d with completer defect dopant pairing
    oxidem             switch   (default=1)
        Switch parameter `oxidem`.
    erfc               boolean  [oxidem]
        use the analytic oxide model
    erf1               boolean  [oxidem]
        or one of the others...
    erf2               boolean  [oxidem]
        Boolean option under `oxidem`.
    erfg               boolean  [oxidem]
        Boolean option under `oxidem`.
    vertical           boolean  [oxidem]
        compute the oxidant concentration and assume vertical growth
    compress           boolean  [oxidem]
        assume the oxide is compressible
    viscous            boolean  [oxidem]
        assume the oxide is viscous
    grid.oxide         float    (default=0.1)
        oxide spacing to use in the field region, in microns
    redo.oxide         float    (default=10)
        percent change concentration before redoing flow
    oxide.gdt          float    (default=0.25)
        maximum time step relative to grid change
    oxide.rel          float    (default=1.0e-6)
        relative error bound for velocities
    oxide.early        float    (default=0.5)
        earliest node can be removed
    oxide.late         float    (default=0.9)
        latest node can be removed
    ox.obfix           float    (default=2)
        cos-squared of worst angle before hacking
    gloop.imax         float    (default=170)
        worst intrusion angle, degrees
    gloop.emin         float    (default=130)
        tolerable extrusion angle, degrees
    gloop.emax         float    (default=170)
        worst extrusion angle, degrees
    grid.grain         float    (default=0.1)
        oxide spacing to use in the field region, in microns
    grain.gdt          float    (default=0.25)
        maximum time step relative to grid change
    verbose            boolean  (default=true)
        a parameter to control how much gets printed
    rel.error          float    (default=1.0e-3)
        relative error bound
    abs.error          float    (default=1.0e10)
        absolute error bound
    skip.sil           boolean  (default=t)
        skip silicon in stress computation?
    blk.itlim          integer  (default=10)
        Max iterations on blocks
    max.points         integer  [NEW]
        maximum mesh points budget (0: unlimited)
    max.nodes          integer  [NEW]
        alias for max.points (0: unlimited)
    keep.grid          boolean  [NEW]
        keep the line grid: no automatic regrid (max.points still applies)
