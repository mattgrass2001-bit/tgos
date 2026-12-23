#!/bin/bash
# What this PC's own settings are: /etc against the version's /usr/etc, and the other places that systemd reads and that outlive a restart. LAB ONLY.
export LC_ALL=C
say() { echo; echo "--- $*"; }
say "layout"; findmnt -l -o TARGET,SOURCE,FSTYPE,OPTIONS -t btrfs,ext4,xfs,vfat,overlay | cut -c1-260; cat /etc/fstab; cat /proc/cmdline; uptime -s
say "config-diff"; ostree admin config-diff 2>&1 | sort | head -400
say "each changed or added file: when, mode, owner, size, link"
{ ostree admin config-diff 2>/dev/null | awk '{print $2}'; } | while read -r p; do stat -c '%.19z %A %U:%G %s %N' "/etc/$p" 2>/dev/null; done | sort | head -400
say "what differs in the small ones"
ostree admin config-diff 2>/dev/null | awk '$1 == "M" {print $2}' | while read -r p; do
  case $p in *shadow*|*passwd*|*group*|*key*|*subuid*|*subgid*|ld.so.cache|*.bin|*.db) continue ;; esac
  [ -f "/etc/$p" ] && [ "$(stat -c %s "/etc/$p")" -lt 20000 ] && { echo "== $p"; diff "/usr/etc/$p" "/etc/$p" | head -25; }
done
ostree admin config-diff 2>/dev/null | awk '$1 == "A" {print $2}' | while read -r p; do
  case $p in *key*|*shadow*|*passwd*|*group*|*subuid*|*subgid*) continue ;; esac
  find "/etc/$p" -type f -size -3 2>/dev/null | head -20 | while read -r f; do echo "== added $f"; head -c 600 "$f" | cat -v; echo; done
done
say "the policy and the crypto policy"
for f in crypto-policies/config selinux/targeted/active/commit_num selinux/targeted/active/policy.kern selinux/targeted/active/policy.linked selinux/targeted/policy/policy.* selinux/targeted/active/booleans.local; do
  for d in /usr/etc /etc /sysroot/ostree/deploy/*/deploy/*/etc /sysroot/ostree/deploy/*/deploy/*/usr/etc; do [ -e $d/$f ] && echo "$(stat -c '%.19y %.19z %A %u:%g %s %h' $d/$f) $(sha256sum < $d/$f | cut -c1-16) $d/$f"; done
done 2>/dev/null
for d in /usr/etc /etc; do echo "$d"; tail -n 3 $d/crypto-policies/config; cat $d/selinux/targeted/active/commit_num; echo; done
say "outside /etc"
for d in /usr/local /var/usrlocal /var/lib/extensions /var/lib/extensions.mutable /var/lib/confexts /var/lib/portables /var/lib/machines /var/lib/credstore /var/lib/credstore.encrypted /var/spool /var/roothome /var/opt /etc/credstore /etc/credstore.encrypted; do
  echo "$d: $(ls -ld "$d" 2>&1)"; find "$d/" -xdev \( -type f -o -type l \) 2>/dev/null | head -30
done
systemctl is-enabled systemd-sysext.service systemd-confext.service systemd-portabled.service 2>&1 | xargs
systemd-analyze unit-paths; systemd-analyze unit-paths --user | head -30
say "sysroot"; ls -la /sysroot/ostree/deploy/*/ /sysroot/ostree/deploy/*/var 2>&1 | head -60; ls /run/systemd/generator /run/systemd/generator.early /run/systemd/generator.late /run/systemd/system /run/systemd/transient 2>&1 | head -80
say "times"
cd /; time (find etc -printf '%y %m %U %G %l %p\n' | wc -l); time (find usr/etc -printf '%y %m %U %G %l %p\n' | wc -l); time (find etc -type f -print0 | xargs -0 sha256sum | wc -l); du -s etc usr/etc; find etc -type f -size +1000 -printf '%s %p\n'
