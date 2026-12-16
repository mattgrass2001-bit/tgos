#!/usr/bin/bash
# E-270 + E-272 (KI-06, KI-118): the release thread's lab case of evidence/fixes/installer-firmware/README.md, from the lab clone of dev at
# 750f390 or later (#149 and #153 in it), never into the released 0.1.8 folder (--out), never published.
#   1. Equivalence of the definitions: bootc-image-builder's anaconda-iso manifest (from `build`, stopped once it has saved the
#      manifest: `manifest` has no --force-repo) with image-iso.sh's --force-repo arguments: B and B2 without the switch around A (a
#      copy of image/installer/bib-defs without its four `# TGOS` lines, through IMAGE_BUILDER_EXPERIMENTAL=yamldir) and C (the real
#      bib-defs, a positive control). A must equal B apart from what differs between B and B2; C must differ. Also: the copy's files
#      against UPSTREAM.sha256.
#   2. The build: lab/image-iso.sh --iso --iso-unattended --out OUT (EVID=EV/iso-evidence): it must pass check_installer_firmware;
#      the sizes of the ISO, initrd.img and install.img against 0.1.8's; the MediaTek Wi-Fi drivers named in the firmware report.
#   3. A VM install of the unattended ISO (lab/image-install-test.sh, the VM tgos-iso): installs, first start, tgos status.
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
EV=/srv/tgos-lab/work/e270-evidence; OUT=$LAB_IMAGES/e270-dev-$(git rev-parse --short HEAD); IMAGE=localhost/tgos:dev; W=/srv/tgos-lab/work/e270-tmp
BIB=$(sed -n 's/^BIB=//p' lab/image-iso.sh | head -1); BUILD=$LAB_ROOT/build   # as image-iso.sh sets them
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
pgrep -f "bootc-image-builder|osbuild" >/dev/null && { echo "!! another image build runs"; exit 1; }
f=$(df -BG --output=avail /srv | tail -1 | tr -dc 0-9); echo "free on /srv: $f GB"; [[ $f -ge 60 ]] || { echo "!! less than 60 GB free"; exit 1; }
for c in 85b0111e 750f3903; do git merge-base --is-ancestor $c HEAD || { echo "!! the lab clone lacks $c"; exit 1; }; done
echo "lab clone: $(git rev-parse --short HEAD); image $IMAGE $(podman image inspect $IMAGE --format '{{.Id}}' | cut -c1-12), version $(podman image inspect $IMAGE --format '{{ index .Labels "org.opencontainers.image.version" }}'); bib $BIB"
[[ -e $EV || -e $OUT || -e $W ]] && { echo "!! $EV, $OUT or $W exists from an earlier run"; exit 1; }
mkdir -p $EV $OUT $W
cp $LAB_IMAGES/tgos/lab-console-password $OUT/ && chmod 600 $OUT/lab-console-password   # the lab's console password, as the other lab ISOs

step "1. the definitions: a copy without the four # TGOS lines, against bootc-image-builder's own"
cp -r image/installer/bib-defs $W/defs-upstream
grep -rn "# TGOS" $W/defs-upstream --include=*.yaml | cut -c1-160 | tee $EV/tgos-lines.txt
sed -i '/# TGOS (KI-/d' $W/defs-upstream/fedora/imagetypes.yaml
echo "removed: $(diff image/installer/bib-defs/fedora/imagetypes.yaml $W/defs-upstream/fedora/imagetypes.yaml | grep -c '^<') lines"
( cd $W/defs-upstream && grep -v '^#' UPSTREAM.sha256 | sha256sum -c - 2>&1; echo "sha256sum -c exit ${PIPESTATUS[1]}" ) | tee $EV/upstream-sha256-check.txt
FORCE=(); while read -r r; do FORCE+=(--force-repo "$r"); done < <(sed -n '/^FEDORA_REPOS=(/,/)/p' lab/image-iso.sh | grep -o 'https://[^ )]*')
echo "force-repo: ${FORCE[*]}"
CFG=$BUILD/bib-config/config-interactive.toml; [[ -f $CFG ]] || { echo "!! no $CFG (an earlier --iso build writes it)"; exit 1; }
# bootc-image-builder's `manifest` has no --force-repo (bib_cmd.go: the flag is on `build` only; lab/image-bib-probe.sh says so too), and
# without it a payload with ID=tgos finds no repositories. So each manifest comes from `build`, stopped as soon as it has saved
# /output/manifest-anaconda-iso.json ("Building manifest-anaconda-iso.json" with --progress verbose), in scratch /output and /store folders.
manifest() {  # NAME [defs dir]: writes $W/manifest-NAME.json and $EV/manifest-NAME.log
  local n=$1 d=(); [[ $# -gt 1 ]] && d=(-v "$2:/tgos-bib-defs:ro" -e IMAGE_BUILDER_EXPERIMENTAL=yamldir=/tgos-bib-defs)
  mkdir -p $W/out-$n $W/store-$n; local s=$SECONDS
  podman run -d --name e270-mf-$n --privileged --pull=never --cpuset-cpus "${BIB_CPUS:-0-9}" --security-opt label=type:unconfined_t \
    -v /var/lib/containers/storage:/var/lib/containers/storage -v $W/out-$n:/output -v $W/store-$n:/store -v "$BUILD/bib-rpmmd:/rpmmd" \
    -v "$CFG:/config.toml:ro" "${d[@]}" "$BIB" --log-level info build --type anaconda-iso --rootfs btrfs --progress verbose "${FORCE[@]}" "$IMAGE" >/dev/null
  while :; do
    podman logs e270-mf-$n >$W/mf-$n.log 2>&1
    grep -q 'Building manifest-anaconda-iso.json' $W/mf-$n.log && break
    [[ $(podman inspect -f '{{.State.Running}}' e270-mf-$n 2>/dev/null) == true ]] || break
    (( SECONDS - s > 1200 )) && break
    sleep 2
  done
  podman rm -f e270-mf-$n >/dev/null 2>&1; cp $W/mf-$n.log $EV/manifest-$n.log
  cp $W/out-$n/manifest-anaconda-iso.json $W/manifest-$n.json 2>/dev/null || : >$W/manifest-$n.json
  rm -rf $W/out-$n $W/store-$n
  echo "manifest $n: $(( SECONDS - s )) s, $(wc -c <$W/manifest-$n.json) bytes, override read: $(grep -c 'using experimental override dir' $EV/manifest-$n.log)"
}
# B and B2 (no switch) around A (the copy without the four lines) and C (the real bib-defs, a positive control that must differ)
manifest B; manifest A $W/defs-upstream; manifest C $PWD/image/installer/bib-defs; manifest B2
python3 -I - $W $EV <<'PY' | tee $EV/manifest-compare.txt
import json, re, sys
W, EV = sys.argv[1], sys.argv[2]
def flat(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items(): yield from flat(v, f"{p}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from flat(v, f"{p}[{i}]")
    else: yield p, o
M, ok = {}, True
for n in ("B", "A", "C", "B2"):
    try: M[n] = dict(flat(json.load(open(f"{W}/manifest-{n}.json"))))
    except Exception as e: print(f"manifest {n}: not readable ({e})"); ok = False
    over = open(f"{EV}/manifest-{n}.log", errors="replace").read().count("using experimental override dir")
    want = n in ("A", "C")
    if (over > 0) != want: print(f"manifest {n}: the override was {'not ' if want else ''}read ({over})"); ok = False
if not ok: print("RESULT: not conclusive (a manifest is missing, or the switch did not act as expected)"); sys.exit(0)
def d(x, y): return {k for k in set(M[x]) | set(M[y]) if M[x].get(k) != M[y].get(k)}
noise = d("B", "B2"); ab = d("A", "B"); cb = d("C", "B")
pkgs = lambda ks: sorted({str(M["C"].get(k) or M["B"].get(k))[:60] for k in ks if re.search(r"packages|references|sources|rpm", k)})
print(f"leaves: B {len(M['B'])}, A {len(M['A'])}, C {len(M['C'])}, B2 {len(M['B2'])}")
print(f"B against B2 (what changes between runs): {len(noise)}"); [print("   noise:", k, "|", str(M['B'].get(k))[:60], "|", str(M['B2'].get(k))[:60]) for k in sorted(noise)[:20]]
print(f"A against B: {len(ab)} differ; not explained by B against B2: {len(ab - noise)}"); [print("   A/B:", k, "|", str(M['A'].get(k))[:60], "|", str(M['B'].get(k))[:60]) for k in sorted(ab - noise)[:20]]
print(f"C against B (positive control, the four firmware lines): {len(cb)} differ")
for k in sorted(cb)[:15]: print("   C/B:", k, "|", str(M['C'].get(k))[:70], "|", str(M['B'].get(k))[:70])
cpk = [str(v) for k, v in M["C"].items() if isinstance(v, str) and re.search(r"(amd|intel|nvidia)-gpu-firmware|mt7xxx-firmware", v)]
bpk = [str(v) for k, v in M["B"].items() if isinstance(v, str) and re.search(r"(amd|intel|nvidia)-gpu-firmware|mt7xxx-firmware", v)]
print(f"firmware package names in C: {len(cpk)}, in B: {len(bpk)}; e.g. {sorted(set(cpk))[:6]}")
if any(re.search(r"packages|references|sources", k) for k in noise): print("RESULT: not conclusive (package lists changed between B and B2)")
elif ab - noise: print("RESULT: A and B differ")
elif not cb: print("RESULT: not conclusive (the positive control C does not differ from B)")
else: print("RESULT: A equals B apart from run-to-run differences, and C differs from B (the comparison sees the four lines)")
PY

step "2. the ISOs: EVID=$EV/iso-evidence lab/image-iso.sh --iso --iso-unattended --out $OUT"
s=$(date +%s); EVID=$EV/iso-evidence bash lab/image-iso.sh --iso --iso-unattended --out $OUT >$EV/image-iso.log 2>&1; rc=$?
echo "image-iso exit $rc after $(( $(date +%s) - s )) s"; tail -8 $EV/image-iso.log | cut -c1-220
ls -l $OUT | grep -v lab-console-password | tee $EV/out-files.txt
for iso in $OUT/*.iso; do
  case $iso in *-installer.iso) ref=6,214,385,664;; *-LAB-unattended.iso) ref=6,214,234,112;; *) ref="?";; esac
  echo "== $(basename $iso): $(stat -c %s $iso) bytes (0.1.8's same ISO: $ref)"
  for n in initrd.img install.img; do xorriso -indev "$iso" -find / -name $n -exec lsdl -- 2>/dev/null | grep "$n"; done
done | tee $EV/sizes.txt
echo "(0.1.8: initrd.img 126,701,912 and install.img 1,044,692,992 bytes)" | tee -a $EV/sizes.txt
for f in $EV/iso-evidence/installer-firmware-*.txt; do echo "== $(basename $f)"; grep -iE '^# images/|mt79|mediatek|RESULT|PASS|FAIL' "$f" | cut -c1-200; done | tee $EV/firmware-report-excerpt.txt
for iso in $OUT/*.iso; do   # MediaTek firmware in the initrd itself (the tool checks it in install.img only)
  xorriso -osirrox on -indev "$iso" -extract /images/pxeboot/initrd.img $W/initrd.img 2>/dev/null
  echo "== $(basename $iso)"; python3 -I -c 'import importlib.util as u,sys; s=u.spec_from_file_location("fw",sys.argv[1]); m=u.module_from_spec(s); s.loader.exec_module(m); ns=[n for n,k in m.initrd_names(open(sys.argv[2],"rb").read()) if k=="f" and "lib/firmware/mediatek/" in n]; print(len(ns),"files under lib/firmware/mediatek/ in the initrd"); print("\n".join(ns[:40]))' tools/installer-firmware-check.py $W/initrd.img
  rm -f $W/initrd.img
done 2>&1 | tee $EV/initrd-mediatek.txt
[[ $rc == 0 ]] || { echo "!! the ISO build failed"; exit 1; }

step "3. a VM install of the unattended ISO (tgos-iso)"
U=$(ls $OUT/*-LAB-unattended.iso | head -1); mkdir -p $EV/install
EV=$EV/install bash lab/image-install-test.sh "$U" 2>&1 | tail -30
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); v=d.get("verdict"); print("tgos status verdict:", v.get("state") if isinstance(v,dict) else v)' $EV/install/tgos-iso-status.json 2>&1
lab/vm-stop.sh tgos-iso 2>&1 | tail -1
rm -rf $W
echo "##### e270 done $(date -u +%T)"
