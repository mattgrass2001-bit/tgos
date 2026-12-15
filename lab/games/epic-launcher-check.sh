#!/usr/bin/env bash
# Epic's launcher for Linux looks at the PC when it starts and writes what is missing for Easy Anti-Cheat Linux v2 into its log ("EAC readiness checked: ..."). This script lets it
# do that in a lab VM and writes TGOS's own local check next to it (VIRTUAL, DEVELOPMENT.md E-068).
#
#   lab/games/epic-launcher-check.sh look VM OUT NAME [NOTE]   the VM as it runs now: one line in OUT/table.txt, the system's facts and the log's line in OUT/NAME.txt
#   lab/games/epic-launcher-check.sh matrix VM OUT             VM = the stock Fedora VM of the README's quick start: one setting at a time, with a restart for each (20 minutes). It changes
#                                                              the VM's kernel parameters, its TPM and its key list; make a new one afterwards.
#
# The launcher is not part of this repository: EPIC_APPIMAGE names the file EpicGamesLauncher-x86_64.AppImage from Epic's download page. It runs for 20 seconds with an empty home folder on
# a screen that nobody sees. Nobody signs in, nothing is accepted or installed, and the program is not changed.
source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"
CMD="${1:-}"; VM="${2:-}"; OUT="${3:-}"; APP="${EPIC_APPIMAGE:-$LAB_ROOT/epic/EpicGamesLauncher-x86_64.AppImage}"
[[ "$CMD" =~ ^(look|matrix)$ && -n "$VM" && -n "$OUT" ]] || { sed -n 2,12p "$0"; exit 2; }
mkdir -p "$OUT"
g() { "$REPO/lab/vm-ssh.sh" "$VM" "$@" </dev/null; }
restart() {  # options of vm-start.sh
  "$REPO/lab/vm-stop.sh" "$VM" >/dev/null 2>&1 || true
  "$REPO/lab/vm-start.sh" "$VM" --wait-ssh 600 "$@" >"$OUT/.start" 2>&1 || { cat "$OUT/.start"; die "the VM did not start"; }
}

prepare() {  # the launcher and its runner in the VM; a Fedora Cloud image has no desktop, so it gets what the launcher needs
  local sum; sum=$(sha256sum <"$APP" | cut -d' ' -f1)
  [[ "$(g 'sha256sum </var/tmp/epic.AppImage 2>/dev/null' | cut -d' ' -f1)" == "$sum" ]] || "$REPO/lab/vm-ssh.sh" "$VM" 'cat >/var/tmp/epic.AppImage && chmod +x /var/tmp/epic.AppImage' <"$APP"
  g 'command -v kwin_wayland weston >/dev/null || sudo dnf -y -q install weston dbus-daemon fuse mesa-dri-drivers libatomic >/dev/null 2>&1'
  "$REPO/lab/vm-ssh.sh" "$VM" 'cat >/var/tmp/epic-look.sh' <<'GUEST'
export HOME=/var/tmp/epic-home XDG_RUNTIME_DIR=/var/tmp/epic-run LANG=C.UTF-8 LIBGL_ALWAYS_SOFTWARE=1 XDG_SESSION_TYPE=wayland
rm -rf "$HOME" "$XDG_RUNTIME_DIR"; mkdir -p "$HOME"; mkdir -m 700 "$XDG_RUNTIME_DIR"; cd "$HOME"
if command -v weston >/dev/null; then weston --backend=headless --renderer=pixman --socket=epic --idle-time=0 >screen.log 2>&1 &
else dbus-run-session -- kwin_wayland --virtual --socket epic --no-lockscreen >screen.log 2>&1 & fi
screen=$!
for _ in $(seq 40); do [ -S "$XDG_RUNTIME_DIR/epic" ] && break; sleep 0.25; done
WAYLAND_DISPLAY=epic GDK_BACKEND=wayland timeout -k 5 20 dbus-run-session -- /var/tmp/epic.AppImage >run.log 2>&1
kill $screen; grep -m1 'EAC readiness checked: ' run.log || { echo "the launcher wrote no such line"; tail -3 run.log; }
GUEST
}

look() {  # NAME NOTE
  local f="$OUT/$1.txt" line
  {
    echo "# $1${2:+: $2}"
    g '. /etc/os-release; echo "system: $NAME $VERSION_ID${IMAGE_VERSION:+, $IMAGE_VERSION}, kernel $(uname -r)"
       echo "command line: $(sed -E "s/ ?(root|ostree|rootflags|rd\.luks\.uuid|resume)=[^ ]*//g; s/BOOT_IMAGE=[^ ]* //" /proc/cmdline)"
       echo "lockdown: $(cat /sys/kernel/security/lockdown) | lsm: $(cat /sys/kernel/security/lsm) | kexec_load_disabled: $(cat /proc/sys/kernel/kexec_load_disabled) | tainted: $(cat /proc/sys/kernel/tainted)"
       echo "IOMMU groups: $(cat /sys/kernel/iommu_groups/*/type 2>/dev/null | sort | uniq -c | tr -s "\n " " ") | TPM: $(ls -d /sys/class/tpm/tpm0 2>/dev/null || echo none) $(ls /sys/class/tpm/tpm0 2>/dev/null | grep ^pcr- | tr "\n" " ")"
       echo "Secure Boot: $(mokutil --sb-state 2>&1 | tr "\n" " ") | enrolled keys: $(mokutil --list-enrolled 2>/dev/null | grep -cE "Subject:") | BTF: $(ls /sys/kernel/btf/vmlinux 2>/dev/null || echo none)"'
  } >"$f"
  g 'sudo tgos status --json' 2>/dev/null >"$OUT/.status.json" || true
  g 'bash /var/tmp/epic-look.sh' >"$OUT/.line"
  line=$(grep -oE 'EAC readiness checked: [0-9]+ failing \(\[[A-Za-z0-9, ]*\]\)' "$OUT/.line" || echo "NO LINE: $(head -c 300 "$OUT/.line")")
  python3 -I - "$OUT/.status.json" "$f" "$OUT/table.txt" "$1" "$line" "${2:-}" <<'EOF'
import json, sys
status, facts, table, name, line, note = sys.argv[1:]
raw = open(status).read()
d = json.loads(raw[raw.index("{"):])
v = d["verdict"]
undecided = v["unverified"] + v["not_evaluated"]          # a counted check that could not be decided keeps the verdict from "met" too
tgos = v["state"] + (": " if v["failing"] or undecided else "") + ", ".join(v["failing"]) + (f"{' ' * bool(v['failing'])}(undecided: {', '.join(undecided)})" if undecided else "")
with open(facts, "a") as f:
    f.write(open(facts.rsplit("/", 1)[0] + "/.line").read().strip() + f"\ntgos status: {tgos}\n")
names = line[line.index("([") + 2:-2] if "([" in line else line
row = f"{name:24} | launcher: {names or 'nothing missing':88} | tgos status: {tgos}"
print(row)
open(table, "a").write(row.rstrip() + "\n")
EOF
  rm -f "$OUT/.status.json" "$OUT/.line"
}

case "$CMD" in
  look) prepare; look "${4:?NAME}" "${5:-}" ;;
  matrix)
    : >"$OUT/table.txt"; restart; prepare
    FOUR="lockdown=integrity sysctl.kernel.kexec_load_disabled=1 intel_iommu=on iommu.passthrough=0"     # Epic's own four for Bazzite (evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md)
    ALL="$FOUR lockdown=confidentiality iommu=pt lsm=lockdown,yama,integrity,selinux initcall_blacklist=btf_vmlinux_init"
    # NAME, what is different, kernel parameters, command at run time, options of vm-start.sh
    case_() {
      local name=$1 note=$2 args=$3 now=$4; shift 4
      g "sudo grubby --update-kernel=ALL --remove-args='$ALL' ${args:+--args='$args'}"
      restart "$@"
      [[ -z "$now" ]] || g "$now" >/dev/null || die "$name: the command at run time failed"
      look "$name" "$note"
    }
    case_ stock "Fedora as it is installed" "" ""
    case_ lockdown "one parameter" "lockdown=integrity" ""
    case_ kexec "one parameter" "sysctl.kernel.kexec_load_disabled=1" ""
    case_ kexec-at-run-time "no parameter; kexec switched off after the start" "" "sudo sysctl -w kernel.kexec_load_disabled=1"
    case_ iommu-on "one parameter" "intel_iommu=on" ""
    case_ passthrough-0 "one parameter" "iommu.passthrough=0" ""
    case_ iommu-both "two parameters" "intel_iommu=on iommu.passthrough=0" ""
    case_ four "Epic's four parameters for Bazzite" "$FOUR" ""
    case_ four-confidentiality "the four, but lockdown=confidentiality" "${FOUR/lockdown=integrity/lockdown=confidentiality}" ""
    case_ four-iommu-pt "the four, then iommu=pt" "$FOUR iommu=pt" ""
    case_ four-no-bpf-lsm "the four, and an lsm= list without bpf" "$FOUR lsm=lockdown,yama,integrity,selinux" ""
    case_ four-no-btf "the four; the kernel does not show its type information (/sys/kernel/btf)" "$FOUR initcall_blacklist=btf_vmlinux_init" ""
    case_ four-no-tpm "the four; the VM has no TPM" "$FOUR" "" --tpm off
    case_ four-no-secure-boot "the four; Secure Boot off, no keys in the firmware" "$FOUR" "" --sb off
    case_ four-no-iommu "the four; the VM has no IOMMU" "$FOUR" "" --iommu off
    case_ no-secure-boot "Fedora as it is installed; Secure Boot off" "" "" --sb off
    "$REPO/lab/vm-ssh.sh" "$VM" 'cat >/var/tmp/build-test-modules.sh' <"$REPO/lab/suite/guest/build-test-modules.sh"
    case_ unsigned-module "as before, with an unsigned kernel module loaded" "" "sudo env OUT=/var/tmp/epic-mod bash /var/tmp/build-test-modules.sh && sudo insmod /var/tmp/epic-mod/tgos_suite_unsigned.ko" --sb off
    # a key that is on nobody's list, enrolled as a Machine Owner Key (as in lab/image-validate.sh, written into the stopped VM's variables)
    "$REPO/lab/vm-stop.sh" "$VM" >/dev/null 2>&1; load_vm "$VM"; V=$(ls "$VM_DIR"/vars-sb.* | grep -v orig | head -1); cp "$V" "$V.orig"
    openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=Somebody's own key" -keyout "$OUT/.k" -outform DER -out "$OUT/.c" 2>/dev/null
    virt-fw-vars --input "$V.orig" --output "$V" --add-mok 605dab50-e046-4300-abb6-3dd810dd8b23 "$OUT/.c" 2>/dev/null
    restart                                                                             # case_ talks to the VM first
    case_ four-foreign-key "the four; one more key enrolled, which is on nobody's list" "$FOUR" ""
    "$REPO/lab/vm-stop.sh" "$VM" >/dev/null 2>&1; mv "$V.orig" "$V"
    banks() { swtpm_setup --tpm2 --tpmstate "$VM_DIR/tpm" --config "$LAB_CA/swtpm_setup.conf" --reconfigure --pcr-banks "$1" >/dev/null || die "the software TPM did not change its registers"; }
    banks sha1; restart
    case_ four-sha1-only "the four; the TPM has no SHA-256 registers" "$FOUR" ""
    "$REPO/lab/vm-stop.sh" "$VM" >/dev/null 2>&1; banks sha1,sha256
    ;;
esac
rm -f "$OUT"/.start "$OUT"/.k "$OUT"/.c
