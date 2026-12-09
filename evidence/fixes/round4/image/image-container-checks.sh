#!/usr/bin/bash
# Round 4 (image engineer): checks of the modified image files INSIDE the TGOS 0.1.1 images (localhost/tgos:dev2,
# localhost/tgos-nvidia:dev), in throwaway containers (--rm --pull=never --network=none). The round-4 files are
# bind-mounted read-only over the image's own; /usr/lib/tgos/src is the frozen pre-round-4 tree plus ONLY the image
# engineer's changes (isolated_suite.sh builds it), so nothing depends on the other engineers' work in progress.
# Nothing is built, pulled or tagged; no VM is touched. The lab kernel's /proc/sys is read-only inside the containers.
#
#   A  systemd-analyze verify of every TGOS unit (what image/build/build.sh runs), both images
#   B  tgos-protected-sysctl as shipped, run under the image's python3 on a protected command line (the genuine
#      tgos-dev one + an IMG-3 word aimed at a victim file in /run): result JSON, /run/sysctl.d drop-in, victim;
#      the same with the pre-round-4 script (counterfactual)
#   C  sysctl.d order with the REAL tools of the image: systemd-sysctl --cat-config and procps `sysctl --system
#      --dry-run` with the drop-in in /run/sysctl.d: which assignment of kernel.yama.ptrace_scope comes last
#   D  GRUB's own parser (grub2-script-check of the image) on custom.cfg files written by the round-4 bootentries
#   E  tgos-protected-hardening as shipped, run end to end with fake systemctl (no PID 1 re-exec in a container) on a
#      protected command line: the result JSON (boot_id, rawio_holders) - without and with CAP_SYS_RAWIO in the
#      container's bounding set, the second with a process named plymouthd started before the script
set -u
REPO=/srv/tgos-lab/repo
SNAP=/srv/tgos-lab/snap/pre-r4-20261203
ISO=/srv/tgos-lab/fix4-image/r2/isolated            # snapshot + image engineer's files (isolated_suite.sh)
W=/srv/tgos-lab/fix4-image/r2/container-checks
F=$REPO/image/files
rm -rf "$W"; mkdir -p "$W"
[[ -d $ISO/src/tgos ]] || { echo "run isolated_suite.sh first"; exit 2; }
step() { echo; echo "=================== $*"; }
# installed copies with the modes image/build/build.sh gives them (the repo is on a drvfs mount where every file is
# 0777, which systemd-analyze rightly flags)
MOUNTS=(-v "$ISO/src:/usr/lib/tgos/src:ro")
for f in usr/libexec/tgos/tgos-protected-sysctl usr/libexec/tgos/tgos-protected-hardening \
         usr/lib/systemd/system/tgos-protected-sysctl.service usr/lib/systemd/system/tgos-protected-hardening.service \
         usr/lib/systemd/system/tgos-protected-selftest.service; do
  case "$f" in usr/libexec/*) m=0755 ;; *) m=0644 ;; esac
  install -D -m "$m" "$F/$f" "$W/files/$f"
  MOUNTS+=(-v "$W/files/$f:/$f:ro")
done
echo "round-4 files under test (sha256, first 16 hex):"
(cd "$REPO" && sha256sum image/files/usr/libexec/tgos/tgos-protected-* image/files/usr/lib/systemd/system/tgos-protected-*.service \
  src/tgos/bootentries.py src/tgos/mode.py | cut -c1-16,65-)
(cd "$ISO" && sha256sum src/tgos/bootentries.py src/tgos/mode.py | cut -c1-16,65- | sed 's/^/isolated tree: /')

step "A. systemd-analyze verify (as image/build/build.sh runs it) with the round-4 unit files"
for img in localhost/tgos:dev2 localhost/tgos-nvidia:dev; do
  echo "--- $img ($(podman run --rm --pull=never --network=none "$img" rpm -q systemd))"
  podman run --rm --pull=never --network=none "${MOUNTS[@]}" "$img" bash -c '
    systemd-analyze verify --man=no /usr/lib/systemd/system/tgos-*.service >/tmp/v.txt 2>&1; echo "verify exit $?"
    if grep -E "^/usr/lib/systemd/system/tgos-[^:]+:[0-9]+:|tgos-protected" /tmp/v.txt; then echo "DIAGNOSTICS ABOUT TGOS UNITS (see above)"; else echo "no diagnostic names a TGOS unit"; fi
    echo "(all output lines: $(wc -l </tmp/v.txt)):"; sed "s/^/  | /" /tmp/v.txt | head -20
    grep -nE "^(PartOf|After|RuntimeDirectory|RuntimeDirectoryPreserve|ProtectSystem|ConditionKernelCommandLine)=" /usr/lib/systemd/system/tgos-protected-sysctl.service'
done

step "B. tgos-protected-sysctl (round 4) as shipped, protected command line + IMG-3 word, lab kernel's /proc/sys (read-only)"
LINE="$(sed -n 2p "$REPO/tests/vectors/tgos-dev-protected/runtime.txt") sysctl..run.tgos.victim=pwned"
printf '%s\n' "$LINE" >"$W/cmdline"
run_sysctl() {   # $1 = label, $2 = script path inside the container
  podman run --rm --pull=never --network=none "${MOUNTS[@]}" -v "$W/cmdline:/proc/cmdline:ro" \
    -v "$SNAP/image/files/usr/libexec/tgos/tgos-protected-sysctl:/ev/pre-r4/tgos-protected-sysctl:ro" \
    localhost/tgos:dev2 bash -c '
    mkdir -p /run/tgos && echo original >/run/tgos/victim
    echo "/proc/cmdline ends: ...$(tail -c 120 /proc/cmdline)"
    python3 -I '"$2"' | sed "s/^/  journal: /"; echo "  exit code ${PIPESTATUS[0]}"
    echo "  /run/tgos/victim now: $(cat /run/tgos/victim)"
    python3 -I -c "import json; d=json.load(open(\"/run/tgos/protected-sysctl.json\")); print(\"  json: result\", d[\"result\"], \"| boot_id\", d.get(\"boot_id\"), \"| this boot\", open(\"/proc/sys/kernel/random/boot_id\").read().strip()); [print(\"  error:\", e[\"sysctl\"], e.get(\"error\", \"after=\" + str(e.get(\"after\")))[:150]) for e in d[\"errors\"]]; print(\"  sysctl_d:\", d.get(\"sysctl_d\"))"
    echo "  /run/sysctl.d: $(ls -l /run/sysctl.d 2>/dev/null | tail -n +2 | tr -s " " | cut -d" " -f1,9 | tr "\n" ";")"
    [ -f /run/sysctl.d/99-tgos-protected.conf ] && sed "s/^/  drop-in: /" /run/sysctl.d/99-tgos-protected.conf' 2>&1
}
echo "--- round 4 (/usr/libexec/tgos/tgos-protected-sysctl)"; run_sysctl r4 /usr/libexec/tgos/tgos-protected-sysctl
echo "--- counterfactual: pre-round-4 script ($SNAP)"; run_sysctl pre /ev/pre-r4/tgos-protected-sysctl

step "C. sysctl.d file order with the real tools (drop-in as written in B, in /run/sysctl.d)"
cat >"$W/99-tgos-protected.conf" <<'EOF'
# copy of the drop-in tgos-protected-sysctl writes for the genuine tgos-dev protected line
-kernel.kexec_load_disabled = 1
-kernel.yama.ptrace_scope = 1
-kernel.kptr_restrict = 1
-kernel.dmesg_restrict = 1
-kernel.unprivileged_bpf_disabled = 1
-kernel.perf_event_paranoid = 2
EOF
for img in localhost/tgos:dev2 localhost/tgos-nvidia:dev; do
  echo "--- $img ($(podman run --rm --pull=never --network=none "$img" rpm -q procps-ng))"
  podman run --rm --pull=never --network=none -v "$W/99-tgos-protected.conf:/run/sysctl.d/99-tgos-protected.conf:ro" "$img" bash -c '
    echo "systemd-sysctl --cat-config: files in the order they are applied (later wins), and every ptrace_scope line:"
    /usr/lib/systemd/systemd-sysctl --cat-config 2>&1 | grep -nE "^# /|ptrace_scope" | sed "s/^/  /"
    echo "procps sysctl --system --dry-run: application order and every ptrace_scope assignment:"
    sysctl --system --dry-run 2>&1 | grep -nE "^\* Applying|ptrace_scope" | sed "s/^/  /"'
done

step "D. grub2-script-check (the image's GRUB parser) on custom.cfg written by the round-4 bootentries"
mkdir -p "$W/grub"
podman run -i --rm --pull=never --network=none -v "$ISO/src:/usr/lib/tgos/src:ro" -v "$W/grub:/t" localhost/tgos:dev2 \
  python3 -I - <<'PY'
import os, sys
from pathlib import Path
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos import bootentries as be

def toml(params):
    return "kargs = [\n" + ",\n".join(f'  "{p}"' for p in params) + "\n]\nmatch-architectures = [\"x86_64\"]\n"

KARGS = be.load_kargs_toml(Path("/usr/lib/bootc/kargs.d/10-tgos-protected.toml"), arch="x86_64")
BASE = ("root=UUID=cdb68a76-bcce-4cbd-bbd3-96ad0b9b2e2f rootflags=subvol=/root rw "
        "boot=UUID=5c90dc18-1fae-4ba9-aa3b-7e4a59d02895")
CSUM = "82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5"
KVER = "7.3.5-ogc3.1.fc45.x86_64"

def make(name, deployments):
    """deployments: [(title, tgos?)] in GRUB order; the tgos-dev /boot layout (bootprefix, shared bootcsum)."""
    root = Path("/t") / name
    boot, sysroot = root / "boot", root / "sysroot"
    ent = boot / "loader.0" / "entries"
    ent.mkdir(parents=True)
    (boot / "grub2").mkdir()
    os.symlink("loader.0", boot / "loader")
    (boot / "grub2" / "custom.cfg").write_text("# the owner's own entry\nmenuentry 'Windows Boot Manager' {\n\tchainloader /EFI/Microsoft/Boot/bootmgfw.efi\n}\n")
    for i, (title, tgos) in enumerate(deployments):
        dep = sysroot / "ostree/deploy/default/deploy" / f"{i:02x}{'0' * 62}.0"
        (dep / be.KARGS_DIR_REL).mkdir(parents=True)
        if tgos:
            (dep / be.KARGS_DIR_REL / be.KARGS_FILE_NAME).write_text(toml(KARGS))
        link = sysroot / "ostree/boot.0/default" / CSUM
        link.mkdir(parents=True, exist_ok=True)
        os.symlink(f"../../../deploy/default/deploy/{dep.name}", link / str(i))
        opts = f"{BASE} {' '.join(KARGS) if tgos else ''} console=tty0 console=ttyS0 ostree=/ostree/boot.0/default/{CSUM}/{i}"
        (ent / f"ostree-{len(deployments) - i}.conf").write_text(
            f"title {title}\nversion {len(deployments) - i}\noptions {' '.join(opts.split())}\n"
            f"linux /boot/ostree/default-{CSUM}/vmlinuz-{KVER}\ninitrd /boot/ostree/default-{CSUM}/initramfs-{KVER}.img\n")
    res = be.regenerate(boot, sysroot, Path("/"), remount=lambda p: p)
    print(f"{name}: changed={res.changed} general={[g['id'] for g in res.general]} block_removed={res.block_removed}")
    for n in res.notes:
        print(f"  note: {n}")
    return boot / "grub2" / "custom.cfg"

for name, deps in (("tgos-two", [("TGOS (Bazzite-based) (ostree:0)", True), ("TGOS (Bazzite-based) (ostree:1)", True)]),
                   ("left-tgos", [("Bazzite (ostree:0)", False), ("TGOS (Bazzite-based) (ostree:1)", True)]),
                   ("no-tgos", [("Bazzite (ostree:0)", False), ("Bazzite (ostree:1)", False)])):
    make(name, deps)
PY
podman run --rm --pull=never --network=none -v "$W/grub:/t:ro" localhost/tgos:dev2 bash -c '
  echo "($(rpm -qf --qf "%{NVRA}" /usr/bin/grub2-script-check))"
  for f in /t/*/boot/grub2/custom.cfg; do grub2-script-check "$f"; echo "grub2-script-check ${f#/t/} rc=$?"; done
  echo "--- tgos-two custom.cfg (lines that GRUB executes; options shortened):"
  grep -vE "^\s*#" /t/tgos-two/boot/grub2/custom.cfg | sed -E "s/(linux \S+) .{60}.*( tgos.mode=general)/\1 ...\2/" | cut -c1-170
  echo "--- left-tgos custom.cfg (default deployment Bazzite, TGOS as the rollback: the owner'"'"'s entry only, no TGOS block):"
  cat /t/left-tgos/boot/grub2/custom.cfg
  echo "--- no-tgos custom.cfg (the owner'"'"'s entry only, no TGOS block):"; cat /t/no-tgos/boot/grub2/custom.cfg'

step "E. tgos-protected-hardening (round 4) end to end with a fake systemctl, protected command line"
mkdir -p "$W/fakebin"
cat >"$W/fakebin/systemctl" <<'EOF'
#!/usr/bin/bash
# fake systemctl for a container: no PID 1 to re-exec. Logs the call; `start tgos-protected-selftest.service` runs
# what that unit runs (the script's --selftest branch).
echo "fake systemctl $*" >>/run/fake-systemctl.log
case "$*" in
  "start tgos-protected-selftest.service") /usr/libexec/tgos/tgos-protected-hardening --selftest ;;
  "show -p Version --value") echo 262 ;;
esac
exit 0
EOF
chmod 0755 "$W/fakebin/systemctl"
printf '%s\n' "$(sed -n 2p "$REPO/tests/vectors/tgos-dev-protected/runtime.txt")" >"$W/cmdline-protected"
for caps in "" "--cap-add=SYS_RAWIO"; do
  echo "--- container ${caps:-without CAP_SYS_RAWIO in its bounding set (podman default)}"
  podman run --rm --pull=never --network=none $caps "${MOUNTS[@]}" -v "$W/cmdline-protected:/proc/cmdline:ro" \
    -v "$W/fakebin:/fakebin:ro" localhost/tgos:dev2 bash -c '
    cp /usr/bin/sleep /tmp/plymouthd && /tmp/plymouthd 300 & sleep 0.3
    echo "PID 1 CapBnd $(awk "/^CapBnd/ {print \$2}" /proc/1/status); plymouthd pid $(pgrep -x plymouthd)"
    PATH=/fakebin:$PATH; echo "systemctl -> $(command -v systemctl)"
    /usr/libexec/tgos/tgos-protected-hardening | sed "s/^/  journal: /"; echo "  exit code ${PIPESTATUS[0]}"
    sed "s/^/  /" /run/fake-systemctl.log
    python3 -I -c "import json; d=json.load(open(\"/run/tgos/protected-hardening.json\")); print(\"  json: schema\", d[\"schema\"], \"| result\", d[\"result\"], \"| boot_id\", d[\"boot_id\"], \"| this boot\", open(\"/proc/sys/kernel/random/boot_id\").read().strip()); print(\"  rawio_holders:\", d[\"rawio_holders\"]); print(\"  earlier_processes_with_cap_sys_rawio:\", d[\"iommu_type_lock\"][\"earlier_processes_with_cap_sys_rawio\"]); print(\"  lock active:\", d[\"iommu_type_lock\"][\"active\"], \"| problems:\", d[\"problems\"]); print(\"  keys:\", sorted(d))"
    pkill -x plymouthd' 2>&1
done
echo; echo "(container processes, including this script's own bash/python, are listed as holders in the second run:"
echo " outside systemd the script cannot exclude its own cgroup; on a real boot the unit's cgroup is excluded)"
