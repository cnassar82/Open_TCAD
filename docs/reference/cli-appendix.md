# Appendix: Direct Simulator Invocation

> **Note:** Open TCAD is designed to be used through **Open TCAD Workbench** (`tcad-workbench`). This short appendix is provided for scripting experts and CI pipelines that invoke the underlying simulator binaries directly.

## Running SUPREM-IV

An installation under `PREFIX` provides a self-contained wrapper `PREFIX/bin/suprem4` that configures `SUP4KEYFILE`, `SUP4MODELRC`, `SUP4IMPDATA`, `SUP4MANDIR`, and `SUPREM4_GEOMETRY_CORE=1`:

```bash
"$PREFIX/bin/suprem4" < my_deck.in
```

Interactive online help inside SUPREM-IV uses the generated `help/` pages:

```bash
printf 'man diffuse\nquit\n' | "$PREFIX/bin/suprem4"
```

## Running Genius

Set `GENIUS_DIR` to the Genius prefix containing `lib/` (`$PREFIX/lib/genius`):

```bash
GENIUS_DIR="$PREFIX/lib/genius" HWLOC_COMPONENTS=-gl OMP_NUM_THREADS=1 \
    "$PREFIX/lib/genius/bin/genius.LINUX" -i my_device.inp
```

## Installation Self-Test

To verify an installed prefix non-interactively (1D SUPREM-IV p-n junction, AdvCmos mask rendering, and Genius diode + `.vtu` verification):

```bash
"$PREFIX/bin/tcad-selftest"
```
