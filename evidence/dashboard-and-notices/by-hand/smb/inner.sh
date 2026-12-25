# The base's own smbd plays the other PC; its file manager's program opens the shared folder. Then the command behind the button "Make Me a Group Member".
ip link set lo up || /usr/sbin/ip link set lo up; echo tgos > /proc/sys/kernel/hostname
mkdir -p /var/home/anna /home 2>/dev/null; H=$(readlink -f /home); mkdir -p $H/anna /tmp/other /run/user/1000 /var/lib/samba/private /var/log/samba /run/samba /var/cache/samba; chown 1000:1000 $H/anna /run/user/1000; chmod 700 /run/user/1000
echo "hello from the other PC" > /tmp/other/note.txt; chmod -R a+rX /tmp/other
cat >/tmp/other.conf <<C
[global]
 workgroup = WORKGROUP
 security = user
 passdb backend = tdbsam
 load printers = no
[games]
 path = /tmp/other
 read only = no
C
chmod 777 /tmp/other
printf 'pw\npw\n' | smbpasswd -c /tmp/other.conf -s -a anna 2>&1 | tail -2
smbd -D -s /tmp/other.conf; sleep 1
as() { setpriv --reuid 1000 --regid 1000 --clear-groups env HOME=$H/anna XDG_RUNTIME_DIR=/run/user/1000 QT_QPA_PLATFORM=offscreen "$@"; }
echo "--- ls"; as timeout 60 dbus-run-session -- kioclient --noninteractive ls 'smb://anna:pw@127.0.0.1/games/' 2>&1 | grep -v "^kf\.\|qt\." | tail -5
echo "--- cat"; as timeout 60 dbus-run-session -- kioclient --noninteractive cat 'smb://anna:pw@127.0.0.1/games/note.txt' 2>&1 | tail -2
echo "--- write"; echo save > /tmp/s.txt; as timeout 60 dbus-run-session -- kioclient --noninteractive copy file:///tmp/s.txt 'smb://anna:pw@127.0.0.1/games/s.txt' 2>&1 | tail -2; cat /tmp/other/s.txt
echo "--- the button's command"; usermod --append --groups usershares anna; echo "exit $?"; id anna
strings -n 6 /usr/lib64/qt6/plugins/kf6/propertiesdialog/sambausershareplugin.so 2>/dev/null | grep -i "group member\|restart" | head
