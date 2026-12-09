# The two Bazzite images that TGOS is built on, pinned by digest. Used by lab/release-build.sh and by the workflow on GitHub (the desktop one is also the default of image/Containerfile).
DESKTOP_BASE=ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d
NVIDIA_BASE="${NVIDIA_BASE:-ghcr.io/ublue-os/bazzite-nvidia-open@sha256:98a6a6a31670cbfa005866c6d6de2e768409dd7cb9db25f324b20cc55294fb89}"
