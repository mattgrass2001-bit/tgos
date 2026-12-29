# Runs inside the container of lab/installer-pages/run.py as its first program: the installer as its stick starts it, on a screen that exists only in memory.
export HOME=/root PATH=/usr/bin:/usr/sbin:/bin:/sbin XDG_RUNTIME_DIR=/run/user/0 LIBGL_ALWAYS_SOFTWARE=1 GIO_USE_VFS=local
export XDG_DATA_DIRS=/usr/share/anaconda/window-manager:/usr/share XDG_CONFIG_DIRS=/usr/share/anaconda DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/0/bus
cd /root
chmod 700 /run/user/0; mkdir -p /run/dbus /var/lib/dbus /run/systemd/system; dbus-uuidgen --ensure
dbus-daemon --system --fork --nopidfile
dbus-daemon --session --fork --nopidfile --address=$DBUS_SESSION_BUS_ADDRESS
# they leave when nobody asks for a while, and here is no systemd that starts them again
for d in hostnamed localed timedated; do while :; do /usr/lib/systemd/systemd-$d >/tmp/$d.log 2>&1; sleep .05; done & done
NetworkManager >/tmp/nm.log 2>&1
ip link set lo up; ip link add enp5s0 type veth peer name other; ip link set enp5s0 up; ip link set other up

# what only a real PC has: its modules' list, a place in the world, and a console to switch to
site=$(echo /usr/lib/python3.*/site-packages) site64=$(echo /usr/lib64/python3.*/site-packages)
sed -i 's|open("/proc/modules")|open("/dev/null")|' "$site/blivet/util.py"
printf '[Localization]\nuse_geolocation = False\n' >/etc/anaconda/conf.d/99-container.conf
sed -i -E 's/^(def do_startup_wl_actions\(.*\):)$/\1\n    return/' "$site64/pyanaconda/display.py"
cp /share/inside.py "$site64/sitecustomize.py"

# what systemd starts before the installer (tgos-look.service)
before=$(sed -n 's/^ExecStart=//p' /etc/systemd/system/tgos-look.service 2>/dev/null)
[ -z "$before" ] || $before || echo "TGOS: what comes before the installer failed: $before" >/tmp/before.log
XDG_SESSION_TYPE=wayland LD_PRELOAD=/share/open.so gnome-kiosk --wayland --no-x11 --headless --virtual-monitor "$SIZE" --wayland-display wl-sysinstall-0 >/tmp/kiosk.log 2>&1 &
for _ in $(seq 100); do [ ! -S /run/user/0/wl-sysinstall-0 ] || break; sleep .1; done
export WAYLAND_DISPLAY=wl-sysinstall-0 XDG_SESSION_TYPE=wayland
if [ -d /share/early ]; then
  for n in $(seq 100 130); do
    busctl --user call org.gnome.Shell.Screenshot /org/gnome/Shell/Screenshot org.gnome.Shell.Screenshot Screenshot bbs false false /share/early/$n.png; sleep .4
  done >/tmp/early.log 2>&1 &
fi
anaconda --graphical --noselinux $ARGS >/tmp/out.log 2>&1 &
installer=$!
while kill -0 $installer 2>/dev/null && [ ! -e /share/stop ]; do cp /tmp/*.log /share/logs/ 2>/dev/null; sleep .5; done
cp /tmp/*.log /share/logs/ 2>/dev/null
