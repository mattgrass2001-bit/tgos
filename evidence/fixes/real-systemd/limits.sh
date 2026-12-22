# The time limits that the image's systemd reads for the two programs that made shutdowns slow (E-326). KDE's unit belongs to the user's session; its two files are copied to
# the system's folder here, because no user's session runs.
D=/run/systemd/system; cp -r /usr/lib/systemd/user/plasma-plasmashell.service /usr/lib/systemd/user/plasma-plasmashell.service.d $D/; systemctl daemon-reload
for u in usbmuxd plasma-plasmashell; do echo "$u: $(systemctl show -p TimeoutStartUSec,TimeoutStopUSec $u.service | tr '\n' ' ')"; done
rm -r $D/plasma-plasmashell.service.d; systemctl daemon-reload
echo "plasma-plasmashell without TGOS's file: $(systemctl show -p TimeoutStartUSec,TimeoutStopUSec plasma-plasmashell.service | tr '\n' ' ')"
echo "a unit without a limit of its own: $(systemctl show -p TimeoutStopUSec --value getty@tty9.service)"
