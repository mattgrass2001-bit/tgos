#!/usr/bin/env bash
# Real Proton on a TGOS image, as installed (VIRTUAL lab, no GPU, no Steam account).
#
#   lab/proton-test.sh VM OUTDIR        VM: a running TGOS image (lab/vm-start.sh); OUTDIR receives <mode>.json, <mode>.txt and logs
#
# Builds the Direct3D test programs (bench/dx/*.c) in the lab, runs them in the guest with umu-launcher, which Bazzite ships, under a Wayland
# compositor without a screen (cage), and fetches the results: bench/guest/proton_dx.py says what is tested and what counts as a pass. The first run
# downloads GE-Proton and Valve's Steam Linux Runtime in the guest. Also records what root can open of the kernel's memory in this boot mode,
# and the denials in the kernel log since the boot.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need x86_64-w64-mingw32-gcc
VM="${1:?usage: proton-test.sh VM OUTDIR}"; OUT="${2:?usage: proton-test.sh VM OUTDIR}"
mkdir -p "$OUT"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
B="$LAB_ROOT/proton-dx"; rm -rf "$B"; mkdir -p "$B"
"$REPO/bench/guest/dx_build.sh" "$REPO/bench/dx" "$B/exes" >"$B/build.txt" || { cat "$B/build.txt"; die "the test programs did not build"; }
cp "$REPO/bench/guest/proton_dx.py" "$B/"
tar -C "$B" -cf - . | gssh 'rm -rf ~/proton-dx; mkdir -p ~/proton-dx; tar -C ~/proton-dx -xf -'
MODE=$(gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline | cut -d= -f2'); [[ -n "$MODE" ]] || MODE=unmarked
{
  echo "# Proton test on $VM, mode $MODE, $(date -Is) (VIRTUAL lab: software rendering, no GPU)"; cat "$B/build.txt"
  gssh "grep -E '^(PRETTY_NAME|IMAGE_VERSION)=' /etc/os-release; cat /proc/cmdline"
  gssh "cd ~/proton-dx; export XDG_RUNTIME_DIR=/run/user/\$(id -u) WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
        timeout 1700 dbus-run-session cage -- python3 proton_dx.py --exes ~/proton-dx/exes --out ~/proton-dx/$MODE.json 2>~/proton-dx/$MODE-stderr.txt" || true
  echo "--- kernel memory as root in this mode"
  gssh 'sudo python3 -I -' <<'EOF'
import os
print("CapBnd", next(l.split()[1] for l in open("/proc/self/status") if l.startswith("CapBnd")), "| lockdown", open("/sys/kernel/security/lockdown").read().strip())
for p in ("/proc/kcore", "/dev/mem", "/dev/port"):
    try:
        os.close(os.open(p, os.O_RDONLY)); print(p, "can be opened")
    except OSError as e:
        print(p, "refused:", e.strerror)
EOF
  echo "--- denials in the kernel log and the audit log of this boot (lines about the test programs, Proton, or user namespaces)"
  gssh 'sudo journalctl -b --no-pager -o cat 2>/dev/null | grep -i -E "denied|Lockdown:" | grep -i -E "wine|proton|umu|pressure|steam|userns|d3d|bwrap" | sort | uniq -c | head -20 || true'
} 2>&1 | tee "$OUT/$MODE.txt"
gssh "tar -C ~/proton-dx -cf - $MODE.json $MODE-logs" | tar -C "$OUT" -xf - 2>/dev/null || die "the Proton test left no result in $MODE mode, so it did not come to its end: $OUT/$MODE.txt"
find "$OUT/$MODE-logs" -name '*.log' -size +300k -exec truncate -s 300k {} +      # Proton's own log is long and repeats
python3 -I - "$OUT/$MODE.json" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))
print("RESULT:", "PASS" if d["ok"] else "FAIL", "| mode", d["mode"], "|", ", ".join(d["proton_installed"]), "|",
      "; ".join(f"{k} {(v['result'] or {}).get('result')}" for k, v in d["tests"].items()))
sys.exit(0 if d["ok"] else 1)
EOF
