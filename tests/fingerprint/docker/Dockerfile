# syntax=docker/dockerfile:1
# Base Docker image for C++ ASan harness and building/running Chromium 148 (Linux amd64).
#
# Build (BuildKit disabled avoids registry-mirror 401 issues on some Docker setups):
#   DOCKER_BUILDKIT=0 docker build --pull=false -t fp-chromium-build:rt tests/fingerprint/docker
#
# Chromium's own Clang 23, Rust toolchain (1.95-dev nightly w/ libclang.so.23), and
# Node.js are NOT baked into this image; download them into a Docker volume with
# setup_toolchains.sh so versions match chromium DEPS exactly.

ARG BASE_IMAGE=python:3.10-slim-bookworm
FROM ${BASE_IMAGE}

ARG APT_MIRROR=mirrors.aliyun.com
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    DEPOT_TOOLS_UPDATE=0 \
    VPYTHON_BYPASS="manually managed python not supported by chrome operations" \
    GCE_METADATA_TIMEOUT=0

# Use a reachable Debian mirror (override with --build-arg APT_MIRROR=deb.debian.org if outside CN)
RUN if [ -n "$APT_MIRROR" ]; then \
        sed -i "s|deb.debian.org|$APT_MIRROR|g" /etc/apt/sources.list.d/debian.sources; \
    fi \
    && apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        git curl wget ca-certificates xz-utils bzip2 patch quilt \
        python3 python3-pip ninja-build build-essential g++ clang llvm pkg-config \
        libclang-rt-14-dev gperf binutils \
        locales fontconfig procps \
        libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
        libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 \
        libcairo2 libx11-6 libxext6 libxcb1 libxshmfence1 libglib2.0-0 libgtk-3-0 \
        libdbus-1-3 libexpat1 libatspi2.0-0 libxkbfile1 libxi6 libxtst6 libxrender1 \
        libwayland-server0 libegl1 libgl1 libgles2 libx11-dev libxext-dev libxrender-dev \
        libxi-dev libxtst-dev libxss-dev libxrandr-dev libgbm-dev libudev-dev libdrm-dev \
        libpulse-dev libsnappy-dev libre2-dev libkrb5-dev libssl-dev libva-dev \
        libegl1-mesa-dev libgl1-mesa-dev libgles2-mesa-dev mesa-common-dev libglu1-mesa-dev \
        flex bison xutils-dev xvfb dbus-x11 x11-utils xdg-utils \
        fonts-liberation fonts-dejavu-core fonts-freefont-ttf \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
CMD ["bash"]
