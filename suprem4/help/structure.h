NAME
    structure

SYNOPSIS
    Write or read a SUPREM-IV structure file (.str) or export mesh/doping data.

PARAMETERS
    infile             string  
        filename of old mesh
    outfile            string  
        filename for storage
    pisces             string  
        filename for pisces output
    show               boolean  (default=f)
        plot the electrodes
    backside.y         float    (default=0.0)
        y-location of backside contact
    scale              float    (default=1.0)
        scale factor for incoming iggi meshes
    flip.y             boolean  (default=false)
        invert the mesh
    mirror             boolean  (default=f)
        reflect the grid about an edge
    rlswitch           switch   (default=1) [mirror]
        one at a time please
    right              boolean  [mirror.rlswitch]
        Boolean option under `mirror.rlswitch`.
    left               boolean  [mirror.rlswitch]
        Boolean option under `mirror.rlswitch`.
    tbswitch           switch   (default=1) [mirror]
        one at a time please
    top                boolean  [mirror.tbswitch]
        Boolean option under `mirror.tbswitch`.
    bottom             boolean  [mirror.tbswitch]
        Boolean option under `mirror.tbswitch`.
    mat                switch   (default=1)
        one at a time, please
    reflect            boolean  [mat]
        Boolean option under `mat`.
    backside           boolean  [mat]
        Boolean option under `mat`.
    exposed            boolean  [mat]
        Boolean option under `mat`.
    oxide              boolean  [mat]
        Select silicon dioxide (SiO2) material.
    nitride            boolean  [mat]
        Select silicon nitride (Si3N4) material.
    silicon            boolean  [mat]
        Select silicon material.
    poly               boolean  [mat]
        Select polysilicon material.
    oxynitride         boolean  [mat]
        Select oxynitride material.
    aluminum           boolean  [mat]
        Select aluminum material.
    photoresist        boolean  [mat]
        Select photoresist material.
    imagetool          string  
        filename for Imagetool output
    x.min              float    (default=-10000.0)
        minimum x value for plots
    x.max              float    (default=10000.0)
        maximum x value for plots
    y.min              float    (default=-10000.0)
        minimum y value for plots
    y.max              float    (default=10000.0)
        maximum y value for plots
    z.min              float    (default=-10000.0)
        minimum z value for plotx
    z.max              float    (default=10000.0)
        maximum z value for plots
    mac                boolean  (default=f)
        output for a Macintosh-II
    clear              boolean  (default=f)
        clear counter
    count              boolean  (default=f)
        increment counter
    simpl              string  
        filename for SIMPL-2 output
    header             string  
        header file for SIMPL-2
