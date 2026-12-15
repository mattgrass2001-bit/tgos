#!/usr/bin/env bash
# The packages that packaging/dashboard/README.md names, and the start of its toolkit, in both bases of lab/bases.sh: dashboard-needs.sh REPO
source "${1:?}/lab/bases.sh"; bad=0
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: what the dashboard needs, in containers of both bases (no window was opened)"
for base in "$DESKTOP_BASE" "$NVIDIA_BASE"; do
  echo; echo "## $base"
  podman run --rm --network=none "$base" bash -c '
    rpm -q python3 python3-gobject gtk4 libadwaita python3-cryptography python3-pyyaml polkit tpm2-tools systemd || bad=1
    ls /usr/lib/systemd/system/tpm2.target || bad=1
    python3 -I -c "
import gi
gi.require_version(\"Gtk\", \"4.0\"); gi.require_version(\"Adw\", \"1\")
from gi.repository import Adw, Gtk
import cryptography, yaml
print(\"PyGObject import OK: GTK\", Gtk.get_major_version(), Gtk.get_minor_version(), \"Adw\", Adw.get_major_version(), Adw.get_minor_version())" || bad=1
    exit ${bad:-0}' || bad=1
done
echo; (( bad )) && echo "RESULT: FAIL" || echo "RESULT: PASS"
