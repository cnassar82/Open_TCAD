# Open TCAD (v0.4) container image
#
# Multi-stage Ubuntu 24.04 build:
#   - builder: compiles SUPREM-IV (with geometry core, AMD, UMFPACK, OpenBLAS) and Genius
#              (PETSc, OpenMPI, CGNS, native .vtu writer) into /opt/open-tcad
#   - runtime: lean runtime image serving Open TCAD Wafer Fab (tcad-fab, browser GUI on :8765)
#              by default, plus the legacy Tk Workbench via noVNC (:6080) or X11 forwarding.
#
# Build:
#   docker build -t open-tcad:latest .
#
# Run Open TCAD Wafer Fab (default — native browser GUI, no VNC needed):
#   docker run --rm -p 8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest
#   # then open the http://localhost:8765/fab.html#t=... URL printed in the terminal
#
# Run legacy Tk Workbench in browser (noVNC):
#   docker run --rm -p 6080:6080 -p 8765:8765 -v "$HOME/tcad_projects:/work" \
#              ghcr.io/cnassar82/open_tcad:latest workbench
#   # then open http://localhost:6080/vnc.html?autoconnect=1&resize=scale
#
# Run legacy Tk Workbench with native X11 on Linux:
#   docker run --rm -e DISPLAY="$DISPLAY" -v /tmp/.X11-unix:/tmp/.X11-unix \
#              -p 8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest

FROM ubuntu:24.04 AS builder

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gfortran cmake flex bison ca-certificates \
        libsuitesparse-dev libopenblas-dev libopenmpi-dev openmpi-bin \
        libpetsc-real-dev libcgns-dev libhdf5-openmpi-dev \
        python3 python3-venv python3-tk python3-dev \
        poppler-utils xdg-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
COPY . /src

ARG JOBS=4
RUN ./install.sh \
        --prefix /opt/open-tcad \
        --projects /work \
        --jobs "${JOBS}" \
        --deps skip \
        --no-desktop \
        --no-selftest

FROM ubuntu:24.04 AS runtime

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-tk git \
        libgfortran5 libgomp1 libsuitesparse-dev libopenblas-dev \
        openmpi-bin libpetsc-real-dev \
        libcgns-dev libhdf5-openmpi-dev \
        poppler-utils xdg-utils fonts-dejavu-core \
        xvfb x11vnc openbox novnc websockify \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/open-tcad /opt/open-tcad
COPY packaging/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh

ENV OPEN_TCAD_PREFIX=/opt/open-tcad \
    PATH="/opt/open-tcad/bin:${PATH}" \
    OMPI_ALLOW_RUN_AS_ROOT=1 \
    OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1 \
    HWLOC_COMPONENTS=-gl \
    OMP_WAIT_POLICY=passive \
    OPENBLAS_NUM_THREADS=1 \
    OPEN_TCAD_WEBGL_HOST=0.0.0.0 \
    OPEN_TCAD_WEBGL_PORT=8765

# Verify the installed toolchain during image build.
RUN /opt/open-tcad/bin/tcad-selftest

WORKDIR /work
EXPOSE 6080 8765
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
