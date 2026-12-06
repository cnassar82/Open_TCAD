# Open TCAD (v0.1) container image
#
# Multi-stage Ubuntu 24.04 build:
#   - builder: compiles SUPREM-IV (with geometry core, AMD, UMFPACK) and Genius
#              (PETSc, OpenMPI, CGNS, native .vtu writer) into /opt/open-tcad
#   - runtime: lean runtime image serving the Workbench via browser (noVNC :6080)
#              or X11 forwarding on Linux.
#
# Build:
#   docker build -t open-tcad:0.1 .
#
# Run (browser, no X server needed):
#   docker run --rm -p 6080:6080 -v "$PWD:/work" open-tcad:0.1
#   # then open http://localhost:6080/vnc.html?autoconnect=1&resize=scale
#
# Run (native X11 on Linux):
#   docker run --rm -e DISPLAY="$DISPLAY" -v /tmp/.X11-unix:/tmp/.X11-unix \
#              -v "$PWD:/work" open-tcad:0.1

FROM ubuntu:24.04 AS builder

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gfortran cmake flex bison ca-certificates \
        libsuitesparse-dev libopenmpi-dev openmpi-bin \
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
        python3 python3-venv python3-tk \
        libgfortran5 libgomp1 libsuitesparse-dev \
        openmpi-bin libopenmpi3t64 libpetsc-real3.19t64 \
        libcgns3.4 libhdf5-openmpi-103-1t64 \
        poppler-utils fonts-dejavu-core \
        xvfb x11vnc openbox novnc websockify \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/open-tcad /opt/open-tcad
COPY packaging/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh

ENV OPEN_TCAD_PREFIX=/opt/open-tcad \
    PATH="/opt/open-tcad/bin:${PATH}" \
    OMPI_ALLOW_RUN_AS_ROOT=1 \
    OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1 \
    HWLOC_COMPONENTS=-gl

# Verify the installed toolchain during image build.
RUN /opt/open-tcad/bin/tcad-selftest

WORKDIR /work
EXPOSE 6080
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
