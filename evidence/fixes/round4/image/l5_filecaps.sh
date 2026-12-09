#!/usr/bin/bash
# L5: which program files in the TGOS images carry file capabilities, and does any carry cap_sys_rawio?
# Then the kernel rule itself: with CAP_SYS_RAWIO outside the bounding set, executing a file whose forced (effective)
# file capabilities include cap_sys_rawio fails with EPERM, even for root (security/commoncap.c
# bprm_caps_from_vfs_caps(): "if (caps->permitted.val & ~new->cap_permitted.val) ret = -EPERM; return *effective ?
# ret : 0"). Demonstrated in a throwaway container (podman drops CAP_SYS_RAWIO from the bounding set by default) on
# a COPY of /usr/bin/true given cap_sys_rawio=ep; the same copy with cap_sys_rawio=p (not effective) runs, and with
# --cap-add=SYS_RAWIO (in the bounding set) the =ep copy runs too. Read-only towards the images (--rm containers).
set -u
for img in localhost/tgos:dev2 localhost/tgos-nvidia:dev; do
  echo "### $img: getcap -r /usr /etc /opt (every file capability in the image)"
  podman run --rm --pull=never --network=none "$img" bash -c 'getcap -r /usr /etc /opt 2>/dev/null | sort; echo "--- files with cap_sys_rawio: $(getcap -r /usr /etc /opt 2>/dev/null | grep -c -i sys_rawio)"'
done
echo
echo "### kernel rule, container WITHOUT CAP_SYS_RAWIO in the bounding set (podman default), running as root"
podman run --rm --pull=never --network=none --user 0 localhost/tgos:dev2 bash -c '
  echo "CapBnd: $(awk "/^CapBnd/ {print \$2}" /proc/self/status) (bit 17 = CAP_SYS_RAWIO: $(( (16#$(awk "/^CapBnd/ {print \$2}" /proc/self/status) >> 17) & 1 )))"
  mkdir -p /var/tmp/l5 && cp /usr/bin/true /var/tmp/l5/true-ep && cp /usr/bin/true /var/tmp/l5/true-p
  setcap cap_sys_rawio=ep /var/tmp/l5/true-ep && setcap cap_sys_rawio=p /var/tmp/l5/true-p && getcap /var/tmp/l5/true-ep /var/tmp/l5/true-p
  /var/tmp/l5/true-ep; echo "exec true-ep (cap_sys_rawio=ep): rc=$?"
  /var/tmp/l5/true-p; echo "exec true-p  (cap_sys_rawio=p, not effective): rc=$?"
  python3 -I -c "import os; os.execv(\"/var/tmp/l5/true-ep\", [\"true-ep\"])" 2>&1 | tail -1'
echo
echo "### control: container WITH CAP_SYS_RAWIO in the bounding set (--cap-add=SYS_RAWIO)"
podman run --rm --pull=never --network=none --user 0 --cap-add=SYS_RAWIO localhost/tgos:dev2 bash -c '
  echo "CapBnd: $(awk "/^CapBnd/ {print \$2}" /proc/self/status) (bit 17 = CAP_SYS_RAWIO: $(( (16#$(awk "/^CapBnd/ {print \$2}" /proc/self/status) >> 17) & 1 )))"
  mkdir -p /var/tmp/l5 && cp /usr/bin/true /var/tmp/l5/true-ep && setcap cap_sys_rawio=ep /var/tmp/l5/true-ep
  /var/tmp/l5/true-ep; echo "exec true-ep (cap_sys_rawio=ep): rc=$?"'
