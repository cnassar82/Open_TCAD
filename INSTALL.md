# Installing Open TCAD

Open TCAD's GUI is **Open TCAD Wafer Fab** (`tcad-fab`), a browser interface for SUPREM-IV and Genius. Pick whichever of the four installation methods below fits your machine.

---

## Option 1: Docker (fastest, works on Linux, macOS, and Windows)

Pull and run the pre-built image from GitHub Container Registry (no compilation required):

```bash
docker run --rm -p 127.0.0.1:8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest
```

*(In Windows Command Prompt, use `"%USERPROFILE%\tcad_projects:/work"` instead of `"$HOME/tcad_projects:/work"`.)*

Open the `http://localhost:8765/fab.html#t=...` URL printed in the terminal.

For one-click launch (gets the newest image, waits until Wafer Fab is ready, and opens your browser):

- **Windows:** double-click `packaging/windows/run-docker.bat`
- **macOS:** double-click `packaging/macos/run-docker.command`
- **Linux:** run `./packaging/linux/run-docker.sh`
- **Docker Compose (any OS, from a repo checkout):** run `docker compose up` (projects go to `tcad_projects` in the checkout unless `TCAD_PROJECTS` is set)

Good to know:

- **Your projects** are in `tcad_projects` in your home folder and outlive the container. The programs run as that folder's owner, so the files stay yours. On Linux, create the folder first (`mkdir -p ~/tcad_projects`): if Docker has to create it, it belongs to root.
- **Updating:** the launchers get the newest image at every start. With the plain command, run `docker pull ghcr.io/cnassar82/open_tcad:latest` first.
- **Macs with Apple Silicon:** the image is x86-64 and runs emulated, so it is slower. The launcher asks for it; with the plain command, add `--platform linux/amd64` after `docker run`.
- **Memory:** on Windows and macOS, Docker Desktop's memory limit applies. The nanosheet example needs up to 2.6 GB for each device running at the same time.

To build locally instead of pulling the pre-built image:

```bash
docker build -t open-tcad:latest .
docker run --rm -p 127.0.0.1:8765:8765 -v "$HOME/tcad_projects:/work" open-tcad:latest
```

---

## Option 2: Windows 10/11 via WSL2

Windows 10/11 users with WSL2 can run Open TCAD at full native Linux CPU speed:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\install-wsl2.ps1
```

This script checks WSL2/Ubuntu, runs `install.sh` inside WSL2 (including OpenBLAS), and creates **Open TCAD Wafer Fab** shortcuts (it opens in your Windows browser) on your Desktop and Start Menu.

---

## Option 3: Automated Linux source install (`install.sh`)

Supported distributions: **Ubuntu 24.04 / 26.04**, **Debian 12+**, and **Fedora 41+**.

```bash
git clone https://github.com/cnassar82/Open_TCAD.git
cd Open_TCAD
./install.sh --prefix "$HOME/open-tcad" --deps install
```

What `install.sh` does:

1. Installs system build and runtime dependencies (use `--deps print` to review the package command first, or `--deps skip` if already installed).
2. Compiles **SUPREM-IV** (native 64-bit, geometry core, AMD ordering, UMFPACK finite-element solver) and installs its launcher and data files into `PREFIX/share/open-tcad/suprem4/`.
3. Compiles **Genius** against the distribution's PETSc, OpenMPI, and CGNS packages, using the built-in native `.vtu` writer (no VTK 5.8 build required).
4. Creates `PREFIX/venv` with the Python packages from `requirements.txt`, installs `PREFIX/bin/tcad-fab`, and registers the **Open TCAD Wafer Fab** desktop application entry (`~/.local/share/applications/open-tcad-fab.desktop`). A `tcad-workbench` launcher and menu entry left by an earlier version are removed.
5. Runs `tcad-selftest` to verify SUPREM-IV, mask-deck rendering, Genius and the Wafer Fab page end to end.

Useful flags:

| Flag | Purpose |
|---|---|
| `--prefix DIR` | Installation prefix (default: `~/open-tcad`) |
| `--projects DIR` | Persistent projects working directory (default: `~/tcad_projects`); preserved across reinstalls and upgrades |
| `--jobs N` | Parallel compile jobs (default: CPU core count) |
| `--deps print\|install\|skip` | Print package command, install automatically, or skip |
| `--no-genius` | Skip building Genius (process simulation only) |
| `--no-gui` | Install the simulators only: no Wafer Fab, Python venv or desktop entry |
| `--with-vtk DIR` | Link Genius against an existing VTK 5.x installation instead of the native `.vtu` writer |
| `--python PYTHON` | Base the Wafer Fab's venv on this Python. By default the installer picks `python3` or `/usr/bin/python3`, whichever has venv support |
| `--no-desktop` | Skip writing the `.desktop` launcher |
| `--no-selftest` | Skip the post-install verification run |
| `--update` | Reinstall everything but the simulators, without compiling (see below) |

After installation finishes, launch **Open TCAD Wafer Fab** (`tcad-fab`) from your desktop application menu or from a shell, optionally followed by a process deck:

```bash
~/open-tcad/bin/tcad-fab
```

### Updating without recompiling

After `git pull`, update an installation without building SUPREM-IV and Genius again:

```bash
./install.sh --update --prefix ~/open-tcad
```

It installs the new browser pages (Viewer and Wafer Fab), examples, docs, launchers and Python packages, keeps the installed SUPREM-IV and Genius builds, and runs the self-test. It warns if the pulled changes touch the simulators' sources or SUPREM-IV's data files (models, implant tables): those need a full `./install.sh`. Your projects folder is never touched; examples you already copied into it keep their old decks (the Wafer Fab's **Examples… → New copy** gives you the new one).

---

## Option 4: Manual build from source

### 1. System dependencies

**Ubuntu 24.04 / 26.04 or Debian 12:**

```bash
sudo apt-get update
sudo apt-get install -y \
    build-essential gfortran cmake flex bison libsuitesparse-dev libopenblas-dev \
    python3 python3-venv python3-dev \
    libopenmpi-dev openmpi-bin libpetsc-real-dev libcgns-dev \
    libhdf5-openmpi-dev poppler-utils xdg-utils
```

**Fedora 41+:**

```bash
sudo dnf install -y \
    gcc gcc-c++ gcc-gfortran make cmake flex bison suitesparse-devel openblas-devel \
    python3 python3-devel \
    openmpi-devel petsc-openmpi-devel cgnslib-devel \
    hdf5-openmpi-devel poppler-utils xdg-utils
```

### 2. Build SUPREM-IV

```bash
python3 suprem4/tools/build_native64.py --jobs "$(nproc)"
```

This compiles the geometry core (`suprem4/core`), the keyfile compiler (`keyread`), and the 64-bit `suprem4` binary, and links `suprem4/build/latest` to the result.

### 3. Build Genius

Find your PETSc directory (on Ubuntu/Debian: `/usr/lib/petscdir/petsc3.*/x86_64-linux-gnu-real`; on Fedora: `/usr/lib64/openmpi` or `$PETSC_DIR`):

```bash
cd Genius-TCAD-Open
python3 ./waf configure \
    --prefix="$HOME/open-tcad/lib/genius" \
    --with-petsc-dir="$PETSC_DIR" \
    --with-petsc-arch=. \
    --without-vtk
python3 ./waf build install -j"$(nproc)"
cd ..
```

### 4. Set up the Python environment

```bash
python3 -m venv --system-site-packages "$HOME/open-tcad/venv"
"$HOME/open-tcad/venv/bin/pip" install -r requirements.txt
# Launch Wafer Fab:
"$HOME/open-tcad/venv/bin/python" suprem_viewer/webapp/server.py --fab
```

The Wafer Fab finds simulators built in the checkout or installed in the prefix by itself; **Settings…** shows which it uses. To use others, set `TCAD_SUPREM4`, `TCAD_GENIUS` and `TCAD_GENIUS_DIR` before starting it.

---

## Troubleshooting

- **PETSc / OpenMPI mismatch:** On Debian/Ubuntu, ensure `libpetsc-real-dev` (real scalar build, not complex) is installed and matches your `openmpi` version. If `install.sh` cannot auto-detect PETSc, set `PETSC_DIR=/path/to/petsc` before running `./install.sh`.
- **Genius runtime MPI warnings in containers or headless sessions:** OpenMPI's hwloc OpenGL probe can warn when no GPU display is attached; the Wafer Fab sets `HWLOC_COMPONENTS=-gl` automatically.
- **Optional external 3D/2D visualization (ParaView):** The Wafer Fab includes a structure viewer for `.str` and `.vtu` files. If you also want to inspect Genius `.vtu` or `.cgns` meshes in ParaView, download ParaView separately from [paraview.org](https://www.paraview.org/download/) — it is not bundled with Open TCAD.
