NAME
    option

SYNOPSIS
    Control interactive echoing, verbosity, and runtime diagnostic flags.

PARAMETERS
    terminal           string  
        terminal type
    plot.file          string  
        where output is to go if not the terminal
    file.save          string  
        file to copy plot to
    stop.save          boolean 
        quit saving and close save file
    on.save            boolean 
        restart saving after a pause
    off.save           boolean 
        turn off saving for a while
    verbose            switch   (default=2)
        the amount of output
    quiet              boolean  [verbose]
        Boolean option under `verbose`.
    normal             boolean  [verbose]
        Boolean option under `verbose`.
    chat               boolean  [verbose]
        Boolean option under `verbose`.
    barf               boolean  [verbose]
        Boolean option under `verbose`.
