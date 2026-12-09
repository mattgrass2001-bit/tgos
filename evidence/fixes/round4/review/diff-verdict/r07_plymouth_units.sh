#!/usr/bin/bash
# R07 context: when does plymouthd quit on the TGOS 0.1.1 desktop image? (read-only podman run)
set -uo pipefail
for IMG in localhost/tgos:dev2; do
  timeout 300 podman run --rm --pull=never --network=none "$IMG" sh -c '
    for u in plymouth-quit.service plymouth-quit-wait.service sddm.service gdm.service display-manager.service; do
      f=$(systemctl cat "$u" 2>/dev/null | head -1); [ -n "$f" ] || continue
      echo "== $u"; systemctl cat "$u" 2>/dev/null | grep -E "^(# /|After=|Before=|Conflicts=|Wants=|Requires=|ExecStart=|WantedBy=)"
    done
    echo "== multi-user.target.wants (plymouth)"; ls /usr/lib/systemd/system/multi-user.target.wants/ | grep -i plymouth
    echo "== tgos-status.service in the image?"; systemctl cat tgos-status.service 2>/dev/null | grep -E "^(# /|After=|WantedBy=)" || echo "(not installed in this image)"'
done
