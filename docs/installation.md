# Installation

Open TCAD's main GUI is **Open TCAD Wafer Fab** (`tcad-fab`), a browser interface for SUPREM-IV and Genius. The legacy Tk **Workbench** (`tcad-workbench`) is also included. Pick whichever installation method below fits your machine.

## Option 1: Docker (Windows, macOS, and Linux)

Run the pre-built image from GitHub Container Registry (no compilation needed):

```bash
docker run --rm -p 8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest
```

*(In Windows Command Prompt, use `"%USERPROFILE%\tcad_projects:/work"` instead of `"$HOME/tcad_projects:/work"`.)*

Open the `http://localhost:8765/fab.html#t=...` URL printed in the terminal. For one-click launch (pulls if needed, waits for the server, and opens your browser automatically), use `packaging/windows/run-docker.bat` (Windows), `packaging/macos/run-docker.command` (macOS), or `packaging/linux/run-docker.sh` (Linux) — or run `docker compose up` from a checkout. To build locally instead, run `docker build -t open-tcad:latest .`.

To run the legacy Tk Workbench via noVNC (`http://localhost:6080/vnc.html?autoconnect=1&resize=scale`), pass `-p 6080:6080` and append `workbench`:

```bash
docker run --rm -p 6080:6080 -p 8765:8765 -v "$HOME/tcad_projects:/work" \
    ghcr.io/cnassar82/open_tcad:latest workbench
```

On Linux, you can forward your native X11 display to the legacy Tk Workbench instead:

```bash
xhost +local:docker
docker run --rm -e DISPLAY="$DISPLAY" -v /tmp/.X11-unix:/tmp/.X11-unix \
    -p 8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest workbench
```

## Option 2: Windows 10/11 via WSL2 + WSLg

On Windows 10/11, run the PowerShell installer to set up Open TCAD inside WSL2 and add **Open TCAD Wafer Fab** (opens in your Windows browser) and **Open TCAD Workbench** (native WSLg window) shortcuts to your Desktop and Start Menu:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\install-wsl2.ps1
```

## Option 3: Automated Linux Source Install (`install.sh`)

Supported distributions: **Ubuntu 24.04 / 26.04**, **Debian 12+**, and **Fedora 41+**.

```bash
git clone https://github.com/cnassar82/Open_TCAD.git
cd Open_TCAD
./install.sh --prefix "$HOME/open-tcad" --deps install
```

`install.sh` installs system packages, compiles 64-bit SUPREM-IV and Genius (with the native `.vtu` writer), creates `PREFIX/venv`, installs the desktop application entries (**Open TCAD Wafer Fab** and **Open TCAD Workbench**), and runs `tcad-selftest` to verify the full toolchain.

Start **Open TCAD Wafer Fab** (`tcad-fab`) from your application menu or via:

```bash
~/open-tcad/bin/tcad-fab
```

You can also pass a process deck path as an argument. See the [Wafer Fab (`tcad-fab`) Guide](wafer-fab.md) for details. (`~/open-tcad/bin/tcad-workbench` launches the legacy Tk Workbench.)

### Updating without recompiling

After `git pull`, update an installation without building SUPREM-IV and Genius again:

```bash
./install.sh --update --prefix ~/open-tcad
```

It installs the new workbench, browser pages (Viewer and Wafer Fab), examples, docs, launchers and Python packages, keeps the installed SUPREM-IV and Genius builds, and runs the self-test. It warns if the pulled changes touch the simulators' sources or SUPREM-IV's data files (models, implant tables): those need a full `./install.sh`. Your projects folder is never touched; examples you already copied into it keep their old decks (the Wafer Fab's **Examples… → New copy** gives you the new one).

### Installer Options

| Option | Description |
|---|---|
| `--prefix DIR` | Installation prefix (default: `~/open-tcad`) |
| `--projects DIR` | Persistent projects folder (default: `~/tcad_projects`), preserved across updates |
| `--jobs N` | Parallel build jobs (default: CPU count) |
| `--deps print\|install\|skip` | Show package command, install packages, or skip |
| `--no-genius` | Build SUPREM-IV and GUIs only |
| `--no-workbench` | Build simulators only |
| `--with-vtk DIR` | Link Genius against an existing VTK 5.x tree |
| `--python PYTHON` | Base the venv on this Python. By default the installer picks `python3` or `/usr/bin/python3`, whichever has a Tk with Xft fonts and venv support (Anaconda's Tk has no Xft, so its text is blurry) |
| `--no-desktop` | Skip installing `~/.local/share/applications/open-tcad*.desktop` |
| `--no-selftest` | Skip the post-install check |
| `--update` | Reinstall everything but the simulators, without compiling (see above) |

## Option 4: Manual Build

See [INSTALL.md](https://github.com/cnassar82/Open_TCAD/blob/main/INSTALL.md) in the repository root for the exact per-distribution package lists (including `libopenblas-dev` / `openblas-devel`) and step-by-step manual build commands.

## Troubleshooting Installation

- **PETSc not detected:** Set `PETSC_DIR` to the directory containing `include/petscversion.h` (for example `/usr/lib/petscdir/petsc3.24/x86_64-linux-gnu-real` on Ubuntu) and rerun `./install.sh`.
- **HiDPI / Tk scaling:** Open **Settings** in the workbench to adjust UI scaling, or launch with `TCAD_UI_SCALE=1.25`. Use a system Python built with Xft-enabled Tk (`python3-tk`).
- **Optional ParaView:** The workbench includes a built-in structure viewer. ParaView is optional and can be downloaded separately from [paraview.org](https://www.paraview.org/download/).
