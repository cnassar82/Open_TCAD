NAME
    region

SYNOPSIS
    Define a rectangular material region bounded by tagged mesh lines.

PARAMETERS
    xlo                string  
        tag name
    xhi                string  
        tag name
    ylo                string  
        tag name
    yhi                string  
        tag name
    mater              switch   (default=1)
        region material type
    silicon            boolean  (default=f) [mater]
        Select silicon material.
    oxide              boolean  (default=f) [mater]
        Select silicon dioxide (SiO2) material.
    oxynitride         boolean  (default=f) [mater]
        Select oxynitride material.
    nitride            boolean  (default=f) [mater]
        Select silicon nitride (Si3N4) material.
    poly               boolean  (default=f) [mater]
        Select polysilicon material.
    photoresist        boolean  (default=f) [mater]
        Select photoresist material.
    aluminum           boolean  (default=f) [mater]
        Select aluminum material.
    gaas               boolean  (default=f) [mater]
        Select gallium arsenide material.
    titanium           boolean  (default=f) [mater] [NEW]
        Boolean option under `mater`.
    tisi2              boolean  (default=f) [mater] [NEW]
        Boolean option under `mater`.
    molybdenum         boolean  (default=f) [mater] [NEW]
        Boolean option under `mater`.
