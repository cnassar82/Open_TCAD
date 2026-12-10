NAME
    trap

SYNOPSIS
    Configure point-defect trap parameters.

PARAMETERS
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
    aluminum           boolean  [material]
        Select aluminum material.
    photoresist        boolean  [material]
        Select photoresist material.
    gaas               boolean  [material]
        Select gallium arsenide material.
    titanium           boolean  [material] [NEW]
        Boolean option under `material`.
    tisi2              boolean  [material] [NEW]
        Boolean option under `material`.
    molybdenum         boolean  [material] [NEW]
        Boolean option under `material`.
    enable             boolean 
        Boolean parameter `enable`.
    total              float   
        total trap concentration
    frac.0             float   
        fraction at equilibrium filled
    frac.E             float   
        fraction at equilibrium filled
