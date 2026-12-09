#!/bin/bash
# Round 4b bootpath, second fetch: upstream sources the first fetch (fetch_sources.sh) lacks. Text only, never executed.
# Provenance (HTTP code, size, SHA-256, name, URL) goes to fetch_sources_2.log; files to /srv/tgos-lab/r4b-bootpath/src.
set -u
OUT=/srv/tgos-lab/r4b-bootpath/src
LOG=/srv/tgos-lab/repo/evidence/fixes/round4b/bootpath/fetch_sources_2.log
echo "fetched $(date -u +%FT%TZ)" > "$LOG"
get() {
  local name="$1" url="$2" code
  code=$(curl -sS -L --max-time 90 -o "$OUT/$name" -w '%{http_code}' "$url")
  printf '%s %s %s %s %s\n' "$code" "$(stat -c %s "$OUT/$name")" "$(sha256sum "$OUT/$name" | cut -c1-64)" "$name" "$url" >> "$LOG"
}
# shim releases between the Ubuntu 15.4 build and 15.8: which one first has MokPolicy in mok_state_variable_data[]
for tag in 15.5 15.6 15.7; do
  get "shim-${tag}_mok.c" "https://raw.githubusercontent.com/rhboot/shim/${tag}/mok.c"
done
K='https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain'
for f in drivers/iommu/intel/irq_remapping.c security/integrity/ima/ima_crypto.c security/integrity/ima/ima_init.c \
         crypto/sha1.c crypto/sha256.c crypto/ecdh.c drivers/char/tpm/tpm2-sessions.c drivers/char/tpm/tpm2-cmd.c \
         drivers/acpi/bus.c drivers/acpi/acpi_platform.c kernel/bpf/trampoline.c kernel/bpf/sysfs_btf.c kernel/bpf/inode.c \
         kernel/bpf/helpers.c kernel/bpf/arena.c crypto/asymmetric_keys/asymmetric_type.c crypto/asymmetric_keys/x509_public_key.c \
         drivers/firmware/efi/mokvar-table.c kernel/sysctl.c crypto/testmgr.c crypto/fips.c crypto/algapi.c crypto/algboss.c crypto/api.c crypto/af_alg.c crypto/algif_aead.c crypto/authencesn.c; do
  get "linux-v7.3.5_$(echo $f | tr / _)" "$K/$f?h=v7.3.5"
done
cat "$LOG"
