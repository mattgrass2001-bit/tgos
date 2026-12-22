#!/bin/sh
# TGOS (D-115): run before every shell of the initrd (emergency, rescue, dracut-emergency; tgos-pcr-cap.conf). PCR 11
# first gets a word that no verifier accepts, so that a value extended from the shell can never look like a clean boot:
# without it, a root shell opened before tgos-measure-deployment (E-231 C case 7c, VIRTUAL: dracut's emergency shell
# needs no password in the initrd) could extend a TGOS word for a deployment that was not mounted, then leave-initrd.
# Where the command line names tgos.mode=protected at all and the firmware has a TPM 2.0, the cap must work: if it fails,
# this script fails and the shell does not start. Elsewhere it is tried and its failure is ignored. "Names at all" is
# read on the line with every quote and backslash taken out, so it holds wherever systemd's own reading has the word
# (ConditionKernelCommandLine=, which K-11 asks for): systemd unquotes each word, so tgos.mode="protected" and
# tgos.mode=prot''ected run the barriers and tgos-measure-deployment too (reviews RP-2, B1, RB1-1). It also holds on
# lines where systemd does not see the word; there the cap is strict for nothing worse than a shell that a broken TPM
# keeps from starting.
# systemd's measured-OS mode stays off (tgos-pcrphase-initrd.conf), so systemd-pcrextend measures only with
# $SYSTEMD_FORCE_MEASURE set, as here.
set -u
set -f
PCREXTEND=/usr/lib/systemd/systemd-pcrextend
SYSTEMD_FORCE_MEASURE=1
export SYSTEMD_FORCE_MEASURE
TPM2_TABLE=/sys/firmware/acpi/tables/TPM2

cmdline=""
while IFS= read -r line || [ -n "$line" ]; do cmdline="$cmdline $line"; done < /proc/cmdline   # every line, as systemd reads it
plain=""                                                       # the line without quotes and backslashes (RB1-1)
rest=$cmdline
while [ -n "$rest" ]; do
    c=${rest%"${rest#?}"}
    rest=${rest#?}
    case "$c" in
        \"|\'|\\) ;;
        *) plain="$plain$c" ;;
    esac
done
strict=0
case "$plain" in
    *tgos.mode=protected*) strict=1 ;;
esac

if [ "$strict" = 1 ] && [ -e "$TPM2_TABLE" ]; then
    echo "tgos-pcr-cap: extending PCR 11 with tgos-emergency before the shell"
    exec "$PCREXTEND" tgos-emergency
fi
"$PCREXTEND" --graceful tgos-emergency || echo "tgos-pcr-cap: PCR 11 not extended (no TPM 2.0, or not a Protected Gaming Mode start)"
exit 0
