NAME
    plot.1d

SYNOPSIS
    Plot a 1D cross-section of the selected quantity.

PARAMETERS
    boundary           boolean 
        draw material boundaries that are crossed
    clear              boolean  (default=true)
        clear the plot
    axis               boolean  (default=true)
        draw axes
    symb               integer 
        place symbols on the data line
    line.type          integer  (default=1)
        color for the plot
    direction          switch   (default=true)
        specify the value at which to plot a cross section
    x.value            float    [direction]
        draw a vertical line at this x
    y.value            float    [direction]
        draw a horizontal line at this y
    x.min              float   
        minimum value on the horizontal plot axis
    x.max              float   
        maximum value on the horizontal plot axis
    y.min              float   
        minimum value on the vertical plot axis
    y.max              float   
        minimum value on the vertical plot axis
    mat1               switch   (default=1)
        use mat1 /mat2
    notselected        boolean  [mat1]
        Boolean option under `mat1`.
    reflect            boolean  [mat1]
        Boolean option under `mat1`.
    backside           boolean  [mat1]
        Boolean option under `mat1`.
    exposed            boolean  [mat1]
        Boolean option under `mat1`.
    gas                boolean  [mat1]
        Select gas/ambient region.
    oxide              boolean  [mat1]
        Select silicon dioxide (SiO2) material.
    nitride            boolean  [mat1]
        Select silicon nitride (Si3N4) material.
    silicon            boolean  [mat1]
        Select silicon material.
    poly               boolean  [mat1]
        Select polysilicon material.
    oxynitride         boolean  [mat1]
        Select oxynitride material.
    aluminum           boolean  [mat1]
        Select aluminum material.
    photoresist        boolean  [mat1]
        Select photoresist material.
    gaas               boolean  [mat1]
        Select gallium arsenide material.
    titanium           boolean  [mat1] [NEW]
        Boolean option under `mat1`.
    tisi2              boolean  [mat1] [NEW]
        Boolean option under `mat1`.
    molybdenum         boolean  [mat1] [NEW]
        Boolean option under `mat1`.
    mat2               switch   (default=1)
        use mat1 /mat2
    /notselected       boolean  [mat2]
        Boolean option under `mat2`.
    /reflect           boolean  [mat2]
        Boolean option under `mat2`.
    /backside          boolean  [mat2]
        Boolean option under `mat2`.
    /exposed           boolean  [mat2]
        Boolean option under `mat2`.
    /gas               boolean  [mat2]
        Boolean option under `mat2`.
    /oxide             boolean  [mat2]
        Boolean option under `mat2`.
    /nitride           boolean  [mat2]
        Boolean option under `mat2`.
    /silicon           boolean  [mat2]
        Boolean option under `mat2`.
    /poly              boolean  [mat2]
        Boolean option under `mat2`.
    /oxynitride        boolean  [mat2]
        Boolean option under `mat2`.
    /aluminum          boolean  [mat2]
        Boolean option under `mat2`.
    /photoresist       boolean  [mat2]
        Boolean option under `mat2`.
    /gaas              boolean  [mat2]
        Boolean option under `mat2`.
    /titanium          boolean  [mat2] [NEW]
        Boolean option under `mat2`.
    /tisi2             boolean  [mat2] [NEW]
        Boolean option under `mat2`.
    /molybdenum        boolean  [mat2] [NEW]
        Boolean option under `mat2`.
    /code              integer 
        boundaries that are none of the above
    arclength          boolean  (default=f)
        use arclength for interface x coordinate
