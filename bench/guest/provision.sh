#!/usr/bin/env bash
# Install the packages the TGOS bench needs on the machine under test (run as root; Fedora / Fedora-Atomic based).
# Idempotent. Never upgrades the kernel (the bench must measure the kernel that is being validated).
#   provision.sh            -> dnf install (classic Fedora, e.g. the lab VM bench-fc45)
#   provision.sh --check    -> only report which bench tools are present (works on any machine, incl. bootc images
#                              where packages come with the image or via `rpm-ostree install`/toolbox instead)
# Prints one JSON line "TGOS-PROVISION {...}" with the tool inventory at the end.
set -uo pipefail
CHECK_ONLY=0; [[ "${1:-}" == --check ]] && CHECK_ONLY=1

PKGS=(
  # CPU / memory / syscall / storage / latency / stability
  stress-ng sysbench 7zip fio perf realtime-tests jq python3 strace kexec-tools keyutils mokutil tpm2-tools msr-tools
  # Fedora splits fio's I/O engines into subpackages; the bench uses libaio in every mode (lab finding M7: without
  # fio-engine-libaio every storage test failed with 'engine libaio not loadable')
  fio-engine-libaio
  # graphics: Mesa software Vulkan (lavapipe) + GL (llvmpipe), info tools, headless X server, benchmarks, frame-time logger
  mesa-vulkan-drivers mesa-dri-drivers vulkan-loader vulkan-tools glx-utils egl-utils xorg-x11-server-Xvfb
  vkmark glmark2 mangohud
  # Direct3D -> Vulkan: Wine (+ Wine's vkd3d for D3D12), DXVK as packaged by Fedora, mingw-w64 to build the tests.
  # Fedora splits DXVK per API; install the whole set: wine-dxvk-dxgi without wine-dxvk-d3d10 breaks D3D10
  # (Wine's d3d10core calls DXGID3D10CreateDevice, which DXVK's dxgi does not implement) - lab finding M7.
  wine wine-dxvk wine-dxvk-dxgi wine-dxvk-d3d9 wine-dxvk-d3d10 mingw64-gcc mingw64-headers mingw64-crt
  # tgos CLI runtime (lab/deploy-tgos.sh)
  python3-cryptography python3-pyyaml
)

if [[ "$CHECK_ONLY" == 0 ]]; then
  if [[ -e /run/ostree-booted ]]; then
    echo "ostree/bootc system: not installing packages (use --check; layer tools with toolbox or rpm-ostree)" >&2
  else
    avail=()
    for p in "${PKGS[@]}"; do
      if rpm -q "$p" >/dev/null 2>&1; then continue; fi
      avail+=("$p")
    done
    if [[ ${#avail[@]} -gt 0 ]]; then
      echo "installing: ${avail[*]}" >&2
      # --skip-unavailable: a missing package is reported by the inventory below instead of aborting everything.
      # Exclude only kernel *packages* (not e.g. kernel-srpm-macros, which mingw-filesystem needs) - lab finding.
      dnf -y -q install --setopt=install_weak_deps=False --skip-unavailable \
        --exclude=kernel,kernel-core,kernel-modules,kernel-modules-core,kernel-modules-extra,kernel-uki-virt \
        "${avail[@]}" >&2 \
        || echo "dnf reported an error (see above); continuing with what is installed" >&2
    fi
  fi
fi

missing=(); present=()
for p in "${PKGS[@]}"; do
  if rpm -q "$p" >/dev/null 2>&1; then present+=("$(rpm -q --qf '%{NAME}-%{VERSION}-%{RELEASE}' "$p")"); else missing+=("$p"); fi
done
tools=(stress-ng sysbench 7z fio perf cyclictest vulkaninfo glxinfo eglinfo Xvfb vkmark glmark2 mangohud wine
       x86_64-w64-mingw32-gcc kexec tpm2_pcrread rdmsr)
have=(); lack=()
for t in "${tools[@]}"; do if command -v "$t" >/dev/null 2>&1; then have+=("$t"); else lack+=("$t"); fi; done
python3 - "$(printf '%s\n' "${present[@]}")" "$(printf '%s\n' "${missing[@]}")" "$(printf '%s\n' "${have[@]}")" \
  "$(printf '%s\n' "${lack[@]}")" <<'EOF'
import json, sys
split = lambda s: [x for x in s.splitlines() if x]
print("TGOS-PROVISION " + json.dumps({"packages_present": split(sys.argv[1]), "packages_missing": split(sys.argv[2]),
                                      "tools_present": split(sys.argv[3]), "tools_missing": split(sys.argv[4])}))
EOF
