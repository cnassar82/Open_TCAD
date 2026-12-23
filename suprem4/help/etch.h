NAME
    etch

SYNOPSIS
    Remove material isotropically, directionally, by polygon, CMP, or all of a material.

PARAMETERS
    material           switch   (default=3)
        material to etch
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
    spacing            float    (default=-999.0)
        Float parameter `spacing`.
    type_etch          switch   (default=1)
        type of etch input
    left               boolean  [type_etch]
        etch left of the p1,p2 line
    right              boolean  [type_etch]
        etch right of the p1,p2 line
    start              boolean  [type_etch]
        first of a series of coordinates
    continue           boolean  [type_etch]
        one of many of a series of coordinates
    done               boolean  [type_etch]
        last of a series of coordinates
    dry                boolean  [type_etch]
        straight down form the top
    isotropic          boolean  [type_etch] [NEW]
        isotropic (wet) etch from the exposed surface
    cmp                boolean  [type_etch] [NEW]
        planarize: remove every material above a plane
    physical           boolean  [type_etch]
        not available: use dry or isotropic with thick
    r.silicon          float    (default=0.0) [type_etch.physical]
        etch rate for silicon
    r.oxide            float    (default=0.0) [type_etch.physical]
        etch rate for oxide
    r.oxynitride       float    (default=0.0) [type_etch.physical]
        etch rate for oxynitride
    r.nitride          float    (default=0.0) [type_etch.physical]
        etch rate for nitride
    r.poly             float    (default=0.0) [type_etch.physical]
        etch rate for polysilicon
    r.photoresist      float    (default=0.0) [type_etch.physical]
        etch rate for photoresist
    r.aluminum         float    (default=0.0) [type_etch.physical]
        etch rate for aluminum
    time               float    [type_etch.physical]
        etch time
    all                boolean  [type_etch]
        etch an entire material
    overpolish         float    (default=0.0) [NEW]
        CMP over-polish (um)
    selectivity        float    (default=0.0) [NEW]
        CMP selectivity polished:stop (0 = the stop is not polished)
    thick              float   
        depth of a dry or isotropic etch
    x                  float   
        x value of a set of coords
    y                  float   
        y value of a set of coords
    p1.x               float    (default=0)
        x value in half a line
    p1.y               float    (default=0)
        y value in half a line
    p2.x               float    (default=0)
        x value in half a line
    p2.y               float    (default=0)
        y value in half a line
    file               string  
        filename of string to etch
