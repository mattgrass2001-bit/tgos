#!/usr/bin/bash
# r1 part C: in the REAL 0.1.1 image, what a systemd mask does to the TGOS protected-mode units, and who reads the
# hardening result. Runs inside the image (read-only use; the --rm container layer is discarded):
#   podman run --rm --pull=never --network=none -v <this dir>:/ev:ro localhost/tgos:dev2 bash /ev/r1_generator_in_image.sh
#   podman run --rm --pull=never --network=none -v <this dir>:/ev:ro localhost/tgos-nvidia:dev bash /ev/r1_generator_in_image.sh
set -u
echo "== image: $(. /usr/lib/os-release; echo "$PRETTY_NAME / VERSION=$VERSION") tgos=$(rpm -q --qf '%{VERSION}' tgos 2>/dev/null || grep -rhs TGOS_VERSION /usr/share/tgos /usr/lib/tgos 2>/dev/null | head -1)"
ls -l /usr/lib/systemd/system/sysinit.target.wants/ | grep tgos
echo
echo "== protected kargs shipped in kargs.d (they become the protected BLS entry)"
cat /usr/lib/bootc/kargs.d/10-tgos-protected.toml | grep -v '^#'
PROTECTED="$(python3 -c 'import tomllib;print(" ".join(tomllib.load(open("/usr/lib/bootc/kargs.d/10-tgos-protected.toml","rb"))["kargs"]))')"
echo
echo "== 1. measured variant: protected line + systemd.mask=... -> systemd-debug-generator (the generator PID 1 runs)"
G=$(mktemp -d)
mkdir -p $G/normal $G/early $G/late
SYSTEMD_PROC_CMDLINE="BOOT_IMAGE=/vmlinuz root=UUID=x rw $PROTECTED systemd.mask=tgos-protected-hardening.service systemd.mask=tgos-protected-sysctl.service" \
  /usr/lib/systemd/system-generators/systemd-debug-generator $G/normal $G/early $G/late
echo "generator rc=$?; generator.early output:"
(cd $G && find . -mindepth 1 -printf '%p -> %l\n')
echo
echo "== 2. unmeasured variant: root runs 'systemctl mask' (persistent /etc symlink, covered by no PCR)"
systemctl mask tgos-protected-hardening.service 2>&1
echo "is-enabled: $(systemctl is-enabled tgos-protected-hardening.service 2>&1)"
echo "still wanted by sysinit.target (static link in /usr): $(readlink /usr/lib/systemd/system/sysinit.target.wants/tgos-protected-hardening.service)"
echo "unit comment on this case:"; grep -n "only a mask can" /usr/lib/systemd/system/tgos-protected-hardening.service
echo
echo "== 3. who reads the hardening / sysctl results on the image (tgos status, the dashboard helper, the agent)?"
for f in protected-hardening.json protected-sysctl.json CapBnd usermodehelper; do
  printf '%-26s readers: ' "$f"
  grep -rlsF "$f" /usr/lib/tgos /usr/libexec/tgos /usr/bin/tgos* /usr/libexec/tgos-dashboard* /usr/lib/python3*/site-packages/tgos* 2>/dev/null \
    | grep -v -e '__pycache__' | tr '\n' ' '; echo
done
echo "tgos-protected-sysctl docstring claim:"; grep -n "read by the dashboard" /usr/libexec/tgos/tgos-protected-sysctl
