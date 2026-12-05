NAME
    plot.2d

SYNOPSIS
    Plot a 2D mesh, boundary, or contour visualization.

PARAMETERS
    x.min              float    (default=-1000.0)
        minimum x value for plots
    x.max              float    (default=1000.0)
        maximum x value for plots
    y.min              float    (default=-1000.0)
        minimum y value for plots
    y.max              float    (default=1000.0)
        maximum y value for plots
    newwin             switch   (default=1)
        how?
    normal             boolean  [newwin]
        Boolean option under `newwin`.
    zoom.in            boolean  [newwin]
        Boolean option under `newwin`.
    zoom.out           boolean  [newwin]
        Boolean option under `newwin`.
    pan                boolean  [newwin]
        Boolean option under `newwin`.
    line.grid          integer  (default=1)
        line type for grid lines
    line.bound         integer  (default=2)
        line type for boundary lines
    vornoi             boolean  (default=false)
        plot vornoi triangles
    diamonds           boolean  (default=false)
        plot diamonds
    stress             boolean  (default=false)
        Boolean parameter `stress`.
    flow               boolean  (default=false)
        Boolean parameter `flow`.
    vmax               float    (default=0)
        Float parameter `vmax`.
    vleng              float    (default=0)
        Float parameter `vleng`.
    boundary           boolean 
        material boundary
    grid               boolean 
        draw the grid
    clear              boolean  (default=true)
        clear the screen
    axis               boolean  (default=true)
        draw an axis
    fill               boolean  (default=false)
        fill the screen with plot
