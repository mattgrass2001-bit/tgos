#!/usr/bin/env bash
# Compare the Bazzite bases of an older version with those of this checkout's lab/bases.sh, desktop and NVIDIA, for everything TGOS depends on.
#   OLD_BASES=FILE LOGS=FOLDER W=FOLDER lab/compare-bases/compare.sh [SECTION ...]     as root. FILE: `git show v0.1.8:lab/bases.sh`; the four images must be in podman's storage.
#                                     SECTION = bootchain keys kernel kargs userspace bazzite buildtools flaws awaited (default: all). Each writes LOGS/SECTION.txt (some also extra files there).
# lab/github/run.sh "compare-bases VERSION" runs it on one of GitHub's machines. First written for 0.1.8 (evidence/M4/0.1.8/base). Read-only for the images; nothing is started from
# them except programs that print something, without a network.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
for c in podman python3 sha256sum objdump zstd modinfo sbverify openssl diff cmp file strings jq; do
  command -v "$c" >/dev/null || { echo "missing $c" >&2; exit 1; }
done
SECTIONS=("$@"); ((${#SECTIONS[@]})) || SECTIONS=(bootchain keys kernel kargs userspace bazzite buildtools flaws awaited)
WK="$REPO/data/wellknown-keys"

# ---------------------------------------------------------------------------------------------------------------------
# helpers
kernel_files() {  # copies of each base's kernel in $W/kernel/NAME: vmlinuz, System.map (and sorted), config, vmlinux (decompressed)
  local n K d off
  for n in "${NAMES[@]}"; do
    d="$W/kernel/$n"; K=$(kver "$n")
    [[ -s "$d/vmlinux" && -s "$d/System.map.sorted" ]] && continue
    rm -rf "$d"; mkdir -p "$d"
    cp "${MNT[$n]}/usr/lib/modules/$K/vmlinuz" "${MNT[$n]}/usr/lib/modules/$K/System.map" "${MNT[$n]}/usr/lib/modules/$K/config" "$d/"
    LC_ALL=C sort -k1,1 "$d/System.map" >"$d/System.map.sorted"
    off=$(python3 -B -I -c 'import sys; print(open(sys.argv[1], "rb").read().index(bytes.fromhex("28b52ffd")))' "$d/vmlinuz")
    tail -c +$((off + 1)) "$d/vmlinuz" | zstd -dc -q >"$d/vmlinux" 2>/dev/null || true     # the kernel's zstd frame; the rest of the file is not zstd
  done
}
dis_norm() {  # dis_norm DIR ADDRESS: the function at ADDRESS up to the next symbol, without addresses (so two kernels can be diffed)
  # the same placeholders as funcdiff.py "exact": absolute addresses (also as -0x7....... displacements), RIP-relative displacements, %gs: offsets
  local d="$1" start="$2" stop
  stop=$(awk -v s="$start" '$1>s{print $1; exit}' "$d/System.map.sorted")
  objdump -d --no-show-raw-insn --start-address="0x$start" --stop-address="0x$stop" "$d/vmlinux" | sed -n '/>:/,$p' | tail -n +2 \
    | sed -E 's/^ *[0-9a-f]+:[[:space:]]*//; s/-?0x[0-9a-f]+\(%rip\)/REL(%rip)/g; s/%gs:-?0x[0-9a-f]+/%gs:PCPU/g; s/0xffffffff[0-9a-f]{8}/ADDR/g;
             s/-0x[4-7][0-9a-f]{7}\b/ADDR/g; s/[[:space:]]+#.*$//; s/[[:space:]]+$//' | grep -v '^$' || true
}
census() {  # census NAME: "module|signer|sig_key" for every module file of the image's kernel, into $W/census-NAME.txt
  local M="${MNT[$1]}" K; K=$(kver "$1")
  (cd "$M/usr/lib/modules/$K" && find . \( -name '*.ko' -o -name '*.ko.xz' -o -name '*.ko.zst' -o -name '*.ko.gz' \) | LC_ALL=C sort) \
    | xargs -P 8 -n 64 bash -c 'cd "$0" || exit 1; for f; do printf "%s|%s|%s\n" "${f#./}" "$(modinfo -F signer "$f" 2>/dev/null)" "$(modinfo -F sig_key "$f" 2>/dev/null | tr -d ":\n")"; done' "$M/usr/lib/modules/$K" \
    | LC_ALL=C sort >"$W/census-$1.txt"
}
same_or_diff() {  # same_or_diff OLDNAME NEWNAME PATH: "same" (cmp/diff), or the diff
  local a="${MNT[$1]}/$3" b="${MNT[$2]}/$3"
  if [[ ! -e "$a" && ! -L "$a" && ! -e "$b" && ! -L "$b" ]]; then echo "  $3: in neither"; return; fi
  if [[ ! -e "$a" && ! -L "$a" ]]; then echo "  $3: ONLY IN <$2>"; [[ -d "$b" ]] && (cd "$b" && find . -type f | LC_ALL=C sort | sed 's/^/      /'); return; fi
  if [[ ! -e "$b" && ! -L "$b" ]]; then echo "  $3: ONLY IN <$1> (gone in <$2>)"; return; fi
  if diff -r --no-dereference -q "$a" "$b" >/dev/null 2>&1; then echo "  $3: same"
  else echo "  $3: DIFFERENT"; show diff -ru --no-dereference "$a" "$b"; diff -ru --no-dereference "$a" "$b" 2>&1 | sed 's/^/    /'; fi
}

# ---------------------------------------------------------------------------------------------------------------------
s_bootchain() {
  local n p a b f list rc K
  section "1a. the files of the boot chain in each base: sha256, size, path (links with their target)"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"
    show find usr/lib/efi usr/lib/bootupd usr/lib/ostree-boot boot -xdev "(" -type f -o -type l ")"
    (cd "${MNT[$n]}" && find usr/lib/efi usr/lib/bootupd usr/lib/ostree-boot boot -xdev \( -type f -o -type l \) 2>/dev/null | LC_ALL=C sort | while IFS= read -r f; do
      if [[ -L "$f" ]]; then echo "  link $f -> $(readlink "$f")"; else echo "  $(sha256sum <"$f" | cut -c1-64) $(stat -c %s "$f") $f"; fi; done)
  done
  section "1b. bootupd's own record of the payload (usr/lib/bootupd/updates/*.json)"
  for n in "${NAMES[@]}"; do
    for f in "${MNT[$n]}"/usr/lib/bootupd/updates/*.json; do echo "--- <$n> ${f#"${MNT[$n]}"/}"; cat "$f"; echo; done
    # bootupd compares the record alone. The build has it written again where it is behind (image/build/bootupd-record.py, KI-275, D-230).
    py - "${MNT[$n]}" "$n" <<'PY'
import json, sys
from pathlib import Path
root, name = Path(sys.argv[1]), sys.argv[2]
carried = {(v.parent.name, v.name) for v in (root / "usr/lib/efi").glob("*/*")}
for record, want in (("EFI.json", carried), ("BIOS.json", {c for c in carried if c[0] == "grub2"})):        # (BIOS.json names grub2-tools, which comes from the same source)
    named = {(m["name"], m["rpm_evr"]) for m in json.loads((root / "usr/lib/bootupd/updates" / record).read_text())["versions"]}
    for component, version in sorted(want - named):
        print(f"RECORD IS BEHIND: <{name}> carries {component} {version}, and {record} does not name it: the TGOS build corrects that")
PY
  done
  section "1c. old against new, and desktop against NVIDIA: diff -r of usr/lib/efi and usr/lib/bootupd"
  for p in "${PAIRS[@]}" "old-desktop old-nvidia" "new-desktop new-nvidia"; do
    read -r a b <<<"$p"
    run diff -r --no-dereference "${MNT[$a]}/usr/lib/efi" "${MNT[$b]}/usr/lib/efi"
    run diff -r --no-dereference "${MNT[$a]}/usr/lib/bootupd" "${MNT[$b]}/usr/lib/bootupd"
  done
  section "1d. what each PE file is, its Authenticode SHA-256 (tools/refvalues.py) and whether data/reference lists it (bootchain.py)"
  local args=(); for n in "${NAMES[@]}"; do args+=("$n=${MNT[$n]}"); done
  show python3 -B -I "$HERE/bootchain.py" "${args[@]}"
  py "$HERE/bootchain.py" "${args[@]}" 2>&1
  section "1e. the project's own commands, on each base (read-only: authenticode, verify --root, verify-grub --root)"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"
    mapfile -t list < <(find "${MNT[$n]}/usr/lib/efi" -type f \( -iname '*x64.efi' -o -iname 'BOOTX64.EFI' \) | LC_ALL=C sort)
    run python3 -B -I "$REPO/tools/refvalues.py" authenticode "${list[@]}"
    run python3 -B -I "$REPO/tools/refvalues.py" verify --root "${MNT[$n]}"
    run python3 -B -I "$REPO/tools/refvalues.py" verify-grub --root "${MNT[$n]}"
  done
  section "1f. the build's reference check (lab/image-build.sh lines 211-234), on each base's usr/lib/efi"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"
    rc=0
    while IFS= read -r f; do
      a=$(py "$REPO/tools/refvalues.py" authenticode "$f" | cut -d' ' -f1)
      case "${f##*/}" in shimx64.efi) list=shim-allowlist.json ;; grubx64.efi) list=grub-allowlist.json ;; *) continue ;; esac
      if grep -q "\"$a\"" "$REPO/data/reference/$list"; then echo "OK      $a  ${f#"${MNT[$n]}"/}  ($list)"
      else echo "MISSING $a  ${f#"${MNT[$n]}"/}  (not in $list)"; rc=$((rc + 1)); fi
    done < <(find "${MNT[$n]}/usr/lib/efi" -type f \( -name shimx64.efi -o -name grubx64.efi \) | LC_ALL=C sort)
    echo "missing: $rc"
  done
  section "1g. the kernel as shim measures it (Authenticode of vmlinuz, tools/refvalues.py); not in any TGOS list (threat model R10)"
  for n in "${NAMES[@]}"; do K=$(kver "$n"); run python3 -B -I "$REPO/tools/refvalues.py" authenticode "${MNT[$n]}/usr/lib/modules/$K/vmlinuz"; done
}

# ---------------------------------------------------------------------------------------------------------------------
s_keys() {
  local n f K v p a b
  openssl x509 -in "$WK/universal-blue-ksign-20240711.pem" -outform DER -out "$W/ub-pinned.der"
  section "2a. /etc/pki/akmods (and Bazzite's copy under usr/share/ublue-os/etc) in each base; the certificate; against TGOS's pinned copy"
  show openssl x509 -in data/wellknown-keys/universal-blue-ksign-20240711.pem -outform DER -out "$W/ub-pinned.der"
  echo "TGOS's pinned copy, as DER: sha256 $(sha256sum <"$W/ub-pinned.der" | cut -c1-64)"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"
    (cd "${MNT[$n]}" && find etc/pki/akmods usr/share/ublue-os/etc/pki/akmods -xdev \( -type f -o -type l \) 2>/dev/null | LC_ALL=C sort | while IFS= read -r f; do
      if [[ -L "$f" ]]; then echo "  link $f -> $(readlink "$f")"; else echo "  $(sha256sum <"$f" | cut -c1-64) $(stat -c %s "$f") $f"; fi; done)
    run openssl x509 -inform DER -in "${MNT[$n]}/etc/pki/akmods/certs/akmods-ublue.der" -noout -subject -issuer -serial -dates -fingerprint -sha256
    run cmp "$W/ub-pinned.der" "${MNT[$n]}/etc/pki/akmods/certs/akmods-ublue.der"
  done
  section "2b. the kernel's own signature (what shim checks against the MOK): sbverify"
  for n in "${NAMES[@]}"; do
    K=$(kver "$n"); v="${MNT[$n]}/usr/lib/modules/$K/vmlinuz"
    echo "--- <$n> kernel $K, vmlinuz sha256 $(sha256sum <"$v" | cut -c1-64)"
    run sbverify --list "$v"
    run sbverify --cert "$WK/universal-blue-ksign-20240711.pem" "$v"
    run sbverify --cert "$WK/fedora-secure-boot-ca-20200709.pem" "$v"
    run sbverify --cert "$WK/microsoft-uefi-ca-2011.pem" "$v"
  done
  section "2c. the certificates built into each kernel (kcerts.py: system_certificate_list, and a scan of all of vmlinux)"
  kernel_files
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"
    run file "$W/kernel/$n/vmlinux"
    show python3 -B -I "$HERE/kcerts.py" "$W/kernel/$n/vmlinux" "$W/kernel/$n/System.map"
    py "$HERE/kcerts.py" "$W/kernel/$n/vmlinux" "$W/kernel/$n/System.map" 2>&1
  done
  section "2d. who signed the modules: modinfo -F signer and -F sig_key of every module file (census in modules-NAME.txt)"
  for n in "${NAMES[@]}"; do
    census "$n"; cp "$W/census-$n.txt" "$LOGS/modules-$n.txt"
    echo "--- <$n>: $(wc -l <"$W/census-$n.txt") module files; count | signer | sig_key"
    cut -d'|' -f2,3 "$W/census-$n.txt" | LC_ALL=C sort | uniq -c | sed 's/^/  /'
    echo "  not signed by the build key (every module whose signer is not 'Build time autogenerated kernel key'):"
    grep -v '|Build time autogenerated kernel key|' "$W/census-$n.txt" | sed 's/^/    /' || true
  done
  for p in "${PAIRS[@]}"; do
    read -r a b <<<"$p"
    echo "--- module files, <$a> -> <$b> (paths without the .ko suffix kind): only in <$a> | only in <$b>"
    comm -23 <(cut -d'|' -f1 "$W/census-$a.txt" | sed -E 's/\.ko(\.xz|\.zst|\.gz)?$//' | sort) <(cut -d'|' -f1 "$W/census-$b.txt" | sed -E 's/\.ko(\.xz|\.zst|\.gz)?$//' | sort) | sed 's/^/  only old: /'
    comm -13 <(cut -d'|' -f1 "$W/census-$a.txt" | sed -E 's/\.ko(\.xz|\.zst|\.gz)?$//' | sort) <(cut -d'|' -f1 "$W/census-$b.txt" | sed -E 's/\.ko(\.xz|\.zst|\.gz)?$//' | sort) | sed 's/^/  only new: /'
    echo "--- hardware ids that a module of <$a> takes and none of <$b> does (modules.alias; a driver may be gone, as hid-fanatecff in 45.20261221, KI-277):"
    awk 'NR == FNR { there[$2]; next } $1 == "alias" && !($2 in there) { print "  id gone: " $2, $3 }' "${MNT[$b]}/usr/lib/modules/$(kver "$b")/modules.alias" "${MNT[$a]}/usr/lib/modules/$(kver "$a")/modules.alias" | LC_ALL=C sort -u
  done
  section "2e. the NVIDIA modules of the NVIDIA bases (lab/release_judge.py wants nvidia, nvidia_drm, nvidia_modeset, nvidia_peermem, nvidia_uvm, signer 'ublue kernel')"
  for n in old-nvidia new-nvidia old-desktop new-desktop; do
    K=$(kver "$n")
    echo "--- <$n>"
    while IFS= read -r f; do
      printf '  %s | version %s | signer %s | sig_key %s | sig_hashalgo %s | license %s | vermagic %s\n' "${f#"${MNT[$n]}"/usr/lib/modules/$K/}" \
        "$(modinfo -F version "$f")" "$(modinfo -F signer "$f")" "$(modinfo -F sig_key "$f" | tr -d ':\n')" "$(modinfo -F sig_hashalgo "$f")" \
        "$(modinfo -F license "$f")" "$(modinfo -F vermagic "$f")"
    done < <(find "${MNT[$n]}/usr/lib/modules/$K" -name 'nvidia*.ko*' | LC_ALL=C sort)
    echo "  ($(find "${MNT[$n]}/usr/lib/modules/$K" -name 'nvidia*.ko*' | wc -l) nvidia*.ko* files; also: $(find "${MNT[$n]}/usr/lib/modules/$K" -name 'nouveau.ko*' | sed "s#${MNT[$n]}/usr/lib/modules/$K/##" | tr '\n' ' '))"
  done
  section "2f. the kernel and module signers against data/wellknown-keys (tgos.policy.wellknown.WellKnownKeys)"
  for n in "${NAMES[@]}"; do
    K=$(kver "$n")
    show python3 -B -I - "<$n>/etc/pki/akmods/certs/akmods-ublue.der"
    py - "${MNT[$n]}/etc/pki/akmods/certs/akmods-ublue.der" "$REPO" <<'PY' 2>&1
import sys
sys.path.insert(0, sys.argv[2] + "/src")
from cryptography import x509
from tgos.policy.wellknown import WellKnownKeys, spki_sha256
c = x509.load_der_x509_certificate(open(sys.argv[1], "rb").read())
k = WellKnownKeys.load().match(spki_sha256(c))
print(f"  spki {spki_sha256(c)} -> {k.id + ' roles ' + ','.join(k.roles) + ' epic_listed ' + str(k.epic_listed) if k else 'NOT in data/wellknown-keys'}")
PY
  done
}

# ---------------------------------------------------------------------------------------------------------------------
s_kernel() {
  local n K d p a b s addr i
  kernel_files
  section "3a. the kernel of each base"
  for n in "${NAMES[@]}"; do
    K=$(kver "$n"); d="$W/kernel/$n"
    echo "--- <$n>: usr/lib/modules: $(ls "${MNT[$n]}/usr/lib/modules" | tr '\n' ' ')"
    (cd "${MNT[$n]}/usr/lib/modules/$K" && sha256sum vmlinuz System.map config symvers* modules.builtin* 2>/dev/null | sed 's/^/  /')
    echo "  vmlinux (decompressed here): $(sha256sum <"$d/vmlinux" | cut -c1-64) $(stat -c %s "$d/vmlinux") bytes; $(file -b "$d/vmlinux" | cut -c1-120)"
    echo "  banner: $(strings -n 20 "$d/vmlinux" | grep -m1 '^Linux version ')"
    echo "  System.map: $(wc -l <"$d/System.map") lines; module files: $(find "${MNT[$n]}/usr/lib/modules/$K" \( -name '*.ko' -o -name '*.ko.*' \) | wc -l)"
  done
  section "3b. is the NVIDIA base's kernel the desktop base's kernel?"
  for p in "old-desktop old-nvidia" "new-desktop new-nvidia"; do
    read -r a b <<<"$p"
    for f in vmlinuz System.map config; do run cmp "${MNT[$a]}/usr/lib/modules/$(kver "$a")/$f" "${MNT[$b]}/usr/lib/modules/$(kver "$b")/$f"; done
  done
  section "3c. kernel configuration, old -> new (kconfig.py; the plain diff is kernel-config.diff)"
  for p in "${PAIRS[@]}"; do
    read -r a b <<<"$p"
    echo "--- <$a> -> <$b>"
    show python3 -B -I "$HERE/kconfig.py" "$W/kernel/$a/config" "$W/kernel/$b/config"
    py "$HERE/kconfig.py" "$W/kernel/$a/config" "$W/kernel/$b/config" 2>&1
  done
  { show diff -u "<old-desktop>/usr/lib/modules/$(kver old-desktop)/config" "<new-desktop>/usr/lib/modules/$(kver new-desktop)/config"
    diff -u "$W/kernel/old-desktop/config" "$W/kernel/new-desktop/config"; echo "(exit status $?)"; } >"$LOGS/kernel-config.diff" 2>&1 || true
  section "3d. Linux 7.4's AMD IOMMU change bf5bdfd1f8d4 (quirks_force_identity_mapping): is it in the kernel? (method of evidence/fixes/round4/skeptic/diff-verdict/sk_r08_*.sh)"
  for n in "${NAMES[@]}"; do
    d="$W/kernel/$n"
    echo "--- <$n> $(kver "$n")"
    for s in quirks_force_identity_mapping amd_iommu_def_domain_type pdev_get_caps pdev_pasid_supported iommu_init_device amd_iommu_gt_ppr_supported pci_is_display; do
      printf '  %-34s System.map: %s\n' "$s" "$(grep -c -E " $s(\.[a-z0-9.]+)?\$" "$d/System.map" || true)"
    done
    echo "  string 'quirks_force_identity' in vmlinux (kallsyms names are compressed, so 0 is no proof): $(grep -a -c 'quirks_force_identity' "$d/vmlinux" || true)"
    echo "  symbols with 'identity' in the name: $(grep -iE ' [tTdDbBrR] [^ ]*identity' "$d/System.map" | awk '{print $3}' | tr '\n' ' ')"
    for s in amd_iommu_def_domain_type iommu_init_device; do
      i=0
      for addr in $(awk -v s="$s" '$3==s{print $1}' "$d/System.map"); do
        i=$((i + 1))
        dis_norm "$d" "$addr" >"$d/dis-$s-$i.txt"
        echo "  $s #$i at 0x$addr: $(wc -l <"$d/dis-$s-$i.txt") instructions; immediates 0x1002 (ATI) / 0x300 / 0x380 / 0x30000 / 0x38000 (display class): $(grep -c -E '\$0x(1002|300|380|30000|38000)\b' "$d/dis-$s-$i.txt" || true)"
      done
    done
  done
  echo
  echo "amd_iommu_def_domain_type of the NEW kernel (normalized: addresses as ADDR):"
  sed 's/^/    /' "$W/kernel/new-desktop/dis-amd_iommu_def_domain_type-1.txt"
  for p in "${PAIRS[@]}" "new-desktop new-nvidia"; do
    read -r a b <<<"$p"
    for s in amd_iommu_def_domain_type-1 iommu_init_device-1 iommu_init_device-2; do
      [[ -f "$W/kernel/$a/dis-$s.txt" && -f "$W/kernel/$b/dis-$s.txt" ]] || continue
      echo "--- diff of the normalized machine code of $s, <$a> -> <$b>:"
      if diff "$W/kernel/$a/dis-$s.txt" "$W/kernel/$b/dis-$s.txt" >"$W/d.txt"; then echo "  identical ($(wc -l <"$W/kernel/$a/dis-$s.txt") instructions)"; else sed 's/^/  /' "$W/d.txt"; fi
    done
  done
  echo "--- strings of the AMD IOMMU driver (strings -n 6 vmlinux | grep -E 'AMD-Vi|amd_iommu|iommu/amd|AMD IOMMU'), old -> new desktop:"
  for n in old-desktop new-desktop; do strings -n 6 "$W/kernel/$n/vmlinux" | grep -E 'AMD-Vi|amd_iommu|iommu/amd|AMD IOMMU' | LC_ALL=C sort -u >"$W/amdstr-$n.txt"; done
  echo "  old: $(wc -l <"$W/amdstr-old-desktop.txt") strings, new: $(wc -l <"$W/amdstr-new-desktop.txt") strings"
  diff "$W/amdstr-old-desktop.txt" "$W/amdstr-new-desktop.txt" | sed 's/^/  /' || true
  section "3e. function and data symbol names, old -> new (System.map; __pfx_/__cfi_ and .cold/.isra/.constprop/.part suffixes folded; full list kernel-symbols.diff)"
  for n in old-desktop new-desktop; do
    awk '{print $3}' "$W/kernel/$n/System.map" | grep -vE '^__(pfx|cfi)_' | sed -E 's/\.(cold|isra|constprop|part|llvm)(\.[0-9]+)*//g' | LC_ALL=C sort -u >"$W/syms-$n.txt"
  done
  { echo "# names only in old-desktop (-) and only in new-desktop (+)"; diff "$W/syms-old-desktop.txt" "$W/syms-new-desktop.txt" | grep -E '^[<>]' | sed 's/^</-/; s/^>/+/'; } >"$LOGS/kernel-symbols.diff" || true
  echo "  old: $(wc -l <"$W/syms-old-desktop.txt") names, new: $(wc -l <"$W/syms-new-desktop.txt"); gone: $(grep -c '^-' "$LOGS/kernel-symbols.diff" || true), new: $(grep -c '^+' "$LOGS/kernel-symbols.diff" || true)"
  echo "  those about IOMMU, LSMs, lockdown, IMA/EVM/IPE, BPF LSM, kexec, module signatures, TPM, EFI, keys, cmdline/bootconfig:"
  grep -iE 'iommu|amd_vi|ivrs|dmar|lockdown|_lsm|lsm_|security_|ima_|evm_|ipe_|integrity|kexec|module_sig|mod_verify|tpm|efi_|_efi|keyring|x509|pkcs7|verify_pefile|cmdline|bootconfig|xbc_|setup_arch|kernel_lockdown' "$LOGS/kernel-symbols.diff" | sed 's/^/    /' || true
  section "3f. the kernel package (rpm, inside a container of each desktop base)"
  for n in old-desktop new-desktop; do echo "--- <$n>"; inbox "$n" inside.sh changelog 2>&1 | sed 's/^/  /'; done
  section "3g. the machine code of every kernel function, old -> new desktop (funcdiff.py; every name that is not the same: kernel-functions.diff)"
  local asked=(amd_iommu_def_domain_type iommu_init_device amd_iommu_probe_device amd_iommu_init_pci security_locked_down lockdown_is_locked_down
    lockdown_lsm_init module_sig_check mod_verify_sig verify_pkcs7_signature pkcs7_parse_message x509_cert_parse x509_get_sig_params
    load_uefi_certs load_moklist_certs kexec_load_permitted __do_sys_kexec_load __do_sys_kexec_file_load kexec_core_sysctl_init init_kexec_sysctl
    kexec_is_in_progress ima_init ima_add_boot_aggregate ima_calc_boot_aggregate ima_restore_measurement_list bpf_lsm_init ipe_audit_enforce
    parse_args next_arg efi_call_rts intel_iommu_init amd_iommu_init_api iommu_subsys_init iommu_set_def_domain_type iommu_dma_setup
    proc_dointvec_minmax_sysadmin yama_ptrace_access_check identity_domain_attach_dev intel_iommu_domain_alloc_second_stage
    iommu_setup_default_domain iommu_get_default_domain_type device_def_domain_type intel_iommu_probe_device)
  show python3 -B -I "$HERE/funcdiff.py" "$W/kernel/old-desktop/vmlinux" "$W/kernel/old-desktop/System.map" "$W/kernel/new-desktop/vmlinux" \
    "$W/kernel/new-desktop/System.map" kernel-functions.diff "${asked[@]}"
  py "$HERE/funcdiff.py" "$W/kernel/old-desktop/vmlinux" "$W/kernel/old-desktop/System.map" "$W/kernel/new-desktop/vmlinux" \
    "$W/kernel/new-desktop/System.map" "$LOGS/kernel-functions.diff" "${asked[@]}" 2>&1
  section "3h. does each kernel still write the lines that 'tgos why' and the crash report read? (tools/kernel-words.py names each one that is missing)"
  for n in old-desktop new-desktop; do run python3 -B -I "$REPO/tools/kernel-words.py" "${MNT[$n]}"; done
}

# ---------------------------------------------------------------------------------------------------------------------
s_kargs() {
  local n p a b f
  section "4a. /usr/lib/bootc/kargs.d of each base"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"
    run ls -la "${MNT[$n]}/usr/lib/bootc/kargs.d"
    for f in "${MNT[$n]}"/usr/lib/bootc/kargs.d/*; do echo "  >>> ${f#"${MNT[$n]}"/}"; sed 's/^/  | /' "$f"; done
  done
  for p in "${PAIRS[@]}" "new-desktop new-nvidia"; do read -r a b <<<"$p"; echo "--- <$a> -> <$b>"; same_or_diff "$a" "$b" usr/lib/bootc/kargs.d; done
  section "4b. other places that hold kernel parameters or the boot menu"
  for p in "${PAIRS[@]}"; do
    read -r a b <<<"$p"; echo "--- <$a> -> <$b>"
    for f in usr/lib/kernel/cmdline etc/kernel/cmdline usr/lib/kernel/install.conf etc/kernel/install.conf usr/lib/ostree/prepare-root.conf \
             etc/ostree/prepare-root.conf etc/default/grub usr/lib/bootupd/grub2-static etc/grub.d usr/lib/kernel/install.d usr/lib/dracut/dracut.conf.d \
             etc/dracut.conf.d usr/lib/modprobe.d etc/modprobe.d usr/lib/modules-load.d etc/modules-load.d; do
      same_or_diff "$a" "$b" "$f"
    done
  done
  section "4c. bazzite-hardware-setup (Bazzite's first-start script that adds kernel parameters per PC)"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>: $(sha256sum <"${MNT[$n]}/usr/libexec/bazzite-hardware-setup" | cut -c1-64) usr/libexec/bazzite-hardware-setup; unit: $(sha256sum <"${MNT[$n]}/usr/lib/systemd/system/bazzite-hardware-setup.service" | cut -c1-64)"
    echo "  lines with kargs / --append / --delete / KARG / rpm-ostree / bootc / grubby:"
    grep -nE 'kargs|--append|--delete|KARG|rpm-ostree|bootc |grubby' "${MNT[$n]}/usr/libexec/bazzite-hardware-setup" | sed 's/^/    /' || true
  done
  for p in "${PAIRS[@]}" "new-desktop new-nvidia"; do
    read -r a b <<<"$p"; echo "--- <$a> -> <$b>"
    same_or_diff "$a" "$b" usr/libexec/bazzite-hardware-setup
    same_or_diff "$a" "$b" usr/lib/systemd/system/bazzite-hardware-setup.service
  done
  section "4d. every text file in the base that changes kernel parameters (grep -rlIE 'rpm-ostree kargs|bootc kargs|kargs --|--append-if-missing|grubby')"
  for n in "${NAMES[@]}"; do
    (cd "${MNT[$n]}" && grep -rlIE 'rpm-ostree kargs|bootc kargs|kargs --|--append-if-missing|grubby' usr/libexec usr/bin usr/share/ublue-os usr/lib/systemd etc/profile.d \
       usr/lib/bootc usr/share/yafti 2>/dev/null | grep -v '^usr/share/ublue-os/docs/' | LC_ALL=C sort >"$W/kargs-writers-$n.txt") || true
    echo "--- <$n>: $(wc -l <"$W/kargs-writers-$n.txt") files"; sed 's/^/  /' "$W/kargs-writers-$n.txt"
  done
  for p in "${PAIRS[@]}"; do
    read -r a b <<<"$p"; echo "--- <$a> -> <$b>, for each of these files"
    while IFS= read -r f; do same_or_diff "$a" "$b" "$f"; done < <(LC_ALL=C sort -u "$W/kargs-writers-$a.txt" "$W/kargs-writers-$b.txt")
  done
  section "4e. who runs /usr/bin/nvidia-boot-update in the NVIDIA bases (rpm scriptlets and triggers, units, scripts; inside a container of each)"
  for n in old-nvidia new-nvidia; do echo "--- <$n>"; inbox "$n" inside.sh nvidiaboot 2>&1 | sed 's/^/  /'; done
  section "4f. TGOS's own command-line rules on the words the new bases bring (k6_probe.py; a model of the line, not a boot)"
  show python3 -B -I "$HERE/k6_probe.py"
  py "$HERE/k6_probe.py" 2>&1
  section "4g. the protected parameters the TGOS build would generate from each base's kernel (image/build/gen-kargs.py, output into the lab folder only)"
  for n in "${NAMES[@]}"; do                                             # a folder each: gen-kargs.py also reads the other files beside its own, the base's parameters
    rm -rf "$W/gen-kargs-$n"; cp -r "${MNT[$n]}/usr/lib/bootc/kargs.d" "$W/gen-kargs-$n"
    run python3 -B -I "$REPO/image/build/gen-kargs.py" --conf "$REPO/data/protected-kargs.conf" --modules "${MNT[$n]}/usr/lib/modules" \
      --out "$W/gen-kargs-$n/10-tgos-protected.toml" --report "$W/gen-kargs-$n.json" >"$W/gen-kargs-$n.log"
    echo "--- <$n>: $(grep -m1 '^# Kernel' "$W/gen-kargs-$n/10-tgos-protected.toml" || echo "STOPS THE BUILD: $(tail -n 2 "$W/gen-kargs-$n.log")")"
  done
  for p in "${PAIRS[@]}" "new-desktop new-nvidia"; do
    read -r a b <<<"$p"; echo "--- generated file <$a> -> <$b>:"
    diff "$W/gen-kargs-$a/10-tgos-protected.toml" "$W/gen-kargs-$b/10-tgos-protected.toml" | sed 's/^/  /' || true
  done
  echo "--- the file for <new-desktop>:"; sed 's/^/  | /' "$W/gen-kargs-new-desktop/10-tgos-protected.toml"
}

# ---------------------------------------------------------------------------------------------------------------------
s_userspace() {
  local n p a b
  section "5a. the package list of each base (rpm -qa inside a container of the image; the lists are rpm-NAME.txt)"
  for n in "${NAMES[@]}"; do
    show podman run --rm --pull=never --network=none -v "$HERE/inside.sh:/compare/inside.sh:ro" --entrypoint /bin/bash "${REF[$n]}" /compare/inside.sh rpmqa
    inbox "$n" inside.sh rpmqa >"$W/rpm-$n.txt" 2>"$W/rpm-$n.err" || true
    cp "$W/rpm-$n.txt" "$LOGS/rpm-$n.txt"
    echo "  <$n>: $(wc -l <"$W/rpm-$n.txt") packages; stderr: $(head -c 300 "$W/rpm-$n.err")"
  done
  section "5b. the programs TGOS depends on: rpm -q and their own --version (inside a container of each base)"
  for n in "${NAMES[@]}"; do echo "--- <$n>"; inbox "$n" inside.sh versions 2>&1 | sed 's/^/  /'; done
  section "5c. package list, old -> new (rpmdiff.py), and new desktop -> new NVIDIA"
  for p in "${PAIRS[@]}" "new-desktop new-nvidia"; do
    read -r a b <<<"$p"; echo "--- <$a> -> <$b>"
    show python3 -B -I "$HERE/rpmdiff.py" "rpm-$a.txt" "rpm-$b.txt"
    py "$HERE/rpmdiff.py" "$W/rpm-$a.txt" "$W/rpm-$b.txt" 2>&1
  done
}

# ---------------------------------------------------------------------------------------------------------------------
s_bazzite() {
  local n p a b f u
  local paths=(usr/share/ublue-os/just usr/share/ublue-os/justfile usr/share/ublue-os/motd usr/share/yafti usr/share/applications/io.github.ublue_os.yafti_gtk.desktop
    usr/bin/yafti_gtk.py etc/bazzite-updater usr/share/bazzite-updater usr/bin/bazzite-rollback-helper usr/bin/brh usr/bin/bruh usr/share/ublue-os/update-services etc/containers
    etc/pki/containers usr/share/containers usr/lib/os-release usr/share/ublue-os/image-info.json
    usr/bin/uupd usr/lib/uupd usr/libexec/uupd-update usr/share/polkit-1/rules.d/uupd.rules etc/uupd
    usr/lib/systemd/system/uupd.service usr/lib/systemd/system/uupd.timer usr/lib/systemd/system/uupd-manual.service
    usr/lib/systemd/system/bootc-fetch-apply-updates.service usr/lib/systemd/system/bootc-fetch-apply-updates.timer
    usr/lib/systemd/system/rpm-ostreed.service usr/lib/systemd/system/rpm-ostreed-automatic.service usr/lib/systemd/system/rpm-ostreed-automatic.timer
    usr/lib/systemd/system/ostree-finalize-staged.service usr/lib/systemd/system/bootc-finalize-staged.service usr/lib/systemd/system/bootloader-update.service
    etc/rpm-ostreed.conf usr/lib/systemd/system-preset etc/systemd/system-preset usr/lib/systemd/system/timers.target.wants etc/systemd/system/timers.target.wants
    etc/systemd/system/multi-user.target.wants usr/share/ublue-os/signing usr/lib/greenboot etc/greenboot usr/share/ublue-os/bazzite
    usr/lib/systemd/system/greenboot-healthcheck.service usr/lib/systemd/system/greenboot-set-rollback-trigger.service usr/lib/systemd/system/greenboot-success.target
    usr/share/wireplumber/wireplumber.conf.d usr/share/polkit-1/actions etc/xdg/kdeglobals)
  section "6a. Bazzite's files that TGOS replaces, rewrites, checks or depends on: old -> new, per variant (diff -ru --no-dereference)"
  for p in "${PAIRS[@]}"; do
    read -r a b <<<"$p"; echo "--- <$a> -> <$b>"
    for f in "${paths[@]}"; do same_or_diff "$a" "$b" "$f"; done
  done
  echo "--- the same files, <new-desktop> -> <new-nvidia> (what the NVIDIA base has of its own)"
  for f in usr/share/ublue-os/just usr/share/yafti etc/bazzite-updater usr/share/bazzite-updater usr/bin/bazzite-rollback-helper etc/containers usr/lib/bootc/kargs.d usr/lib/os-release; do
    same_or_diff new-desktop new-nvidia "$f"
  done
  section "6b. the units behind TGOS's drop-ins, and the update timers that are switched on"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"
    for u in uupd.service uupd-manual.service rpm-ostreed.service bootc-fetch-apply-updates.service uupd.timer bootc-fetch-apply-updates.timer rpm-ostreed-automatic.timer; do
      f="${MNT[$n]}/usr/lib/systemd/system/$u"
      echo "  $u: $([[ -e $f ]] && echo "present, sha256 $(sha256sum <"$f" | cut -c1-16)" || echo ABSENT); drop-in folders: $(ls -d "${MNT[$n]}"/usr/lib/systemd/system/$u.d "${MNT[$n]}"/etc/systemd/system/$u.d 2>/dev/null | sed "s#${MNT[$n]}/##" | tr '\n' ' ')"
    done
    echo "  timers switched on: $(ls "${MNT[$n]}"/etc/systemd/system/timers.target.wants "${MNT[$n]}"/usr/lib/systemd/system/timers.target.wants 2>/dev/null | grep -E 'uupd|bootc|rpm-ostree|ostree' | tr '\n' ' ')"
    echo "  presets naming them: $(grep -rhE 'uupd|bootc|rpm-ostree' "${MNT[$n]}"/usr/lib/systemd/system-preset "${MNT[$n]}"/etc/systemd/system-preset 2>/dev/null | tr '\n' ';')"
    echo "  ExecStart of uupd.service: $(grep -h '^ExecStart' "${MNT[$n]}/usr/lib/systemd/system/uupd.service" 2>/dev/null)"
    echo "  uupd config: $(ls "${MNT[$n]}"/etc/uupd "${MNT[$n]}"/usr/lib/uupd 2>/dev/null | tr '\n' ' ')"
  done
  section "6b2. programs that run with more rights than the person who starts them (image/build/root-programs.py stops the build at one that nobody read, D-231)"
  for p in "${PAIRS[@]}"; do
    read -r a b <<<"$p"; echo "--- <$a> -> <$b>"
    diff <(cd "${MNT[$a]}" && find . -xdev -type f -perm /6000 -printf '%m %p\n' | sort -k2) <(cd "${MNT[$b]}" && find . -xdev -type f -perm /6000 -printf '%m %p\n' | sort -k2) || true
  done
  section "6c. uupd (the daily update that TGOS's drop-ins steer) and Bazzite's updater: versions, flags, effective configuration (inside a container of each)"
  for n in "${NAMES[@]}"; do
    echo "--- <$n>"; inbox "$n" inside.sh updater 2>&1 | sed 's/^/  /'
    for f in etc/uupd/config.json usr/lib/uupd/config.json usr/lib/uupd/config.json.rpmnew; do
      [[ -f "${MNT[$n]}/$f" ]] && { echo "  >>> $f (sha256 $(sha256sum <"${MNT[$n]}/$f" | cut -c1-16))"; sed 's/^/  | /' "${MNT[$n]}/$f"; }
    done
  done
  echo "--- what the two programs say about rollback, rebase, switch, bootc and rpm-ostree, old -> new desktop"
  echo "    uupd (Go: one long string table): grep -aoE '.{0,50}(rollback|rebase|bootc (upgrade|switch|rollback)|rpm-ostree (upgrade|rebase|rollback|deploy)|ostree admin|--apply).{0,50}'"
  echo "    bazzite-updater (Qt: ASCII and UTF-16 strings): { strings -a -n 3; strings -a -n 3 -el; } | grep -iE 'rpm-ostree|bootc|rebase|rollback|reset|uninstall|layered|remove (all|selected)|switch|brh|helper|kargs'"
  echo "      | grep -vE '^\*N|QmlCacheGeneratedCode|^_ZN'   (generated QML and library symbol names left out)"
  for f in usr/bin/uupd usr/bin/bazzite-updater; do
    for n in old-desktop new-desktop; do
      if [[ $f == */uupd ]]; then
        grep -aoE '.{0,50}(rollback|rebase|bootc (upgrade|switch|rollback)|rpm-ostree (upgrade|rebase|rollback|deploy)|ostree admin|--apply).{0,50}' "${MNT[$n]}/$f" \
          | tr -c '[:print:]\n' '.' | LC_ALL=C sort -u >"$W/strings-${f##*/}-$n.txt" || true
      else
        { strings -a -n 3 "${MNT[$n]}/$f"; strings -a -n 3 -el "${MNT[$n]}/$f"; } \
          | grep -iE 'rpm-ostree|bootc|rebase|rollback|reset|uninstall|layered|remove (all|selected)|switch|brh|helper|kargs' \
          | grep -vE '^\*N|QmlCacheGeneratedCode|^_ZN' | LC_ALL=C sort -u >"$W/strings-${f##*/}-$n.txt" || true
      fi
    done
    echo "  $f: $(wc -l <"$W/strings-${f##*/}-old-desktop.txt") -> $(wc -l <"$W/strings-${f##*/}-new-desktop.txt") matching strings; in both:"
    comm -12 "$W/strings-${f##*/}-old-desktop.txt" "$W/strings-${f##*/}-new-desktop.txt" | sed 's/^/      = /' | head -60
    echo "  only old (-) / only new (+):"
    diff "$W/strings-${f##*/}-old-desktop.txt" "$W/strings-${f##*/}-new-desktop.txt" | grep -E '^[<>]' | sed 's/^</      -/; s/^>/      +/' | head -60 || true
  done
  section "6d. the other build steps that read the base: branding.py on a copy of os-release, and build.sh's runtime NEED list"
  for n in old-desktop new-desktop old-nvidia new-nvidia; do
    cp "${MNT[$n]}/usr/lib/os-release" "$W/os-release-$n"
    show python3 -B -I "$REPO/image/build/branding.py" --os-release "$W/os-release-$n" --tgos-version 9.9.9 --image-version "45.x-tgos.9.9.9" \
      --base-image "${REF[$n]}" --build-id compare --info-out "$W/image-info-$n.json"
    python3 -B -I "$REPO/image/build/branding.py" --os-release "$W/os-release-$n" --tgos-version 9.9.9 --image-version "45.x-tgos.9.9.9" \
      --base-image "${REF[$n]}" --build-id compare --info-out "$W/image-info-$n.json" >/dev/null 2>"$W/branding-$n.err"
    echo "  <$n>: exit status $?; $(grep -E '^(VERSION|BUILD_ID|TGOS_BASE_VERSION)=' "$W/os-release-$n" | tr '\n' ' ') $(head -c 200 "$W/branding-$n.err")"
  done
  echo "--- image/build/build.sh NEED list, in the package list of each base (rpm-NAME.txt):"
  for n in "${NAMES[@]}"; do
    printf '  <%s>:' "$n"
    for p in python3 python3-cryptography python3-pyyaml tpm2-tools mokutil grub2-tools grub2-tools-minimal util-linux systemd; do
      v=$(awk -F'\t' -v p="$p" '$1==p{print $2; exit}' "$W/rpm-$n.txt" 2>/dev/null); printf ' %s=%s' "$p" "${v:-MISSING}"
    done
    echo
  done
  section "6e. update-source.py and rollback-check.py on each base (bazzite_sim.py, run with the base's own python3 inside a container of the base)"
  for n in "${NAMES[@]}"; do
    show podman run --rm --pull=never --network=none -v "$REPO:/repo:ro" --entrypoint python3 "${REF[$n]}" -B -I /repo/lab/compare-bases/bazzite_sim.py /var/tmp/tgos-sim "$n=/"
    podman run --rm --pull=never --network=none -v "$REPO:/repo:ro" --entrypoint python3 "${REF[$n]}" -B -I /repo/lab/compare-bases/bazzite_sim.py \
      /var/tmp/tgos-sim "$n=/" 2>&1
    echo "(exit status $?)"
  done
}

# ---------------------------------------------------------------------------------------------------------------------
s_buildtools() {
  local n p a b t
  section "7a. the labels of each base (podman image inspect)"
  for n in "${NAMES[@]}"; do
    podman image inspect "${REF[$n]}" --format '{{range $k, $v := .Labels}}{{$k}}={{$v}}{{"\n"}}{{end}}' | grep -v '^$' | LC_ALL=C sort >"$W/labels-$n.txt"
    echo "--- <$n>: $(wc -l <"$W/labels-$n.txt") labels"; sed 's/^/  /' "$W/labels-$n.txt"
  done
  for p in "${PAIRS[@]}"; do read -r a b <<<"$p"; echo "--- labels <$a> -> <$b>"; diff "$W/labels-$a.txt" "$W/labels-$b.txt" | sed 's/^/  /' || true; done
  echo "--- labels of the bases that image/Containerfile does NOT set again (so a TGOS image inherits them):"
  grep -oE '^ *(LABEL )?[a-z0-9.-]+="' "$REPO/image/Containerfile" | sed -E 's/^ *(LABEL )?//; s/="$//' | LC_ALL=C sort -u >"$W/tgos-labels.txt"
  for n in old-desktop new-desktop old-nvidia new-nvidia; do
    echo "  <$n>: $(cut -d= -f1 "$W/labels-$n.txt" | LC_ALL=C sort -u | comm -23 - "$W/tgos-labels.txt" | tr '\n' ' ')"
  done
  section "7b. the label io.buildah.version: the bases"
  for n in "${NAMES[@]}"; do echo "  <$n>: $(podman image inspect "${REF[$n]}" --format '{{index .Labels "io.buildah.version"}}')"; done
  section "7c. the build tools: the lab's, and those of the old and new desktop base (= TOOLS of .github/scripts/common.sh, GitHub's build)"
  echo "--- the lab"
  run podman --version
  run skopeo --version
  run rpm -q podman skopeo buildah containers-common crun conmon
  echo "\$ rpm -q --provides podman skopeo | grep -iE 'buildah|containers/(image|storage|common)|klauspost/compress'"
  rpm -q --provides podman skopeo | grep -iE 'buildah|containers/(image|storage|common)|klauspost/compress' | sed 's/^/  /' || true
  for n in old-desktop new-desktop; do
    echo "--- <$n> (inside a container of the base)"
    inbox "$n" inside.sh versions 2>&1 | grep -A3 -E '^\$ (podman|skopeo|buildah) --version|^\$ rpm -q --provides' | sed 's/^/  /' || true
    inbox "$n" inside.sh versions 2>&1 | grep -E '^(podman|skopeo|buildah|containers-common|crun|conmon|python3)-[0-9]' | sed 's/^/  /' || true
  done
  section "7d. containers' configuration in the bases that the build on GitHub reads (old -> new desktop): /usr/share/containers, /etc/containers"
  same_or_diff old-desktop new-desktop usr/share/containers
  same_or_diff old-desktop new-desktop etc/containers
  echo "--- the lab's own /usr/share/containers/containers.conf, compression settings:"
  grep -nE '^\s*#?\s*compression_(format|level)' /usr/share/containers/containers.conf | sed 's/^/  /' || true
  for n in old-desktop new-desktop; do
    echo "--- <$n> compression settings:"; grep -rnE '^\s*#?\s*compression_(format|level)' "${MNT[$n]}/usr/share/containers" "${MNT[$n]}/etc/containers" 2>/dev/null | sed "s#${MNT[$n]}/##; s/^/  /" || true
  done
}

s_flaws() {  # the only section that needs the network: the kernel project's CVE records, about 700 MB on the disk
  local old new from=https://git.kernel.org/pub/scm/linux/security/vulns.git tool=("$REPO/tools/kernel-flaws.py" --records "$W/vulns" --closed "$REPO/image/files/usr/lib/modprobe.d")
  section "8. published flaws of the kernels, by the kernel project's CVE records (tools/kernel-flaws.py; a fix that Fedora or Bazzite took in early is not seen)"
  rm -rf "$W/vulns"
  show git clone -q --depth 1 "$from" "$W/vulns"
  git clone -q --depth 1 "$from" "$W/vulns" || { echo "NOT COMPARED: the records could not be fetched"; return; }
  echo "the newest record's date: $(git -C "$W/vulns" log -1 --format=%cI)"
  old=$(kver old-desktop) new=$(kver new-desktop)
  echo "--- what the new base repairs: <old-desktop>'s kernel $old, and how many of its flaws $new does not have"
  py "${tool[@]}" --base "${MNT[old-desktop]}" --other "$new" | sed -n 1,2p || echo "NOT COMPARED"
  echo "--- what the new base still has, and what came with it (\"not in\" the old version): <new-desktop>'s kernel $new"
  py "${tool[@]}" --base "${MNT[new-desktop]}" --other "$old" || echo "NOT COMPARED"
  [[ $(kver new-nvidia) == "$new" ]] || echo "THE NVIDIA BASE HAS ANOTHER KERNEL: $(kver new-nvidia)"
}

s_awaited() {  # exit status 1 of the tool is an answer for a person to read (ARRIVED, PARTLY, LOOK AGAIN), and 2 means that it could not find out; neither stops the comparison
  local n
  section "9. repairs that TGOS waits for a base to bring: are they in the new bases? (tools/awaited-repairs.py; docs/build-and-test.md, \"Changing the base\")"
  for n in new-desktop new-nvidia; do
    echo "--- <$n>"
    run python3 -B -I "$REPO/tools/awaited-repairs.py" --root "${MNT[$n]}"
  done
}

# ---------------------------------------------------------------------------------------------------------------------
mount_all
trap umount_all EXIT
for s in "${SECTIONS[@]}"; do
  declare -F "s_$s" >/dev/null || { echo "unknown section $s" >&2; continue; }
  echo "[$(date -u +%H:%M:%SZ)] section $s -> $s.txt"
  ( set +e; legend; echo "# lab/compare-bases/compare.sh $s"; "s_$s"; true ) 2>&1 | tidy >"$LOGS/$s.txt" || echo "section $s: exit status $?" >&2
done
echo "[$(date -u +%H:%M:%SZ)] done"
! grep -n "STOPS THE BUILD" "$LOGS"/*.txt                                 # exit status 1 if the image could not be built on one of the bases
