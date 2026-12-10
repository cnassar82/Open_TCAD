NAME
    diffuse

SYNOPSIS
    Perform thermal diffusion, oxidation, or continuous temperature-ramp annealing.

PARAMETERS
    temp               float   
        degrees Kelvin
    time               float   
        minutes
    ramp               boolean 
        ramp variables (t.final / t.rate match TSUPREM-4/Athena; ramp/start/stop kept for compatibility)
    start              float   
        start temperature (C)
    stop               float   
        stop temperature (C)
    t.final            float    [NEW]
        final temperature (C)
    t.rate             float    [NEW]
        temperature ramp rate (C/min)
    max.dtemp          float    (default=5.0) [NEW]
        maximum temperature change per timestep during a ramp (C)
    ambient            switch   (default=5)
        Ambient gas type
    dryo2              boolean  (default=false) [ambient]
        Boolean option under `ambient`.
    weto2              boolean  (default=false) [ambient]
        Boolean option under `ambient`.
    nitrogen           boolean  (default=false) [ambient]
        Boolean option under `ambient`.
    ammonia            boolean  (default=false) [ambient]
        !not a capability, just looks good here
    argon              boolean  (default=false) [ambient]
        Boolean option under `ambient`.
    antimony           boolean  [ambient]
        Select antimony impurity.
    arsenic            boolean  [ambient]
        Select arsenic impurity.
    boron              boolean  [ambient]
        Select boron impurity.
    gallium            boolean  [ambient]
        Select gallium impurity.
    phosphorus         boolean  [ambient]
        Select phosphorus impurity.
    beryllium          boolean  [ambient]
        Select beryllium impurity.
    magnesium          boolean  [ambient]
        Select magnesium impurity.
    selenium           boolean  [ambient]
        Select selenium impurity.
    isilicon           boolean  [ambient]
        Select silicon self-implant species.
    tin                boolean  [ambient]
        Select tin impurity.
    germanium          boolean  [ambient]
        Select germanium impurity.
    zinc               boolean  [ambient]
        Select zinc impurity.
    carbon             boolean  [ambient]
        Select carbon impurity.
    generic            boolean  [ambient]
        Boolean option under `ambient`.
    pressure           float    (default=1.0)
        partial pressure of active gas species (atm) or total pressure when gas flows are given
    f.n2               float    (default=0.0) [NEW]
        N2 carrier gas flow rate
    f.ar               float    (default=0.0) [NEW]
        Ar carrier gas flow rate
    f.o2               float    (default=0.0) [NEW]
        O2 gas flow rate
    f.h2               float    (default=0.0) [NEW]
        H2 gas flow rate (pyrogenic with O2)
    f.steam            float    (default=0.0) [NEW]
        H2O steam flow rate
    f.hcl              float    (default=0.0) [NEW]
        HCl gas flow rate
    solid.sol          boolean  (default=false)
        impurity concentration in the gas stream
    gas.conc           float    (default=1e13)
        gas concentration for predep
    continue           boolean 
        value to specify the continuation of a previous diffusion
    gold.surf          float   
        parameter for the initial gold surface concentration
    movie              string  
        string to be executed at all time steps
