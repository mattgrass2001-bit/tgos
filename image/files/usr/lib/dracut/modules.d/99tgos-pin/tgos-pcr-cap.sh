#!/bin/sh
# TGOS (D-115): run before every shell of the initrd (emergency, rescue, dracut-emergency; tgos-pcr-cap.conf). PCR 11
# first gets a word that no verifier accepts, so that a value extended from the shell can never look like a clean boot:
# without it, a root shell opened before tgos-measure-deployment (E-231 C case 7c, VIRTUAL: dracut's emergency shell
# needs no password in the initrd) could extend a TGOS word for a deployment that was not mounted, then leave-initrd.
# Where the command line names systemd.tpm2_measured_os at all (protected boots set it to 1) and the firmware has a TPM 2.0,
# the cap must work: if it fails, this script fails and the shell does not start. Elsewhere it is tried and its failure is
# ignored. "Names at all", in any spelling and with any value, rather than systemd's own reading (src/basic/proc-cmdline.c:
# '-' equals '_' in the name, quotes removed, values case-insensitive, the last value wins), which a shell copy could get
# wrong (review RP-2): K-11 passes only on a line that names it, every occurrence on, so the cap is strict wherever K-11 can
# pass. On a line that names it switched off, the cap is strict without need.
set -u
set -f
PCREXTEND=/usr/lib/systemd/systemd-pcrextend
TPM2_TABLE=/sys/firmware/acpi/tables/TPM2

cmdline=""
while IFS= read -r line || [ -n "$line" ]; do cmdline="$cmdline $line"; done < /proc/cmdline   # every line, as systemd reads it
strict=0
case "$cmdline" in
    *tpm2[-_]measured[-_]os*) strict=1 ;;
esac

if [ "$strict" = 1 ] && [ -e "$TPM2_TABLE" ]; then
    echo "tgos-pcr-cap: extending PCR 11 with tgos-emergency before the shell"
    exec "$PCREXTEND" tgos-emergency
fi
"$PCREXTEND" --graceful tgos-emergency || echo "tgos-pcr-cap: PCR 11 not extended (no TPM 2.0, or a line without systemd.tpm2_measured_os)"
exit 0
