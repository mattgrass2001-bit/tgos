#!/usr/bin/env bash
# Lab-only DIAGNOSTIC boot entry (classic-Fedora lab prototype, run as root): the Protected Gaming Mode entry with ONE
# deliberate change, used to attribute overhead to a single parameter (e.g. strict vs lazy IOTLB invalidation).
# It is never a TGOS mode: its marker tgos.mode=diag-<name> keeps its results apart from protected and general, and
# its title says DIAGNOSTIC. Remove with: rm /boot/loader/entries/*-tgos-diag-<name>.conf
#
# usage: add-diag-entry.sh NAME SED-EXPRESSION-FOR-THE-OPTIONS-LINE
#   add-diag-entry.sh protected-lazy 's/ iommu\.strict=1/ iommu.strict=0/'
set -euo pipefail
NAME="${1:?name}"; EXPR="${2:?sed expression applied to the options line}"
[[ "$NAME" =~ ^[a-z0-9-]+$ ]] || { echo "bad name" >&2; exit 2; }
E=/boot/loader/entries
P="$(ls -1 "$E"/*-tgos-protected.conf 2>/dev/null | head -1)"
[[ -n "$P" ]] || { echo "no *-tgos-protected.conf entry (run lab/guest/add-protected-entry-grubby.sh first)" >&2; exit 3; }
D="${P%-tgos-protected.conf}-tgos-diag-$NAME.conf"
sed -e "/^options/ { $EXPR; s/tgos\.mode=protected/tgos.mode=diag-$NAME/ }" \
    -e "s/^title .*/title TGOS lab DIAGNOSTIC entry diag-$NAME (not a TGOS mode)/" \
    -e "/^id[[:space:]]/ s/\$/-diag-$NAME/" "$P" >"$D"
grep -q "tgos.mode=diag-$NAME" "$D" || { rm -f "$D"; echo "marker substitution failed" >&2; exit 4; }
diff <(sed -n 's/^options[[:space:]]*//p' "$P" | tr ' ' '\n') <(sed -n 's/^options[[:space:]]*//p' "$D" | tr ' ' '\n') || true
echo "created $D"
