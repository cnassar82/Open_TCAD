NAME
    regrid  [NEW in Open TCAD]

SYNOPSIS
    Adaptively refine or coarsen the mesh using solution gradients or geometry-core remeshing.

PARAMETERS
    hmax               float    (default=0.5) [NEW]
        largest element size (um)
    scale              float    (default=1.0) [NEW]
        multiplies the current element sizes
    decades            float    (default=0.25) [NEW]
        max dopant change per element (log10)
    coarsen            float    (default=0.0) [NEW]
        max growth factor in flat silicon (0: off)
    hgrad              float    (default=1.3) [NEW]
        max size ratio of neighbouring elements
    hmin               float    (default=0.0) [NEW]
        Float parameter `hmin`.
