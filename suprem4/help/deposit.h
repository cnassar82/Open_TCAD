NAME
    deposit

SYNOPSIS
    Deposit a conformal or planar material layer onto the top surface of the structure.

PARAMETERS
    material           switch   (default=2)
        material to be deposited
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
    photoresist        boolean  [material]
        Select photoresist material.
    aluminum           boolean  [material]
        Select aluminum material.
    gaas               boolean  [material]
        Select gallium arsenide material.
    titanium           boolean  [material] [NEW]
        Boolean option under `material`.
    tisi2              boolean  [material] [NEW]
        Boolean option under `material`.
    molybdenum         boolean  [material] [NEW]
        Boolean option under `material`.
    impurity           switch   (default=1)
        impurity type of doping in material, if any
    none               boolean  [impurity]
        Boolean option under `impurity`.
    arsenic            boolean  [impurity]
        Select arsenic impurity.
    antimony           boolean  [impurity]
        Select antimony impurity.
    boron              boolean  [impurity]
        Select boron impurity.
    gallium            boolean  [impurity]
        Select gallium impurity.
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
    concentration      float    (default=1.0e10)
        concentration of doping
    thick              float    (default=-999.0)
        thickness of the new layer
    divisions          integer  (default=1)
        number of grid lines in this material
    space              float   
        the minimum spacing between points on the new surface line
    square             boolean 
        square up the sides??
    temperature        float    (default=0.0)
        temperature of deposition
    pressure           float    (default=0.0)
        pressure of deposition
    time               float    (default=0.0)
        time of deposition
    file               string  
        filename of string to deposit
