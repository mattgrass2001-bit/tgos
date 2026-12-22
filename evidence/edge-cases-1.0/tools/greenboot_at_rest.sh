#!/usr/bin/bash
# What the base's own greenboot does with a failing check at each value of boot_counter, and so also at -2, with which TGOS comes to rest (KI-227, D-176).
#
#   sudo greenboot_at_rest.sh BASE_ROOT        (the unpacked base: tools/unpack-base.py)
#
# The real program and the base's grub2-editenv run in a mount namespace of their own, with a small ext4 file system as /boot. `systemctl`, `bootc`
# and `rpm-ostree` are stand-ins that write down how they were called: nothing restarts. Ubuntu's kernel, no TGOS system: UNIT.
set -euo pipefail
export LC_ALL=C
root=$(realpath "$1")
work=$(mktemp -d /tmp/greenboot-at-rest-XXXXXX)
mkdir "$work"/{upper,work,merged,bin}
truncate -s 32M "$work/boot.img"
mkfs.ext4 -q "$work/boot.img"
for p in systemctl bootc rpm-ostree reboot; do
    printf '#!/usr/bin/bash\necho "%s $*" >> /run/calls\nexit 1\n' "$p" > "$work/bin/$p"
done
chmod 0755 "$work"/bin/*
cat > "$work/inside" <<'IN'
#!/usr/bin/bash
export PATH=/run/bin:/usr/bin RUST_LOG=info
mkdir -p /boot/grub2 /etc/greenboot/check/required.d
echo "$(/usr/libexec/greenboot/greenboot --version)"
check() {                                                   # RESULT OF THE CHECK, boot_counter
    printf '#!/usr/bin/bash\nexit %s\n' "$1" > /etc/greenboot/check/required.d/99-ours.sh
    chmod 0755 /etc/greenboot/check/required.d/99-ours.sh
    rm -f /run/calls /boot/grub2/grubenv
    grub2-editenv /boot/grub2/grubenv create
    [[ $2 == none ]] || grub2-editenv /boot/grub2/grubenv set boot_success=0 "boot_counter=$2"
    local said after
    said=$(/usr/libexec/greenboot/greenboot health-check 2>&1 | grep -oE 'First health check failure.*|Boot counter .*|greenboot health-check passed.*' | head -n 1)
    after=$(grub2-editenv /boot/grub2/grubenv list | tr '\n' ' ')
    echo "a check that $( (($1)) && echo fails || echo passes), boot_counter $2 -> ${after:-nothing }| $(grep -q reboot /run/calls 2>/dev/null && echo restarts || echo 'no restart') | $said"
}
for counter in none 3 1 0 -1 -2 -3 -400; do check 1 "$counter"; done
for counter in none 3 -2 -400; do check 0 "$counter"; done
IN
unshare -m bash -euc '
    mount -t overlay overlay -o "lowerdir=$1,upperdir=$2/upper,workdir=$2/work" "$2/merged"
    m=$2/merged
    mount -t proc proc "$m/proc"; mount --rbind /dev "$m/dev"; mount -t tmpfs tmpfs "$m/run"; mkdir -p "$m/boot"
    mount -o loop "$2/boot.img" "$m/boot"
    cp -r "$2/bin" "$m/run/bin"; cp "$2/inside" "$m/run/inside"
    chroot "$m" /usr/bin/bash /run/inside' sh "$root" "$work"
echo "(left in $work)"
