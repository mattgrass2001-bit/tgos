#!/bin/sh
# TGOS (D-115): run before every shell of the initrd (emergency, rescue, dracut-emergency; tgos-pcr-cap.conf). PCR 11
# first gets a word that no verifier accepts, so that a value extended from the shell can never look like a clean boot:
# without it, a root shell opened before tgos-measure-deployment (E-231 C case 7c, VIRTUAL: dracut's emergency shell
# needs no password in the initrd) could extend a TGOS word for a deployment that was not mounted, then leave-initrd.
# On a measured boot (systemd.tpm2_measured_os on, as protected boots set it) whose firmware has a TPM 2.0, the cap must
# work: if it fails, this script fails and the shell does not start. Elsewhere it is tried and its failure is ignored.
set -u
set -f
PCREXTEND=/usr/lib/systemd/systemd-pcrextend
TPM2_TABLE=/sys/firmware/acpi/tables/TPM2

IFS= read -r cmdline < /proc/cmdline || cmdline=""
measured=0
for w in $cmdline; do        # the last word wins, as in systemd's reading of the kernel command line
    case "$w" in
        systemd.tpm2_measured_os|systemd.tpm2_measured_os=1|systemd.tpm2_measured_os=yes|systemd.tpm2_measured_os=y|\
        systemd.tpm2_measured_os=true|systemd.tpm2_measured_os=t|systemd.tpm2_measured_os=on) measured=1 ;;
        systemd.tpm2_measured_os=*) measured=0 ;;
    esac
done

if [ "$measured" = 1 ] && [ -e "$TPM2_TABLE" ]; then
    echo "tgos-pcr-cap: extending PCR 11 with tgos-emergency before the shell"
    exec "$PCREXTEND" tgos-emergency
fi
"$PCREXTEND" --graceful tgos-emergency || echo "tgos-pcr-cap: PCR 11 not extended (not a measured boot with a TPM 2.0)"
exit 0
