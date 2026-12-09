#!/bin/bash
# Skeptic D4BP-6: does the TGOS 0.1.1 image's own SELinux policy let systemd-importd do in early boot what live_pull_why.txt shows it needs?
# (read-only copy of the image's policy; sesearch of the lab)
P=/srv/tgos-lab/r4b-skeptic-policy/tgos-policy.35
[ -s $P ] || podman run --rm --pull=never --network=none localhost/tgos:dev2 cat /etc/selinux/targeted/policy/policy.35 > $P
echo "policy $(sha256sum $P | cut -c1-16) $(stat -c %s $P) bytes; $(podman run --rm --pull=never --network=none localhost/tgos:dev2 rpm -q selinux-policy-targeted)"
q() { r=$(sesearch -A -s systemd_importd_t -t "$1" -c "$2" -p "$3" $P 2>&1); echo "allow systemd_importd_t $1:$2 $3 -> ${r:-NO RULE (denied)}" | head -4 | cut -c1-220; }
q root_t dir watch          # sd-bus waits for /run/dbus/system_bus_socket by watching the parent directories: denied = importd exits
q var_run_t dir watch
q var_run_t dir write       # /run/extensions
q user_tmp_t file open      # a tarball in /var/tmp
q tmp_t file open
q var_lib_t dir write        # /var/lib/extensions, /var/lib/confexts (the form without runtime=yes)
q var_lib_t dir create
echo "permissive domains: $(seinfo --permissive $P 2>/dev/null | grep -c systemd_importd_t) match systemd_importd_t"
