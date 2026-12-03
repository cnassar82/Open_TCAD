#!/usr/bin/env bash
# Start the Open TCAD Workbench with a Python whose Tk draws scalable (Xft) fonts.
# Some distributions of Python (Anaconda among them) ship a Tk without Xft, which
# only has small X11 bitmap fonts. Set TCAD_PYTHON to choose the interpreter, and
# TCAD_UI_SCALE (e.g. 1.5) to override the detected display scale.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$here")"

check='
import sys, tkinter as tk
from tkinter import font
import numpy, matplotlib
r = tk.Tk(); r.withdraw()
sys.exit(0 if any(n != n.lower() for n in font.families(r)) else 1)
'

candidates=()
[ -n "$TCAD_PYTHON" ] && candidates+=("$TCAD_PYTHON")
[ -x "$root/tmp/workbench-venv/bin/python" ] && candidates+=("$root/tmp/workbench-venv/bin/python")
candidates+=(python3 /usr/bin/python3)

for py in "${candidates[@]}"; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c "$check" 2>/dev/null; then
        exec "$py" "$here/app.py" "$@"
    fi
done

echo "No Python found with Tkinter (Xft fonts), NumPy and Matplotlib; using python3." >&2
echo "On Debian/Ubuntu: sudo apt install python3-tk python3-numpy python3-matplotlib" >&2
exec python3 "$here/app.py" "$@"
