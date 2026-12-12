# Installation

Open TCAD is centered on the **Open TCAD Workbench** (`tcad-workbench`). Choose one of the three installation paths below.

## Option 1: Docker (Any OS, Browser GUI)

Build and launch the container:

```bash
docker build -t open-tcad:0.1 .
docker run --rm -p 6080:6080 -v "$PWD:/work" open-tcad:0.1
```

Open `http://localhost:6080/vnc.html?autoconnect=1&resize=scale` in your browser to use the workbench with no local X server required.

On Linux, you can forward your native X11 display instead:

```bash
xhost +local:docker
docker run --rm -e DISPLAY="$DISPLAY" -v /tmp/.X11-unix:/tmp/.X11-unix \
    -v "$PWD:/work" open-tcad:0.1
```

## Option 2: Automated Source Install (`install.sh`)

Supported distributions: **Ubuntu 24.04 / 26.04**, **Debian 12+**, and **Fedora 41+**.

```bash
git clone https://github.com/cnassar82/Open_TCAD.git
cd Open_TCAD
./install.sh --prefix "$HOME/open-tcad" --deps install
```

`install.sh` installs system packages, compiles 64-bit SUPREM-IV and Genius (with the native `.vtu` writer), creates `PREFIX/venv`, installs the desktop application entry (**Open TCAD Workbench**), and runs `tcad-selftest` to verify the full toolchain.

Start the workbench from your application menu (**Open TCAD Workbench**) or via:

```bash
~/open-tcad/bin/tcad-workbench
```

### Installer Options

| Option | Description |
|---|---|
| `--prefix DIR` | Installation prefix (default: `~/open-tcad`) |
| `--jobs N` | Parallel build jobs (default: CPU count) |
| `--deps print\|install\|skip` | Show package command, install packages, or skip |
| `--no-genius` | Build SUPREM-IV and Workbench only |
| `--no-workbench` | Build simulators only |
| `--with-vtk DIR` | Link Genius against an existing VTK 5.x tree |
| `--python PYTHON` | Base the workbench's venv on this Python. By default the installer picks `python3` or `/usr/bin/python3`, whichever has a Tk with Xft fonts and venv support (Anaconda's Tk has no Xft, so its text is blurry) |
| `--no-desktop` | Skip installing `~/.local/share/applications/open-tcad.desktop` |
| `--no-selftest` | Skip the post-install check |

## Option 3: Manual Build

See [INSTALL.md](https://github.com/cnassar82/Open_TCAD/blob/release/v0.15/INSTALL.md) in the repository root for the exact per-distribution package lists and step-by-step manual build commands.

## Troubleshooting Installation

- **PETSc not detected:** Set `PETSC_DIR` to the directory containing `include/petscversion.h` (for example `/usr/lib/petscdir/petsc3.24/x86_64-linux-gnu-real` on Ubuntu) and rerun `./install.sh`.
- **HiDPI / Tk scaling:** Open **Settings** in the workbench to adjust UI scaling, or launch with `TCAD_UI_SCALE=1.25`. Use a system Python built with Xft-enabled Tk (`python3-tk`).
- **Optional ParaView:** The workbench includes a built-in structure viewer. ParaView is optional and can be downloaded separately from [paraview.org](https://www.paraview.org/download/).
