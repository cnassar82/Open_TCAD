NAME
    remesh  [NEW in Open TCAD]

SYNOPSIS
    Rebuild or adapt the 2D mesh through the geometry core.

PARAMETERS
    material           switch   (default=1) [NEW]
        material regions to remesh
    silicon            boolean  [material] [NEW]
        Select silicon material.
    oxide              boolean  [material] [NEW]
        Select silicon dioxide (SiO2) material.
    all                boolean  [material] [NEW]
        Apply operation to the entire region/material.
