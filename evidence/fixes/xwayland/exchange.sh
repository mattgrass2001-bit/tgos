# Runs in the pinned base (podman run --rm --network=none -v "$PWD:/ctx:ro,z" "$DESKTOP_BASE" bash /ctx/evidence/fixes/xwayland/exchange.sh, with DESKTOP_BASE from lab/bases.sh): what the image build does with Xwayland, step by step
p=/ctx/packaging
echo "== the base's"; rpm -q terra-xorg-x11-server-Xwayland; Xwayland -version 2>&1 | grep -v '^$' | head -3; grep -A6 Xwayland /etc/dnf/versionlock.toml
echo "== the check of the finished image, before the exchange"; bash $p/xwayland/install.sh / ; echo "ends with $?"
for part in xwayland/packages.sh rpm-list.sh; do echo "== $part"; bash $p/$part; echo "ends with $?"; done
echo "== the check after it"; bash $p/xwayland/install.sh / ; echo "ends with $?"
echo "== packages.sh once more"; bash $p/xwayland/packages.sh; echo "ends with $?"
echo "== rpm's own check, the lock of dnf"; rpm -V terra-xorg-x11-server-Xwayland && echo "rpm -V: nothing differs"; grep -A6 Xwayland /etc/dnf/versionlock.toml
echo "== what needs it"; rpm -q --whatrequires xorg-x11-server-Xwayland; ldd /usr/bin/Xwayland | grep -c 'not found'
