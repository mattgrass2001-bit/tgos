#!/bin/bash
# Round 4 bootpath: fetch the upstream sources cited by the FF3-1/3/4/6/8 fixes, with a provenance log (URL, HTTP code,
# size, SHA-256). Text files only, never executed. Output dir: /srv/tgos-lab/r4-bootpath-b/src (lab-local, not the repo).
set -u
OUT=/srv/tgos-lab/r4-bootpath-b/src
mkdir -p "$OUT"
LOG=/srv/tgos-lab/repo/evidence/fixes/round4/bootpath/r4b/fetch_sources.log
: > "$LOG"
echo "fetched $(date -u +%FT%TZ)" >> "$LOG"
get() {  # name url
  local name="$1" url="$2"
  local code
  code=$(curl -sS -L --max-time 60 -o "$OUT/$name" -w '%{http_code}' "$url")
  printf '%s %s %s %s %s\n' "$code" "$(stat -c %s "$OUT/$name" 2>/dev/null)" "$(sha256sum "$OUT/$name" | cut -c1-64)" "$name" "$url" >> "$LOG"
}
SHIM=https://raw.githubusercontent.com/rhboot/shim/16.1
for f in mok.c shim.c pe.c MokManager.c fallback.c tpm.c include/tpm.h shim.h; do get "shim-16.1_$(echo $f | tr / _)" "$SHIM/$f"; done
K='https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain'
for f in init/main.c security/integrity/ima/ima_main.c security/integrity/ima/ima_init.c lib/string_helpers.c lib/string.c \
         crypto/hash_info.c lib/crypto/hash_info.c include/uapi/linux/hash_info.h drivers/cpufreq/acpi-cpufreq.c \
         drivers/gpu/drm/sysfb/simpledrm.c drivers/gpu/drm/tiny/simpledrm.c drivers/firmware/sysfb.c \
         include/linux/platform_device.h include/linux/device/driver.h kernel/kexec_core.c arch/x86/kernel/pci-dma.c \
         drivers/video/fbdev/efifb.c drivers/video/fbdev/vesafb.c drivers/cpufreq/amd-pstate.c drivers/cpufreq/intel_pstate.c; do
  get "linux-v7.3.5_$(echo $f | tr / _)" "$K/$f?h=v7.3.5"
done
E=https://raw.githubusercontent.com/tianocore/edk2/edk2-stable202508
for f in SecurityPkg/Tcg/Tcg2Dxe/Tcg2Dxe.c MdeModulePkg/Library/UefiBootManagerLib/BmBoot.c \
         SecurityPkg/Library/DxeTpm2MeasureBootLib/DxeTpm2MeasureBootLib.c MdePkg/Include/IndustryStandard/UefiTcgPlatform.h \
         MdePkg/Include/Guid/DeviceAuthentication.h SecurityPkg/DeviceSecurity/SpdmSecurityLib/SpdmAuthentication.c \
         SecurityPkg/DeviceSecurity/SpdmSecurityLib/SpdmMeasurement.c SecurityPkg/DeviceSecurity/SpdmSecurityLib/SpdmSecurityLibInternal.h \
         SecurityPkg/SecurityPkg.dec MdePkg/MdePkg.dec; do
  get "edk2-stable202508_$(echo $f | tr / _)" "$E/$f"
done
O=https://raw.githubusercontent.com/ostreedev/ostree/v2026.4
for f in src/libostree/ostree-sysroot-deploy.c src/switchroot/ostree-prepare-root.c src/libostree/ostree-sysroot.c \
         src/libotcore/otcore-prepare-root.c src/libotcore/otcore.h; do
  get "ostree-v2026.4_$(echo $f | tr / _)" "$O/$f"
done
get pfp-1.06r52.pdf "https://trustedcomputinggroup.org/wp-content/uploads/TCG-PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub-3.pdf"
cat "$LOG"
