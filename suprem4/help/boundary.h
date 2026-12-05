NAME
    boundary

SYNOPSIS
    Set boundary conditions along exposed or reflective edges of the structure.

PARAMETERS
    xlo                string  
        tag name
    xhi                string  
        tag name
    ylo                string  
        tag name
    yhi                string  
        tag name
    type               switch   (default=1)
        type of boundary condition
    reflecting         boolean  (default=f) [type]
        Boolean option under `type`.
    exposed            boolean  (default=f) [type]
        Boolean option under `type`.
    backside           boolean  (default=f) [type]
        Boolean option under `type`.
    code               integer  (default=-999)
        Integer parameter `code`.
