#!/usr/bin/env bash
# Offline tests of TGOS image pieces INSIDE the built image (podman run --network=none; nothing is booted).
#
#   lab/image-offline-tests.sh ks [IMAGE]                 -> evidence/M4/ks-protected-kargs-test.txt
#       The Python logic of image/installer/protected-kargs.ks (ISO %post that applies kargs.d) against a fake
#       /boot and a FAKE `ostree admin instutil set-kargs --merge`: parameter selection, idempotence, fail-closed
#       checks. The real ostree command is only exercised by an actual installation (milestone M5).
#   lab/image-offline-tests.sh grubenv [IMAGE]            -> evidence/M4/grubenv-compat-test.txt
#       tgos.mode's GRUB environment block reader/writer against the image's own grub2-editenv.
#   lab/image-offline-tests.sh mokcheck [IMAGE]           -> evidence/M4/mok-check-test.txt
#       tgos-mok-check against real and crafted MokListRT contents (well-known, self-made, empty, malformed, absent).
#   lab/image-offline-tests.sh bootentries BOOTCOPY [IMAGE] [NAME] -> evidence/M4/bootentries-<NAME>.txt
#       `tgos bootentries regenerate --dry-run` and `tgos mode status` on a read-only copy of a real /boot (e.g. the
#       one lab/image-inspect.sh copied out of the qcow2): the exact General entries the first boot will write.
#       Since round 4 only TGOS deployments get an entry, found through each BLS entry's ostree= bootlink: the test
#       builds a fake sysroot whose bootlinks all point at the image's own root (a TGOS deployment root).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman awk
EVID="$REPO/evidence/M4"; mkdir -p "$EVID"
W="$LAB_ROOT/build/offline-tests"; mkdir -p "$W"

test_ks() {
  local image="${1:-localhost/tgos:dev}" d="$W/ks"
  rm -rf "$d"; mkdir -p "$d"
  awk '/^python3 -I - <<.PY.$/{f=1;next} /^PY$/{f=0} f' "$REPO/image/installer/protected-kargs.ks" >"$d/post.py"
  [[ -s "$d/post.py" ]] || die "could not extract the %post Python from protected-kargs.ks"
  cat >"$d/ostree" <<'SH'
#!/bin/bash
# fake ostree: "admin instutil set-kargs --merge ARGS..." appends ARGS to the options of the only BLS entry
[[ "$1 $2 $3 $4" == "admin instutil set-kargs --merge" ]] || { echo "fake ostree: unexpected arguments: $*" >&2; exit 2; }
shift 4
echo "fake ostree: set-kargs --merge $*"
[[ -n "${FAKE_OSTREE_NOOP:-}" ]] && exit 0
f=$(ls /boot/loader/entries/*.conf)
sed -i "s|^options .*|& $*|" "$f"
SH
  chmod 0755 "$d/ostree"
  podman run --rm --network=none -v "$d:/t:ro" --entrypoint /bin/bash "$image" -c '
    set -u
    entry() { rm -rf /boot/loader /boot/loader.0; mkdir -p /boot/loader.0/entries; ln -sfn loader.0 /boot/loader
      printf "title TGOS (ostree:0)\nversion 1\noptions root=UUID=abc rw rootflags=subvol=root vconsole.keymap=us\nlinux /ostree/x/vmlinuz\ninitrd /ostree/x/initramfs.img\n" >/boot/loader.0/entries/ostree-1-default.conf; }
    export PATH=/t:$PATH
    echo "## kargs.d in the image"; cat /usr/lib/bootc/kargs.d/*.toml
    echo; echo "## 1. fresh installation entry (only the arguments Anaconda sets)"; entry
    python3 -I /t/post.py; echo "rc=$? (expected 0)"; echo "entry now:"; grep ^options /boot/loader/entries/*.conf
    echo; echo "## 2. second run: nothing missing, set-kargs not called"; python3 -I /t/post.py; echo "rc=$? (expected 0)"
    echo; echo "## 3. set-kargs silently does nothing -> the installation must fail"; entry
    FAKE_OSTREE_NOOP=1 python3 -I /t/post.py; echo "rc=$? (expected non-zero)"
    echo; echo "## 4. two boot entries -> refuse"; entry
    cp /boot/loader.0/entries/ostree-1-default.conf /boot/loader.0/entries/ostree-2-default.conf
    python3 -I /t/post.py; echo "rc=$? (expected non-zero)"
  ' >"$EVID/ks-protected-kargs-test.txt" 2>&1 || true
  log "report: $EVID/ks-protected-kargs-test.txt"
}

test_grubenv() {
  local image="${1:-localhost/tgos:dev}"
  podman run --rm --network=none --entrypoint /bin/bash "$image" -c '
    set -u
    E=/tmp/grubenv; T="python3 -I -c"
    P="import sys; sys.path.insert(0, \"/usr/lib/tgos/src\"); from pathlib import Path; from tgos import mode as m"
    echo "## grub2-editenv: $(rpm -qf --qf "%{NVRA}" /usr/bin/grub2-editenv)"
    grub2-editenv $E create; grub2-editenv $E set boot_success=1 menu_auto_hide=1
    echo "## 1. tgos reads what grub2-editenv wrote"; $T "$P; print(m.read_grubenv(Path(\"$E\")))"
    echo "## 2. tgos writes next_entry (what tgos mode general does); grub2-editenv lists it"
    $T "$P; p=Path(\"$E\"); e=m.read_grubenv(p); e[\"next_entry\"]=\"tgos-general-0\"; m.write_grubenv(p, e, remount=lambda q: None)"
    grub2-editenv $E list; echo "size: $(stat -c %s $E) bytes"
    echo "## 3. grub2-reboot style unset by grub2-editenv; tgos sees no pending selection"
    grub2-editenv $E unset next_entry; $T "$P; print(m.read_grubenv(Path(\"$E\")))"
    echo "## 4. tgos clears it (tgos mode protected) after grub2-editenv set it"
    grub2-editenv $E set next_entry=tgos-general-1
    $T "$P; p=Path(\"$E\"); e=m.read_grubenv(p); e.pop(\"next_entry\"); m.write_grubenv(p, e, remount=lambda q: None)"
    grub2-editenv $E list; echo "size: $(stat -c %s $E) bytes"
  ' >"$EVID/grubenv-compat-test.txt" 2>&1 || true
  log "report: $EVID/grubenv-compat-test.txt"
}

test_bootentries() {
  local boot="${1:?boot copy}" image="${2:-localhost/tgos:dev}" name="${3:-qcow2}"
  [[ -d "$boot/loader" || -L "$boot/loader" ]] || die "$boot has no loader directory"
  rm -rf "$W/boot-$name"; cp -a "$boot" "$W/boot-$name"     # work on a copy; the original stays untouched
  podman run --rm --network=none -v "$W/boot-$name:/fakeboot" --entrypoint /bin/bash "$image" -c '
    set -u
    echo "## BLS entries (copied from the artifact)"; for f in /fakeboot/loader/entries/*.conf; do echo "--- $f"; cat "$f"; done
    # fake sysroot: every ostree= bootlink of the copied entries points at this image'"'"'s root (a TGOS deployment root)
    for f in /fakeboot/loader/entries/*.conf; do
      arg=$(sed -n "s/^options .*ostree=\([^ ]*\).*/\1/p" "$f"); [ -n "$arg" ] || continue
      mkdir -p "/tmp/sysroot$(dirname "$arg")" && ln -sfn / "/tmp/sysroot$arg"; done
    S=/tmp/sysroot
    echo; echo "## tgos bootentries status (before)"; tgos bootentries status --boot /fakeboot --sysroot $S; echo "rc=$?"
    echo; echo "## tgos bootentries regenerate --dry-run (protected set = this image'"'"'s kargs.d; the block the first boot writes)"
    tgos bootentries regenerate --dry-run --boot /fakeboot --sysroot $S; echo "rc=$?"
    echo; echo "## regenerate for real on the COPY, then idempotence and status"
    tgos bootentries regenerate --boot /fakeboot --sysroot $S; echo "rc=$?"
    tgos bootentries regenerate --boot /fakeboot --sysroot $S; echo "rc=$? (second run)"
    tgos bootentries status --boot /fakeboot --sysroot $S; echo "rc=$?"
    echo; echo "## GRUB'"'"'s own parser on the resulting custom.cfg ($(rpm -qf --qf "%{NVRA}" /usr/bin/grub2-script-check))"
    grub2-script-check /fakeboot/grub2/custom.cfg; echo "grub2-script-check rc=$?"
    echo; echo "## the static grub.cfg sources it (bootupd 41_custom.cfg) after blscfg"
    grep -n -E "blscfg|custom.cfg" /fakeboot/grub2/grub.cfg
    echo; echo "## tgos mode general / status / protected on the COPY (one-shot next_entry)"
    tgos mode general --boot /fakeboot --sysroot $S; tgos mode status --boot /fakeboot --sysroot $S
    grub2-editenv /fakeboot/grub2/grubenv list
    tgos mode protected --boot /fakeboot --sysroot $S; grub2-editenv /fakeboot/grub2/grubenv list
  ' >"$EVID/bootentries-$name.txt" 2>&1 || true
  log "report: $EVID/bootentries-$name.txt"
}

test_mokcheck() {
  # /usr/libexec/tgos/tgos-mok-check against MokListRT variants: the REAL MokListRT of the Fedora 45 lab VM
  # (tests/vectors/fc45-generic/mok, Fedora Secure Boot CA), plus the Universal Blue kernel key from the image, plus
  # a self-made certificate generated here, an empty list, a malformed list and no list at all. The script's
  # SOURCES/OUT globals are pointed at these files; its logic runs unmodified.
  local image="${1:-localhost/tgos:dev}" d="$W/mokcheck"
  rm -rf "$d"; mkdir -p "$d"; cp "$REPO/tests/vectors/fc45-generic/mok/MokListRT" "$d/MokListRT.fc45"
  podman run --rm -i --network=none -v "$d:/t" --entrypoint /usr/bin/python3 "$image" -I - <<'PY' >"$EVID/mok-check-test.txt" 2>&1
import contextlib, datetime, hashlib, io, json, struct, sys
from pathlib import Path
sys.path.insert(0, "/usr/lib/tgos/src")
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from tgos.eventlog.uefi import EFI_CERT_X509_GUID, guid_bytes

def esl(der: bytes, owner: str = "605dab50-e046-4300-abb6-3dd810dd8b23") -> bytes:  # one EFI_SIGNATURE_LIST
    size = 16 + len(der)
    return guid_bytes(EFI_CERT_X509_GUID) + struct.pack("<III", 28 + size, 0, size) + guid_bytes(owner) + der

key = ec.generate_private_key(ec.SECP256R1())
name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Self-made MOK (TGOS offline test)")])
now = datetime.datetime.now(datetime.timezone.utc)
rogue = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(now)
         .not_valid_after(now + datetime.timedelta(days=30)).sign(key, hashes.SHA256()))
rogue_der = rogue.public_bytes(serialization.Encoding.DER)
ub_der = Path("/etc/pki/akmods/certs/akmods-ublue.der").read_bytes()
fc45 = Path("/t/MokListRT.fc45").read_bytes()
cases = {
    "1 real fc45 MokListRT (Fedora CA)": fc45,
    "2 fc45 + Universal Blue kernel key": fc45 + esl(ub_der),
    "3 fc45 + Universal Blue + self-made certificate": fc45 + esl(ub_der) + esl(rogue_der),
    "4 empty MokListRT": b"",
    "5 malformed MokListRT": b"\x01\x02\x03",
    "6 no MokListRT exposed": None,
}
src = open("/usr/libexec/tgos/tgos-mok-check").read()
print(f"tgos-mok-check sha256 {hashlib.sha256(src.encode()).hexdigest()}; Universal Blue key spki "
      f"{hashlib.sha256(x509.load_der_x509_certificate(ub_der).public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()}")
for title, raw in cases.items():
    f = Path("/t") / ("case" + title.split()[0])
    if raw is not None:
        f.write_bytes(raw)
    ns = {"__name__": "tgos_mok_check", "__file__": "/usr/libexec/tgos/tgos-mok-check"}
    exec(compile(src, "/usr/libexec/tgos/tgos-mok-check", "exec"), ns)
    ns["SOURCES"] = (f if raw is not None else Path("/t/does-not-exist"),)
    ns["OUT"] = Path("/t/out.json")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ns["main"]()
    doc = json.loads(Path("/t/out.json").read_text())
    print(f"\n## case {title}: exit {rc}, result {doc['result']}")
    print(buf.getvalue().rstrip())
    print("moks:", json.dumps([(m["well_known_id"], m["well_known"], m["subject"][:60]) for m in doc["moks"]]))
PY
  log "report: $EVID/mok-check-test.txt"
}

case "${1:-}" in
  ks) test_ks "${2:-}" ;;
  grubenv) test_grubenv "${2:-}" ;;
  mokcheck) test_mokcheck "${2:-}" ;;
  bootentries) test_bootentries "${2:-}" "${3:-}" "${4:-}" ;;
  *) sed -n '2,18p' "$0"; exit 2 ;;
esac
