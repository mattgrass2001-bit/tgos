# The image's chronyd with the /etc/chrony.conf that the installer leaves when the router offered itself as time server (E-328). installed.conf is made with the pattern and the
# heading of pyanaconda/ntp.py (save_servers_to_config, read on 2026-12-22). No network here: chronyd says which sources it has added.
systemd-tmpfiles --create /usr/lib/tmpfiles.d/tgos-chrony-dhcp.conf
{ printf '# These servers were defined in the installation:\nserver _gateway iburst\n\n'; grep -vE '^\s*(server|pool)\s*[-a-zA-Z.0-9]+\s?[a-zA-Z0-9[:space:]]*$' /etc/chrony.conf; } > /tmp/installed.conf
mkdir -p /run/chrony; chown chrony:chrony /run/chrony; chmod 750 /run/chrony
mount --bind /tmp/installed.conf /etc/chrony.conf
for helper in without with; do
  echo "== $helper the helper"; [[ $helper == without ]] || /usr/libexec/tgos/tgos-time-sources
  timeout 4 chronyd -x -d 2>&1 | grep -i 'added' | sed 's/^[^ ]* //'
done
umount /etc/chrony.conf
echo "== Fedora's own file, with the helper"; /usr/libexec/tgos/tgos-time-sources; ls -A /run/chrony-dhcp; timeout 4 chronyd -x -d 2>&1 | grep -i 'added' | sed 's/^[^ ]* //'
