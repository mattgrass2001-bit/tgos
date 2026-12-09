#!/usr/bin/env bash
# inspect-shim.sh SHIM.efi OUTDIR
# Microsoft Authenticode check (sbverify against the pinned Microsoft UEFI CA 2011 / 2023 certificates) and the
# vendor certificates built into the shim (tools/wellknown_keys.py from-shim; DER copies written to OUTDIR).
source "$(dirname "$0")/fetch-lib.sh"
[[ $# -eq 2 ]] || die "usage: $0 SHIM.efi OUTDIR"
[[ ! -e "$2" ]] || die "OUTDIR $2 already exists (use a fresh directory)"
describe_shim "$1" "$2"
