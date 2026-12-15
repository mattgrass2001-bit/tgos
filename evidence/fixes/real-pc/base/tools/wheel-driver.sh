#!/usr/bin/bash
# In a container of an image: the settings of the wheel's driver, which the package's rule opens to everybody with chmod. (podman run --rm -i --network=none IMAGE bash -s <wheel-driver.sh)
# The driver's source has one more file beside them, wheel_hidpp_debug, for raw commands to the wheel. It exists only if the driver was built for that.
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: a container of $(sed -n 's/^OSTREE_VERSION=//p; s/^IMAGE_VERSION=//p' /etc/os-release | head -1), kernel modules $(ls /usr/lib/modules)"
m=$(find /usr/lib/modules -name 'hid-logitech-dd.ko*' | head -1); [[ -n $m ]] || { echo "no module hid-logitech-dd"; exit; }
n=$(case $m in *.xz) xz -dc "$m" ;; *) cat "$m" ;; esac | tr -c '[:alnum:]_' '\n' | grep -E '^wheel_[a-z0-9_]+$' | grep -vE '_(show|store|)$' | sort -u)
echo "$m, version $(modinfo -F version "$m"), $(wc -l <<<"$n") names:"; fmt -w 180 <<<"$n"
if grep -q '^wheel_hidpp' <<<"$n"; then echo "wheel_hidpp_debug IS in it"; else echo "wheel_hidpp_debug is not in it"; fi
