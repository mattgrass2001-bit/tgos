#!/usr/bin/bash
# In a container of an image: what the package logitech-trueforce brings, who uses /dev/uhid, and what opens /dev/uinput. (podman run --rm -i --network=none IMAGE bash -s <wheel-package.sh)
run() { echo; echo "\$ $*"; "$@" 2>&1 | cut -c1-260; }
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: a container of $(sed -n 's/^OSTREE_VERSION=//p; s/^IMAGE_VERSION=//p' /etc/os-release | head -1), kernel modules $(ls /usr/lib/modules)"
if rpm -q logitech-trueforce >/dev/null 2>&1; then
  run rpm -q --qf '%{NAME}-%{VERSION}-%{RELEASE}  %{LICENSE}\n%{URL}\n%{SUMMARY}\n' logitech-trueforce
  run rpm -ql logitech-trueforce
  for f in $(rpm -ql logitech-trueforce | grep '\.rules$'); do echo; echo "--- $f"; cat "$f"; done
  for f in $(rpm -ql logitech-trueforce | grep -E '/usr/(lib)?exec/|/usr/bin/|/usr/lib/udev/[^/]*$'); do [[ -f $f ]] && { echo; echo "--- $f: $(head -c 64 "$f" | head -1 | tr -d '\0' | cut -c1-40)"; }; done
else echo "no package logitech-trueforce"; fi
echo; echo "## the program that the rule for /dev/uhid is meant for"; command -v logi-ffb || echo "logi-ffb is not in this image"
echo; echo "## programs and libraries in the image that contain the text /dev/uhid"
grep -rlsa --binary-files=text -- '/dev/uhid' /usr/bin /usr/sbin /usr/libexec /usr/lib/systemd /usr/lib/bluetooth /usr/lib64 /usr/lib/udev 2>/dev/null | sort | while read -r f; do echo "$f  ($(rpm -qf "$f" 2>/dev/null))"; done
echo; echo "## what loads the module uhid"; grep -rs uhid /usr/lib/modules-load.d /etc/modules-load.d || echo "nothing in modules-load.d"
grep -s '^uhid' /usr/lib/modules/*/modules.devname
echo; echo "## udev rules that name uhid or uinput"; grep -rnsE 'uhid|"uinput"' /usr/lib/udev/rules.d /etc/udev/rules.d | grep -v ':[0-9]*:#' | cut -c1-240
