#!/usr/bin/env bash
# Install the TGOS security dashboard's system integration into DESTDIR (the image build runs every
# packaging/*/install.sh). Does NOT install the `tgos` Python package itself (src/tgos, which contains
# tgos/dashboard) and never writes /etc/tgos/attestation.conf (site configuration, root-owned).
#
# usage: packaging/dashboard/install.sh DESTDIR
# environment (all optional):
#   PREFIX           default /usr
#   BINDIR           default $PREFIX/bin          -> tgos-dashboard (GUI launcher, runs unprivileged)
#   LIBEXECDIR       default $PREFIX/libexec      -> tgos/tgos-dashboard-helper (root helper, used by the units),
#                                                    tgos/tgos-dashboard-trigger (pkexec helper that starts the units)
#   UNITDIR          default $PREFIX/lib/systemd/system
#   SYSCONFDIR       default /etc                  -> xdg/autostart/org.tgos.LoginNotice.desktop, org.tgos.UpdateNotice.desktop
#   PYTHON           default /usr/bin/python3
#   TGOS_PYTHONPATH  directory that contains the `tgos` package, if it is not in $PYTHON's site-packages
#                    (the launchers also probe /usr/lib/tgos/src, /usr/share/tgos/src, /usr/local/lib/tgos/src)
#   TGOS_BIN         absolute path of the tgos CLI (polkit exec annotation for pkexec); default $BINDIR/tgos
set -euo pipefail

DESTDIR="${1:?usage: install.sh DESTDIR}"
DESTDIR="${DESTDIR%/}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-/usr}"
BINDIR="${BINDIR:-$PREFIX/bin}"
LIBEXECDIR="${LIBEXECDIR:-$PREFIX/libexec}"
UNITDIR="${UNITDIR:-$PREFIX/lib/systemd/system}"
SYSCONFDIR="${SYSCONFDIR:-/etc}"
PYTHON="${PYTHON:-/usr/bin/python3}"
TGOS_PYTHONPATH="${TGOS_PYTHONPATH:-}"
TGOS_BIN="${TGOS_BIN:-$BINDIR/tgos}"

for v in PREFIX BINDIR LIBEXECDIR UNITDIR SYSCONFDIR PYTHON TGOS_BIN; do
  [[ "${!v}" == /* ]] || { echo "install.sh: $v must be an absolute path (got '${!v}')" >&2; exit 2; }
  [[ "${!v}" != *[\|\&\;\ ]* ]] || { echo "install.sh: $v contains unsupported characters" >&2; exit 2; }
done
[[ -z "$TGOS_PYTHONPATH" || "$TGOS_PYTHONPATH" == /* ]] || { echo "install.sh: TGOS_PYTHONPATH must be absolute" >&2; exit 2; }

subst() {  # subst SRC DST MODE
  install -d -m 0755 "$(dirname "$2")"
  sed -e "s|@LIBEXECDIR@|$LIBEXECDIR|g" -e "s|@TGOS_BIN@|$TGOS_BIN|g" -e "s|@PYTHON@|$PYTHON|g" \
      -e "s|@TGOS_PYTHONPATH@|$TGOS_PYTHONPATH|g" "$1" >"$2"
  chmod "$3" "$2"
}

# Desktop integration (GUI runs unprivileged)
install -D -m 0644 "$HERE/org.tgos.Dashboard.desktop" "$DESTDIR$PREFIX/share/applications/org.tgos.Dashboard.desktop"
install -D -m 0644 "$HERE/org.tgos.Dashboard.svg" "$DESTDIR$PREFIX/share/icons/hicolor/scalable/apps/org.tgos.Dashboard.svg"
# The notices about lost data and danger have a name of their own in the desktop's notification settings, so that switching off the pop-ups of the dashboard does not switch them off. Plasma
# takes the .desktop file for a notice with that name, which the start menu does not show (NoDisplay), and lists what has a .notifyrc file.
install -D -m 0644 "$HERE/org.tgos.Warnings.desktop" "$DESTDIR$PREFIX/share/applications/org.tgos.Warnings.desktop"
install -D -m 0644 "$HERE/org.tgos.Warnings.notifyrc" "$DESTDIR$PREFIX/share/knotifications6/org.tgos.Warnings.notifyrc"
# One notice at the login if this start does not meet the requirements (tgos-dashboard --login-notice; E-135, D-062). A
# user switches it off with a file of the same name in ~/.config/autostart that says Hidden=true (tgos.dashboard.notice, set_login_notice).
install -D -m 0644 "$HERE/org.tgos.LoginNotice.desktop" "$DESTDIR$SYSCONFDIR/xdg/autostart/org.tgos.LoginNotice.desktop"
# One notice at the login if greenboot took an update back at this start, or GRUB started the previous version instead of it
# (tgos-dashboard --update-notice; E-222, D-110). Such a file with its name switches it off.
install -D -m 0644 "$HERE/org.tgos.UpdateNotice.desktop" "$DESTDIR$SYSCONFDIR/xdg/autostart/org.tgos.UpdateNotice.desktop"
subst "$HERE/launcher.py.in" "$DESTDIR$BINDIR/tgos-dashboard" 0755
sed -i -e 's|@MODULE@|tgos.dashboard.__main__|' "$DESTDIR$BINDIR/tgos-dashboard"

# Root helper + systemd units (status snapshot at boot / on demand; attestation on demand)
subst "$HERE/launcher.py.in" "$DESTDIR$LIBEXECDIR/tgos/tgos-dashboard-helper" 0755
sed -i -e 's|@MODULE@|tgos.dashboard.helper|' "$DESTDIR$LIBEXECDIR/tgos/tgos-dashboard-helper"
subst "$HERE/tgos-status.service" "$DESTDIR$UNITDIR/tgos-status.service" 0644
subst "$HERE/tgos-status-after-sleep.service" "$DESTDIR$UNITDIR/tgos-status-after-sleep.service" 0644
subst "$HERE/tgos-attest.service" "$DESTDIR$UNITDIR/tgos-attest.service" 0644
for target in multi-user suspend hibernate hybrid-sleep suspend-then-hibernate; do      # as [Install] of the units says
  unit=tgos-status-after-sleep.service; [[ $target != multi-user ]] || unit=tgos-status.service
  install -d -m 0755 "$DESTDIR$UNITDIR/$target.target.wants"
  ln -sfn "../$unit" "$DESTDIR$UNITDIR/$target.target.wants/$unit"
done
install -D -m 0644 "$HERE/80-tgos-dashboard.preset" "$DESTDIR$PREFIX/lib/systemd/system-preset/80-tgos-dashboard.preset"
install -D -m 0644 "$HERE/tgos-dashboard.tmpfiles" "$DESTDIR$PREFIX/lib/tmpfiles.d/tgos-dashboard.conf"

# polkit: pkexec of the tgos CLI (admin auth, as polkit's default) and of the trigger, which starts the two units for the
# active local user without a password (D-073). No rule for systemd's manage-units: it cannot see the job mode (KI-95).
# The dashboard runs the trigger at /usr/libexec/tgos (tgos.dashboard.actions.TRIGGER); with another LIBEXECDIR it falls back
# to pkexec of the tgos CLI.
subst "$HERE/tgos-dashboard-trigger" "$DESTDIR$LIBEXECDIR/tgos/tgos-dashboard-trigger" 0755
subst "$HERE/org.tgos.dashboard.policy" "$DESTDIR$PREFIX/share/polkit-1/actions/org.tgos.dashboard.policy" 0644

# Documentation and configuration template
install -D -m 0644 "$HERE/README.md" "$DESTDIR$PREFIX/share/doc/tgos-dashboard/README.md"
install -D -m 0644 "$HERE/attestation.conf.example" "$DESTDIR$PREFIX/share/doc/tgos-dashboard/attestation.conf.example"

echo "tgos-dashboard: installed into ${DESTDIR:-/} (prefix $PREFIX, helper $LIBEXECDIR/tgos/tgos-dashboard-helper, tgos CLI $TGOS_BIN)"
