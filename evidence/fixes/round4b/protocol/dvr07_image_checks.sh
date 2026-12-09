#!/usr/bin/env bash
# Round 4b protocol engineer, DV-R07: tgos-status.service ordered after plymouth-quit(-wait).service, against the REAL
# units and the real systemd (262) and plymouth binaries of the TGOS image localhost/tgos:dev2 (read-only inspection:
# podman run --rm --pull=never --network=none, the unit under test bind-mounted read-only over the shipped one).
#   1. the plymouth, display-manager and target units the ordering involves, who else names them, and which units come
#      after multi-user.target (the only thing ordered after the snapshot);
#   2. systemd's own resolved dependencies of tgos-status.service and plymouth-quit-wait.service, and the boot jobs;
#   3. can the boot deadlock? systemd-analyze verify of the whole boot transaction (graphical.target):
#      - the unit under test and the shipped one, as they are;
#      - with the RUNTIME dependency added as an ordering edge. `plymouth --wait` returns only when plymouthd has been
#        told to quit, by plymouth-quit.service (or, on other distributions, by the display manager). systemd does not
#        know that, so a unit that plymouth-quit.service waits for AND that waits for plymouth-quit-wait.service would hang
#        the boot without any "ordering cycle" message. The edge makes such a hang visible as a cycle;
#      - controls: a unit with a plain cycle, and a unit that deadlocks only through the runtime dependency. Both must be
#        reported (the second only with the edge), or the check proves nothing;
#   4. `plymouth --wait` with no plymouthd running (plymouth disabled: plymouth.enable=0, or plymouth-start skipped).
# usage (tgos-lab, root): bash dvr07_image_checks.sh
set -u
IMG=localhost/tgos:dev2
W=/srv/tgos-lab/r4b-protocol/dvr07
TREE=${TREE:-/srv/tgos-lab/r4b-protocol/tree}
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
rm -rf "$W"; mkdir -p "$W/new" "$W/old" "$W/cyclic" "$W/hang" "$W/edge" "$W/none"
(cd "$TREE" && TGOS_BIN=/usr/bin/tgos bash packaging/dashboard/install.sh "$W/new" >/dev/null)
(cd "$SNAP" && TGOS_BIN=/usr/bin/tgos bash packaging/dashboard/install.sh "$W/old" >/dev/null)
U=usr/lib/systemd/system/tgos-status.service
sed 's/^After=\(.*\)$/After=\1\nBefore=systemd-user-sessions.service/' "$W/new/$U" > "$W/cyclic/unit"
sed 's/^After=.*$/After=plymouth-quit-wait.service\nBefore=plymouth-quit.service/' "$W/new/$U" > "$W/hang/unit"
cp "$W/new/$U" "$W/new/unit"; cp "$W/old/$U" "$W/old/unit"
printf '[Unit]\nAfter=plymouth-quit.service display-manager.service\n' > "$W/edge/runtime-dependency.conf"
echo "# $(date -u +%FT%TZ) image $IMG ($(podman image inspect --format '{{.Id}}' $IMG | cut -c1-12))"
echo "# unit under test ($TREE, sha256 $(sha256sum "$TREE/packaging/dashboard/tgos-status.service" | cut -c1-16)): $(grep '^After=' "$W/new/unit")"
echo "# shipped in the image / pre-r4b: $(grep '^After=' "$W/old/unit")"

run() {   # run UNITFILE DROPINDIR COMMAND: the image with UNITFILE as tgos-status.service and DROPINDIR as plymouth-quit-wait's drop-ins
  local unit=$1 dropins=$2; shift 2
  timeout 300 podman run --rm --pull=never --network=none -v "$unit:/usr/lib/systemd/system/tgos-status.service:ro" \
    -v "$dropins:/etc/systemd/system/plymouth-quit-wait.service.d:ro" "$IMG" bash -c "$*" 2>&1
}

echo; echo "## 1. units in the image (comments dropped)"
run "$W/new/unit" "$W/none" 'rpm -q systemd plymouth plasma-login-manager 2>/dev/null | grep -v "not installed"; cd /usr/lib/systemd/system;
  for u in plymouth-start.service plymouth-quit.service plymouth-quit-wait.service systemd-user-sessions.service \
           plasmalogin.service multi-user.target graphical.target; do
    echo "== $u"; grep -E "^(After|Before|Wants|Requires|Conflicts|Condition[A-Za-z]*|ExecStart|Type|RemainAfterExit|TimeoutSec|DefaultDependencies|WantedBy)=" $u | sed "s/^/   /"
  done
  echo "== display-manager.service -> $(readlink -f /etc/systemd/system/display-manager.service)"
  echo "== static wants of multi-user.target (plymouth/tgos): $(ls multi-user.target.wants | grep -E "plymouth|tgos" | tr "\n" " ")"
  echo "== unit files naming tgos-status (other than itself and its preset): $(grep -rl tgos-status /usr/lib/systemd /etc/systemd 2>/dev/null | grep -v -e /tgos-status.service -e 80-tgos-dashboard.preset | tr "\n" " ")(end)"
  echo "== other units ordered after a plymouth quit unit:"; grep -rlE "^After=.*plymouth-quit" /usr/lib/systemd/system /etc/systemd/system 2>/dev/null | grep -v tgos-status | sed "s/^/   /"
  echo "== units ordered after multi-user.target or graphical.target (they start after the snapshot):"
  grep -rHE "^After=.*(multi-user|graphical)\.target" /usr/lib/systemd/system /etc/systemd/system 2>/dev/null | sed "s/^/   /" | sort -u'

echo; echo "## 2. systemd's resolved dependencies (systemd-analyze verify with debug dump) and the boot transaction"
run "$W/new/unit" "$W/none" 'SYSTEMD_LOG_LEVEL=debug systemd-analyze verify --man=no tgos-status.service 2>&1 |
  grep -E "^\s*(After|Before|Wants|Requires|WantedBy|RequiredBy): " | sed "s/^\s*/   tgos-status.service /"'
run "$W/new/unit" "$W/none" 'SYSTEMD_LOG_LEVEL=debug systemd-analyze verify --man=no plymouth-quit-wait.service 2>&1 |
  grep -E "^\s*(After|Before|Wants|Requires|WantedBy|RequiredBy): " | sed "s/^\s*/   plymouth-quit-wait.service /"'
echo "   -- jobs of the boot transaction (graphical.target) that involve tgos-status, plymouth and the targets:"
run "$W/new/unit" "$W/none" 'SYSTEMD_LOG_LEVEL=debug systemd-analyze verify --man=no graphical.target 2>&1 |
  grep -oE "Installed new job (tgos-status|plymouth-quit|plymouth-quit-wait|multi-user|graphical|plasmalogin|display-manager)\S*" | sed "s/^/   /"'

echo; echo "## 3. can the boot deadlock? ordering cycles in the boot transaction (graphical.target, multi-user.target, tgos-status.service)"
verify() {   # verify LABEL VARIANT DROPINS
  local out; out=$(run "$W/$2/unit" "$W/$3" 'systemd-analyze verify --man=no graphical.target multi-user.target tgos-status.service 2>&1; echo "exit=$?"')
  echo "   [$1] $(grep -c -i "found ordering cycle" <<<"$out") ordering cycle(s); systemd-analyze verify $(tail -1 <<<"$out")"
  grep -i "found ordering cycle" <<<"$out" | sort -u | head -2 | cut -c1-260 | sed 's/^/      /'
}
verify "unit under test" new none
verify "unit under test + runtime dependency (plymouth --wait ends after plymouth-quit/display manager)" new edge
verify "shipped unit" old none
verify "shipped unit + runtime dependency" old edge
verify "control: Before=systemd-user-sessions.service, a plain cycle" cyclic none
verify "control: After=plymouth-quit-wait Before=plymouth-quit, would hang at runtime" hang none
verify "control: After=plymouth-quit-wait Before=plymouth-quit + runtime dependency" hang edge

echo; echo "## 4. plymouth --wait with no plymouthd (what plymouth-quit-wait.service runs when plymouth is disabled)"
run "$W/new/unit" "$W/none" 'p=$(command -v plymouth); echo "   $p ($(rpm -qf $p))"; plymouth --ping; echo "   plymouth --ping exit $? (non-zero: no daemon)";
  s=$(date +%s%N); plymouth --wait; rc=$?; e=$(date +%s%N); echo "   plymouth --wait exit $rc after $(( (e - s) / 1000 )) us"'
rm -rf "$W"
