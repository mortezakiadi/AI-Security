# Sandbox host image: a small Linux system with gVisor's runsc installed and a
# root file system for the sandboxed programs. It stands in for a Linux server
# that has runsc installed. python3 (Debian's) runs the small runner script.
#
# Build (from the repo root):
#   docker build -t aisec-gvisor-host:20261231 projects/04-sandboxed-code-runner/docker

# Stage 1: the root file system the sandboxed code sees (Python 3.12 on Alpine).
FROM python:3.12-alpine AS rootfs

# Stage 2: the host with runsc.
FROM debian:bookworm-slim
ARG GVISOR_RELEASE=20261231
ARG GVISOR_ARCH=aarch64
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates bzip2 python3 \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp/gvisor
RUN url="https://storage.googleapis.com/gvisor/releases/release/${GVISOR_RELEASE}/${GVISOR_ARCH}" \
 && curl -fsSLO "${url}/gvisor.tar.bz2" \
 && curl -fsSLO "${url}/gvisor.tar.bz2.sha512" \
 && sha512sum -c gvisor.tar.bz2.sha512 \
 && tar -xjf gvisor.tar.bz2 \
 && install -m 0755 runsc /usr/local/bin/runsc \
 && cp -r gvisor-bin /usr/local/bin/gvisor-bin \
 && cd / && rm -rf /tmp/gvisor \
 && runsc --version
COPY --from=rootfs / /sandbox/rootfs
WORKDIR /
