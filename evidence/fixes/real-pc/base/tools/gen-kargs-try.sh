#!/usr/bin/bash
# image/build/gen-kargs.py in a container of the new base, with the base's own kargs.d and then with one more file that a later base could bring. The work tree is at /repo.
ok=0; bad=0
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: container of Bazzite $(sed -n "s/^OSTREE_VERSION=//p" /usr/lib/os-release), kernel modules $(ls /usr/lib/modules)"
echo "kargs.d of the base: $(ls /usr/lib/bootc/kargs.d)"; grep . /usr/lib/bootc/kargs.d/* | sed 's/^/  | /'
try() {  # try EXPECTED-STATUS WORDS
  local d; d=$(mktemp -d); cp /usr/lib/bootc/kargs.d/*.toml "$d"; [[ -z "$2" ]] || printf 'kargs = ["%s"]\n' "$2" >"$d/50-later.toml"
  out=$(python3 -B /repo/image/build/gen-kargs.py --conf /repo/data/protected-kargs.conf --modules /usr/lib/modules --out "$d/10-tgos-protected.toml" --report "$d/r.json" 2>&1); rc=$?
  echo; echo "one more file with: ${2:-(none)}"; tail -1 <<<"$out" | cut -c1-700 | sed 's/^/  | /'
  [[ -f "$d/10-tgos-protected.toml" ]]; made=$?; if [[ $rc == "$1" ]] && (( (rc == 0) == (made == 0) )); then echo "  ok    exit $rc"; ok=$((ok + 1)); else echo "  WRONG exit $rc (expected $1)"; bad=$((bad + 1)); fi
}
try 0 ""; try 0 "preempt=full splash"
for w in "mitigations=off" "lockdown=none" "iommu=pt" "amd_iommu=off" "sysctl.kernel.yama.ptrace-scope=0" "selinux=0" "init=/bin/bash" "systemd.unit=rescue.target" "module.sig_enforce=0"; do try 1 "$w"; done
echo; echo "facts: $ok ok, $bad wrong"; [[ $bad == 0 ]] && echo "RESULT: PASS" || echo "RESULT: FAIL"
