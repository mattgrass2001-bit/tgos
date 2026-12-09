#!/usr/bin/bash
# r3 (image part): after boot, who re-applies sysctl.d over the MEASURED sysctl.* values, and does
# tgos-protected-sysctl follow? Runs inside the image (read-only use; --rm container):
#   podman run --rm --pull=never --network=none -v <this dir>:/ev:ro localhost/tgos:dev2 bash /ev/r3_sysctl_rerun_in_image.sh
# ROUND 4 COPY (image engineer), unchanged except this note. Run with the round-4 unit and the drop-in the round-4
# tgos-protected-sysctl writes, both bind-mounted read-only (installed copies from image-container-checks.sh):
#   C=/srv/tgos-lab/fix4-image/r2/container-checks
#   podman run --rm --pull=never --network=none -v <this dir>:/ev:ro \
#     -v $C/files/usr/lib/systemd/system/tgos-protected-sysctl.service:/usr/lib/systemd/system/tgos-protected-sysctl.service:ro \
#     -v $C/99-tgos-protected.conf:/run/sysctl.d/99-tgos-protected.conf:ro localhost/tgos:dev2 bash /ev/r3_sysctl_rerun_in_image.sh
set -u
KEYS='kernel\.yama\.ptrace_scope|kernel\.kptr_restrict|kernel\.dmesg_restrict|kernel\.unprivileged_bpf_disabled|kernel\.perf_event_paranoid|kernel\.kexec_load_disabled|dev\.tty\.ldisc_autoload'
echo "== 1. sysctl.d assignments to the measured keys (what 'systemctl restart systemd-sysctl' / 'sysctl --system' apply)"
/usr/lib/systemd/systemd-sysctl --cat-config 2>&1 | grep -nE "^# /|^[[:space:]]*-?($KEYS)[[:space:]]*=" | grep -B1 -E "=" | grep -v "^--"
echo
echo "== 2. tgos-protected-sysctl.service: is it tied to systemd-sysctl.service (PartOf/BindsTo/PropagatesReloadTo)?"
grep -nE '^(After|Before|PartOf|BindsTo|Requires|Wants|ReloadPropagatedFrom|PropagatesReloadTo|RemainAfterExit|Type)=' /usr/lib/systemd/system/tgos-protected-sysctl.service
grep -nE '^(PartOf|BindsTo|PropagatesReloadTo|Upholds|Wants)=' /usr/lib/systemd/system/systemd-sysctl.service || echo "(systemd-sysctl.service names no TGOS unit)"
ls /usr/lib/systemd/system/systemd-sysctl.service.d /etc/systemd/system/systemd-sysctl.service.d 2>/dev/null || echo "(no systemd-sysctl.service drop-ins)"
echo
echo "== 3. image recipes / scripts that re-run systemd-sysctl or write sysctl.d at runtime"
grep -rnE 'systemctl (re)?start systemd-sysctl|restart systemd-sysctl|sysctl --system|sysctl -p|/etc/sysctl\.d/' \
  /usr/share/ublue-os/just /usr/libexec /usr/bin 2>/dev/null | grep -v -e '\.pyc' | cut -c1-220
echo
echo "== 3b. the Bazzite reisub recipe in full"
awk '/^#? ?\[group|^[a-z-]+.*:$/ {p=0} /reisub|sysrq/ {p=1} p' /usr/share/ublue-os/just/80-bazzite.just 2>/dev/null | head -40
echo
echo "== 4. tuned (tuned-ppd backs power-profiles-daemon's D-Bus API, which polkit lets the active user switch)"
grep -nE '^\s*reapply_sysctl' /etc/tuned/tuned-main.conf
for p in /usr/lib/tuned/profiles/*bazzite*/tuned.conf /usr/lib/tuned/*bazzite*/tuned.conf; do
  [ -f "$p" ] || continue
  hits=$(grep -nE "^\s*($KEYS)\s*=" "$p"); echo "$p: ${hits:-no measured key set}"
done
grep -rhE 'SYSCTL_CONFIG_DIRS|/usr/lib/sysctl\.d' /usr/lib/python3*/site-packages/tuned/plugins/plugin_sysctl.py 2>/dev/null | head -3
echo
echo "== 5. units in the image that run sysctl at runtime"
grep -lE 'ExecStart.*(sysctl|/proc/sys)' /usr/lib/systemd/system/*.service 2>/dev/null
