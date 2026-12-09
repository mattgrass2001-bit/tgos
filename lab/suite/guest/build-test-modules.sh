#!/usr/bin/env bash
# TGOS security suite (guest side, run as root): build two trivial out-of-tree kernel modules for the RUNNING kernel.
#   tgos_suite_unsigned.ko  - no signature at all
#   tgos_suite_rogue.ko     - signed with the suite's self-made "rogue MOK" key (if ROGUE_KEY/ROGUE_CERT are given)
# Needs kernel-devel for `uname -r` (installed with dnf when missing and dnf is usable). Without kernel-devel or a
# compiler (bootc/ostree images such as TGOS) both modules are DERIVED from an in-tree module instead (see below).
# Exit 3 = cannot build here.
# Output: $OUT (default /var/tmp/tgos-suite/modules/<kernel release>/), one line per module on stdout.
set -euo pipefail
KREL="${KREL:-$(uname -r)}"
OUT="${OUT:-/var/tmp/tgos-suite/modules/$KREL}"
KDIR="${KDIR:-/lib/modules/$KREL/build}"
has_sig() { tail -c 28 "$1" | grep -q '~Module signature appended~'; }
# Reuse modules built earlier for this kernel (and, for the rogue one, signed by the same certificate).
if [[ "${REBUILD:-0}" != 1 && -f "$OUT/tgos_suite_unsigned.ko" ]] && ! has_sig "$OUT/tgos_suite_unsigned.ko" && \
   { [[ -z "${ROGUE_CERT:-}" ]] || { [[ -f "$OUT/tgos_suite_rogue.ko" && -f "$OUT/rogue-cert.sha256" ]] && \
     [[ "$(sha256sum <"$ROGUE_CERT")" == "$(cat "$OUT/rogue-cert.sha256")" ]]; }; }; then
  echo "unsigned $OUT/tgos_suite_unsigned.ko (reused)"
  [[ -n "${ROGUE_CERT:-}" ]] && echo "rogue-signed $OUT/tgos_suite_rogue.ko (reused)"
  exit 0
fi
if [[ ! -e "$KDIR/Makefile" ]] && command -v dnf >/dev/null 2>&1 && [[ -w /usr ]]; then
  dnf -y -q install "kernel-devel-$KREL" gcc make >/dev/null 2>&1 || true
fi

# Image-based systems (bootc/ostree: read-only /usr, no kernel-devel, no compiler) - derive the two test modules from
# an IN-TREE module of the running kernel instead of compiling them: same vermagic, so finit_module() gets as far as the
# signature check. "unsigned" = the module with its appended signature removed; "rogue" = the same bytes re-signed with
# the suite's self-made key, in the kernel's module-signature format (PKCS#7 detached, no attributes, no certificates,
# signer by issuer+serial, then struct module_signature and the magic - what scripts/sign-file produces).
derive_from_intree() {
  local src="" cand tmp=/var/tmp/tgos-suite/derive
  for cand in kernel/drivers/net/dummy.ko kernel/drivers/net/ifb.ko kernel/drivers/net/veth.ko; do
    for ext in "" .xz .zst .gz; do [[ -f "/lib/modules/$KREL/$cand$ext" ]] && { src="/lib/modules/$KREL/$cand$ext"; break 2; }; done
  done
  [[ -n "$src" ]] || { echo "cannot derive: no dummy/ifb/veth module for $KREL" >&2; exit 3; }
  local name; name=$(basename "${src%%.ko*}")
  grep -q "^$name " /proc/modules && { echo "cannot derive: $name is loaded" >&2; exit 3; }
  rm -rf "$tmp"; mkdir -p "$tmp" "$OUT"
  case "$src" in
    *.xz) xz -dc "$src" >"$tmp/m.ko" ;; *.zst) zstd -qdc "$src" >"$tmp/m.ko" ;; *.gz) gzip -dc "$src" >"$tmp/m.ko" ;; *) cp "$src" "$tmp/m.ko" ;;
  esac
  python3 -I - "$tmp/m.ko" "$OUT/tgos_suite_unsigned.ko" <<'PY'
import struct, sys
data = open(sys.argv[1], "rb").read()
MAGIC = b"~Module signature appended~\n"
if data.endswith(MAGIC):
    sig_len = struct.unpack(">I", data[-len(MAGIC) - 4:-len(MAGIC)])[0]
    data = data[:len(data) - len(MAGIC) - 12 - sig_len]
open(sys.argv[2], "wb").write(data)
PY
  has_sig "$OUT/tgos_suite_unsigned.ko" && { echo "unexpected: stripped module still signed" >&2; exit 5; }
  echo "unsigned $OUT/tgos_suite_unsigned.ko (derived from in-tree $name, signature stripped)"
  if [[ -n "${ROGUE_KEY:-}" && -n "${ROGUE_CERT:-}" ]]; then
    openssl cms -sign -in "$OUT/tgos_suite_unsigned.ko" -signer "$ROGUE_CERT" -inkey "$ROGUE_KEY" -md sha256 \
      -binary -noattr -nocerts -nosmimecap -outform DER -out "$tmp/sig.der"
    python3 -I - "$OUT/tgos_suite_unsigned.ko" "$tmp/sig.der" "$OUT/tgos_suite_rogue.ko" <<'PY'
import struct, sys
mod, sig = open(sys.argv[1], "rb").read(), open(sys.argv[2], "rb").read()
# struct module_signature: algo, hash, id_type (2 = PKEY_ID_PKCS7), signer_len, key_id_len, __pad[3], __be32 sig_len
open(sys.argv[3], "wb").write(mod + sig + struct.pack(">BBBBB3xI", 0, 0, 2, 0, 0, len(sig)) + b"~Module signature appended~\n")
PY
    has_sig "$OUT/tgos_suite_rogue.ko" || { echo "rogue signing failed" >&2; exit 6; }
    sha256sum <"$ROGUE_CERT" >"$OUT/rogue-cert.sha256"
    echo "rogue-signed $OUT/tgos_suite_rogue.ko (derived from in-tree $name, signed with the suite's rogue key)"
  fi
  exit 0
}
if [[ ! -e "$KDIR/Makefile" ]] || ! command -v gcc >/dev/null || ! command -v make >/dev/null; then
  derive_from_intree
fi

SRC="$OUT/src"; rm -rf "$SRC"; mkdir -p "$SRC"; cd "$SRC"
for m in tgos_suite_unsigned tgos_suite_rogue; do
  cat >"$m.c" <<EOF
#include <linux/module.h>
#include <linux/init.h>
static int __init tgs_init(void) { pr_info("$m: loaded\n"); return 0; }
static void __exit tgs_exit(void) { pr_info("$m: unloaded\n"); }
module_init(tgs_init);
module_exit(tgs_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("TGOS security suite test module (must be refused in Protected Gaming Mode)");
EOF
done
echo 'obj-m := tgos_suite_unsigned.o tgos_suite_rogue.o' >Makefile
make -s -C "$KDIR" M="$SRC" modules >build.log 2>&1 || { tail -20 build.log >&2; exit 4; }

cp tgos_suite_unsigned.ko "$OUT/"
has_sig "$OUT/tgos_suite_unsigned.ko" && { echo "unexpected: build produced a signed module" >&2; exit 5; }
echo "unsigned $OUT/tgos_suite_unsigned.ko"
if [[ -n "${ROGUE_KEY:-}" && -n "${ROGUE_CERT:-}" ]]; then
  "$KDIR/scripts/sign-file" sha256 "$ROGUE_KEY" "$ROGUE_CERT" tgos_suite_rogue.ko "$OUT/tgos_suite_rogue.ko"
  has_sig "$OUT/tgos_suite_rogue.ko" || { echo "sign-file did not append a signature" >&2; exit 6; }
  sha256sum <"$ROGUE_CERT" >"$OUT/rogue-cert.sha256"
  echo "rogue-signed $OUT/tgos_suite_rogue.ko"
fi
