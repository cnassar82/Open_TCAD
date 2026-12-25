# Open TCAD (v0.45) container image
#
# Multi-stage Ubuntu 24.04 build:
#   - builder: compiles SUPREM-IV (with geometry core, AMD, UMFPACK, OpenBLAS) and Genius
#              (PETSc, OpenMPI, CGNS, native .vtu writer) into /opt/open-tcad
#   - runtime: lean runtime image serving Open TCAD Wafer Fab (tcad-fab, browser GUI on :8765)
#
# Build:
#   docker build -t open-tcad:latest .
#
# Run Open TCAD Wafer Fab (127.0.0.1: reachable from this computer only):
#   docker run --rm -p 127.0.0.1:8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest
#   # then open the http://localhost:8765/fab.html#t=... URL printed in the terminal

FROM ubuntu:24.04 AS builder

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gfortran cmake flex bison ca-certificates \
        libsuitesparse-dev libopenblas-dev libopenmpi-dev openmpi-bin \
        libpetsc-real-dev libcgns-dev libhdf5-openmpi-dev \
        python3 python3-venv python3-dev \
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
        python3 python3-venv git \
        libgfortran5 libgomp1 libsuitesparse-dev libopenblas-dev \
        openmpi-bin libpetsc-real-dev \
        libcgns-dev libhdf5-openmpi-dev \
        poppler-utils xdg-utils fonts-dejavu-core \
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
EXPOSE 8765
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
