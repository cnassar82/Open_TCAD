NAME
    print.1d

SYNOPSIS
    Print tabulated 1D cross-section values of the selected quantity.

PARAMETERS
    direction          switch   (default=true)
        specify the value at which to plot a cross section
    x.value            float    [direction]
        draw a vertical line at this x
    y.value            float    [direction]
        draw a horizontal line at this y
    layers             boolean 
        integrate data and compile region thicknesses
    x.min              float   
        minimum value on the horizontal plot axis
    x.max              float   
        minimum value on the horizontal plot axis
    mat1               switch   (default=1)
        use mat1 /mat2
    reflect            boolean  [mat1]
        Boolean option under `mat1`.
    backside           boolean  [mat1]
        Boolean option under `mat1`.
    exposed            boolean  [mat1]
        Boolean option under `mat1`.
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
    mat2               switch   (default=1)
        use mat1 /mat2
    /reflect           boolean  [mat2]
        Boolean option under `mat2`.
    /backside          boolean  [mat2]
        Boolean option under `mat2`.
    /exposed           boolean  [mat2]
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
    format             string  
        format for data values, default %-16e
    arclength          boolean  (default=f)
        use arclength for interface x coordinate
