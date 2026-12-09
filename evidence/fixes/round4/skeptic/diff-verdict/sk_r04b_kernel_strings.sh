#!/usr/bin/bash
# Skeptic (diff-verdict DV-R04b): mitigation switches in the TGOS 0.1.1 kernel (7.3.5-ogc3.1), read-only from the
# image. Looks for (a) the attack-vector controls of mitigations= (Linux 6.17+), which disable mitigations without
# the literal value 'off' that K-6 matches, and (b) the x86 'nopti' word, and the CPU-1 vulnerability files.
set -uo pipefail
IMG=localhost/tgos:dev2
W=$(mktemp -d /tmp/sk-r04b.XXXXXX); trap 'rm -rf "$W"' EXIT
run() { timeout 300 podman run --rm --pull=never --network=none "$IMG" "$@"; }
KV=$(run ls /usr/lib/modules | head -1)
echo "image: $IMG ($(podman image inspect --format '{{.Id}}' $IMG | cut -c1-12)); kernel $KV"
run cat /usr/lib/modules/$KV/vmlinuz > "$W/vmlinuz"
run cat /usr/lib/modules/$KV/System.map > "$W/System.map"
off=$(python3 -c 'import sys; print(open(sys.argv[1], "rb").read().index(bytes.fromhex("28b52ffd")))' "$W/vmlinuz")
tail -c +$((off + 1)) "$W/vmlinuz" | zstd -dc -q > "$W/vmlinux" 2>/dev/null
strings -n 3 "$W/vmlinux" > "$W/strings"
echo "--- attack-vector words (exact string lines):"
for w in no_user_kernel no_user_user no_guest_host no_guest_guest no_cross_thread auto,nosmt; do
  printf '  %-18s %s\n' "$w" "$(grep -c -x -F "$w" "$W/strings")"
done
echo "--- mitigation-parser symbols in System.map:"
grep -E ' (mitigations_parse_cmdline|cpu_mitigations_off|cpu_attack_vector_mitigated|attack_vector|pti_check_boottime_disable)' "$W/System.map" | awk '{print "  "$3}' | sort -u
echo "--- messages:"
grep -n -F -e 'Unsupported mitigations=' -e 'Kernel/User page tables isolation: disabled' -e 'disabled on command line' "$W/strings" | head -6
