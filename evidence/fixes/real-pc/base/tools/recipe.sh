#!/usr/bin/env bash
# `ujust check-anticheat` in the new base with TGOS's recipes, with the real just. A container has no polkit and no bootloader: pkexec and rpm-ostree are stand-ins (T has their log).
# Runs in a container of the new base with the work tree at /repo.
set -uo pipefail
ok=0; bad=0
fact() { if [[ "$2" == "$3" ]]; then echo "  ok    $1: $2"; ok=$((ok + 1)); else echo "  WRONG $1: $2 (expected $3)"; bad=$((bad + 1)); fi; }
mkdir -p /w; export LOG=/w/log; : >$LOG; chmod 666 $LOG
printf '#!/bin/bash\necho "pkexec $*" >>/w/log\nexec "$@"\n' >/usr/bin/pkexec; chmod 755 /usr/bin/pkexec
LIST="rhgb quiet root=UUID=x rw lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 tgos.mode=protected"
printf '#!/bin/bash\necho "rpm-ostree $*" >>/w/log\n[[ "$*" == kargs ]] && echo "%s"\nexit 0\n' "$LIST" >/usr/bin/rpm-ostree; chmod 755 /usr/bin/rpm-ostree
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) $(just --version), Bazzite $(sed -n 's/^OSTREE_VERSION=//p' /usr/lib/os-release)"
run() { : >$LOG; echo "\$ ujust $*   (answer on the question, if there is one: y)"; out=$(echo y | ujust "$@" 2>&1); rc=$?; out=$(sed 's/\x1b\[[0-9;]*m//g' <<<"$out"); tail -"${SHOW:-9}" <<<"$out" | sed 's/^/  | /'; echo "  exit $rc; commands that change the boot entry: $(grep -c 'rpm-ostree kargs -' $LOG)"; grep 'rpm-ostree kargs -' $LOG | sed 's/^/  > /'; }

echo; echo "## 1. Bazzite's own recipe, as in the new base"
run check-anticheat --unset-kargs
fact "it takes lockdown=integrity away" "$(grep -c -- '--delete-if-present=lockdown=integrity' $LOG)" 1
echo; echo "## 2. with TGOS's recipes (60-custom.just)"
cp /repo/image/files/usr/share/ublue-os/just/60-custom.just /usr/share/ublue-os/just/60-custom.just
fact "ujust --show names TGOS's way" "$(ujust --show check-anticheat | grep -c 'ujust tgos-mode general')" 1
run check-anticheat --unset-kargs; fact "exit" "$rc" 1; fact "commands that were run as root" "$(wc -l <$LOG)" 0
run check-anticheat --set-kargs; fact "exit" "$rc" 1; fact "commands that were run as root" "$(wc -l <$LOG)" 0
run check-anticheat --something; fact "exit" "$rc" 2; fact "commands that were run as root" "$(wc -l <$LOG)" 0
echo; echo "## 3. without an option: Bazzite's check runs as before (its answers are those of this container, not of a PC)"
SHOW=45 run check-anticheat
fact "Bazzite's checks ran" "$(grep -cE '^\[(PASS|FAIL|SKIP)\]' <<<"$out")" 10
fact "commands that change the boot entry" "$(grep -c 'rpm-ostree kargs -' $LOG)" 0
echo; echo "## 4. the Portal's button runs the same command"; grep -n 'check-anticheat' /usr/share/yafti/yafti.yml
echo; echo "## 5. ujust --list shows it once"; ujust --list 2>/dev/null | grep -n 'check-anticheat'
fact "lines with the name" "$(ujust --list 2>/dev/null | grep -c 'check-anticheat')" 1
echo; echo "facts: $ok ok, $bad wrong"; [[ $bad == 0 ]] && echo "RESULT: PASS" || echo "RESULT: FAIL"
