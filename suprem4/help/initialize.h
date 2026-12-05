NAME
    initialize

SYNOPSIS
    Initialize the simulation mesh, wafer orientation, and background doping (or read a structure file).

PARAMETERS
    infile             string  
        structure file for read
    conc               float   
        background concentration
    impurity           switch   (default=1)
        background doping type
    arsenic            boolean  [impurity]
        Select arsenic impurity.
    phosphorus         boolean  [impurity]
        Select phosphorus impurity.
    boron              boolean  [impurity]
        Select boron impurity.
    gallium            boolean  [impurity]
        Select gallium impurity.
    antimony           boolean  [impurity]
        Select antimony impurity.
    gold               boolean  [impurity]
        Select gold impurity.
    beryllium          boolean  [impurity]
        Select beryllium impurity.
    magnesium          boolean  [impurity]
        Select magnesium impurity.
    selenium           boolean  [impurity]
        Select selenium impurity.
    isilicon           boolean  [impurity]
        Select silicon self-implant species.
    tin                boolean  [impurity]
        Select tin impurity.
    germanium          boolean  [impurity]
        Select germanium impurity.
    zinc               boolean  [impurity]
        Select zinc impurity.
    carbon             boolean  [impurity]
        Select carbon impurity.
    generic            boolean  [impurity]
        Boolean option under `impurity`.
    orient             integer  (default=100)
        Substrate crystal orientation, default 100
    p.ori              integer  (default=110)
        Orientation of mask edges. Don't change this.
    line.data          boolean  (default=f)
        list locations of mesh lines?
    interval.r         float    (default=1.5)
        maximum interval ratio
    scale              float    (default=1.0)
        scale factor for incoming meshes
    flip.y             boolean  (default=false)
        invert the mesh
