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
        smallest size the dopant refinement may reach (um, 0: the local finest)
    device             boolean  [NEW]
        device mesh: keep the geometry, add a structured silicon layer under thin gate dielectrics
    surf.first         float    (default=0.001) [NEW]
        device: depth of the first silicon row under the gate dielectric (um)
    surf.depth         float    (default=0.025) [NEW]
        device: depth of the structured silicon layer (um)
    dpsi               float    (default=0.0) [NEW]
        device: refine junctions to this equilibrium-potential step per element (V, 0: off)
