NAME
    profile

SYNOPSIS
    Read an external 1D doping profile file into the structure.

PARAMETERS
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
    interstitial       boolean  [impurity]
        Select silicon self-interstitials.
    i311               boolean  [impurity] [NEW]
        Boolean option under `impurity`.
    vacancy            boolean  [impurity]
        Select silicon vacancies.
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
    infile             string  
        Input filename.
    offset             float   
        the amount of displacement added to the data
