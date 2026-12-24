# Installation

Open TCAD's GUI is **Open TCAD Wafer Fab** (`tcad-fab`), a browser interface for SUPREM-IV and Genius. Pick whichever installation method below fits your machine.

## Option 1: Docker (Windows, macOS, and Linux)

Run the pre-built image from GitHub Container Registry (no compilation needed):

```bash
docker run --rm -p 127.0.0.1:8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest
```

*(In Windows Command Prompt, use `"%USERPROFILE%\tcad_projects:/work"` instead of `"$HOME/tcad_projects:/work"`.)*

Open the `http://localhost:8765/fab.html#t=...` URL printed in the terminal. For one-click launch (gets the newest image, waits for the server, and opens your browser), use `packaging/windows/run-docker.bat` (Windows), `packaging/macos/run-docker.command` (macOS), or `packaging/linux/run-docker.sh` (Linux) — or run `docker compose up` from a checkout. To build locally instead, run `docker build -t open-tcad:latest .`.

- **Your projects** are in `tcad_projects` in your home folder and outlive the container. The programs run as that folder's owner, so the files stay yours. On Linux, create the folder first (`mkdir -p ~/tcad_projects`): if Docker has to create it, it belongs to root.
- **Updating:** the launchers get the newest image at every start. With the plain command, run `docker pull ghcr.io/cnassar82/open_tcad:latest` first.
- **macOS blocks the launcher:** macOS stops scripts downloaded from the internet the first time. Double-click `run-docker.command` once, then open **System Settings → Privacy & Security** and click **Open Anyway**. A copy from `git clone` is not blocked.
- **Macs with Apple Silicon:** the image is x86-64 and runs emulated, so it is slower. The launcher asks for it; with the plain command, add `--platform linux/amd64` after `docker run`.
- **What is tested on a Mac:** the launcher and one example in the page, on an Intel Mac with macOS 15 and Docker Engine. Apple Silicon and Docker Desktop on a Mac have not been tested; please report what you find.
- **Memory:** on Windows and macOS, Docker Desktop's memory limit applies. The nanosheet example needs up to 2.6 GB for each device running at the same time.

## Option 2: Windows 10/11 via WSL2

On Windows 10/11, run the PowerShell installer to set up Open TCAD inside WSL2 and add **Open TCAD Wafer Fab** shortcuts (it opens in your Windows browser) to your Desktop and Start Menu:

```powershell
irm https://raw.githubusercontent.com/cnassar82/Open_TCAD/main/packaging/windows/install-wsl2.ps1 | iex
```

From a source checkout, run `powershell -ExecutionPolicy Bypass -File packaging\windows\install-wsl2.ps1` instead. If WSL2 has no Ubuntu yet, the script installs it and stops: restart Windows if it asks for that, choose the Linux user name, and run the command again. The build takes about 15 minutes on four cores.

## Option 3: Automated Linux Source Install (`install.sh`)

Supported distributions: **Ubuntu 24.04 / 26.04**, **Debian 12+**, and **Fedora 41+**.

```bash
git clone https://github.com/cnassar82/Open_TCAD.git
cd Open_TCAD
./install.sh --prefix "$HOME/open-tcad" --deps install
```

`install.sh` installs system packages, compiles 64-bit SUPREM-IV and Genius (with the native `.vtu` writer), creates `PREFIX/venv`, installs the desktop application entry, and runs `tcad-selftest` to verify the full toolchain.

Start **Open TCAD Wafer Fab** (`tcad-fab`) from your application menu or via:

```bash
~/open-tcad/bin/tcad-fab
```

You can also pass a process deck path as an argument. See the [Wafer Fab (`tcad-fab`) Guide](wafer-fab.md) for details.

### Updating without recompiling

After `git pull`, update an installation without building SUPREM-IV and Genius again:

```bash
./install.sh --update --prefix ~/open-tcad
```

It installs the new browser pages (Viewer and Wafer Fab), examples, docs, launchers and Python packages, keeps the installed SUPREM-IV and Genius builds, and runs the self-test. It warns if the pulled changes touch the simulators' sources or SUPREM-IV's data files (models, implant tables): those need a full `./install.sh`. Your projects folder is never touched; examples you already copied into it keep their old decks (the Wafer Fab's **Examples… → New copy** gives you the new one).

### Installer Options

| Option | Description |
|---|---|
| `--prefix DIR` | Installation prefix (default: `~/open-tcad`) |
| `--projects DIR` | Persistent projects folder (default: `~/tcad_projects`), preserved across updates |
| `--jobs N` | Parallel build jobs (default: CPU count) |
| `--deps print\|install\|skip` | Show package command, install packages, or skip |
| `--no-genius` | Build SUPREM-IV and the Wafer Fab only |
| `--no-gui` | Build the simulators only |
| `--with-vtk DIR` | Link Genius against an existing VTK 5.x tree |
| `--python PYTHON` | Base the venv on this Python. By default the installer picks `python3` or `/usr/bin/python3`, whichever has venv support |
| `--no-desktop` | Skip installing `~/.local/share/applications/open-tcad*.desktop` |
| `--no-selftest` | Skip the post-install check |
| `--update` | Reinstall everything but the simulators, without compiling (see above) |

## Option 4: Manual Build

See [INSTALL.md](https://github.com/cnassar82/Open_TCAD/blob/main/INSTALL.md) in the repository root for the exact per-distribution package lists (including `libopenblas-dev` / `openblas-devel`) and step-by-step manual build commands.

## Troubleshooting Installation

- **PETSc not detected:** Set `PETSC_DIR` to the directory containing `include/petscversion.h` (for example `/usr/lib/petscdir/petsc3.24/x86_64-linux-gnu-real` on Ubuntu) and rerun `./install.sh`.
- **Optional ParaView:** The Wafer Fab includes a structure viewer. ParaView is optional and can be downloaded separately from [paraview.org](https://www.paraview.org/download/).
