#!/bin/bash
# Accounts that come along to the version before (KI-601, E-990): take_along of tgos-failed-updates with the base's own useradd, usermod, chpasswd, chage and groupadd. As root, in the
# repository: accounts.sh BASE, the base's files unpacked (tools/unpack-base.py). One folder stands for the PC; each version has its own /etc, and both share /var.
set -e
at=$(mktemp -d); mkdir "$at"/{layer,pc}
mount -t tmpfs none "$at/layer"; mkdir "$at"/layer/{up,work}
mount -t overlay none -o "lowerdir=$1,upperdir=$at/layer/up,workdir=$at/layer/work" "$at/pc"; mount -t proc none "$at/pc/proc"; mount --bind /dev "$at/pc/dev"
trap 'umount "$at/pc/proc" "$at/pc/dev" "$at/pc" "$at/layer"; rm -r "$at"' EXIT
pc=$at/pc deploy=$at/pc/sysroot/ostree/deploy/default/deploy     # /ostree leads there
rm -rf "$pc"/{etc/authselect,etc/pam.d}; mkdir -p "$deploy" "$pc"/{var/home,var/lib/tgos,var/spool/mail,etc/pam.d}; echo 'password sufficient pam_unix.so yescrypt' >"$pc/etc/pam.d/chpasswd"
rm -f "$pc/etc/nsswitch.conf"; printf 'passwd: files altfiles\ngroup: files altfiles\nshadow: files\n' >"$pc/etc/nsswitch.conf"
cp image/files/usr/libexec/tgos/tgos-failed-updates "$pc/program"
as() { echo "\$ $1"; chroot "$pc" bash -c "$1" 2>&1 | grep -v "Creating mailbox file" | sed 's/^/  /' || true; }
quiet() { chroot "$pc" bash -c "$1" >/dev/null 2>&1; }
version() { echo; echo "== $1 =="; }

version "0.9.0: one account"
as "useradd -m -u 1000 -G wheel owner; id owner"
mkdir -p "$deploy/$(printf 'a%.0s' {1..64}).0" "$deploy/$(printf 'b%.0s' {1..64}).0"; new=$deploy/$(printf 'b%.0s' {1..64}).0/etc
cp -a "$pc/etc" "$at/layer/old"

version "0.9.1: six more. The one that was first, try, is deleted again, so the numbers for containers have a gap"
as "useradd -m try; useradd -m -c 'The Kid, 2nd' -G wheel kid; userdel -r try; useradd -m anna; useradd -m -N -g 100 locked; useradd -m -e 2020-01-01 guest; useradd -m must; useradd -m pad"
quiet "grep '^input:' /usr/lib/group >>/etc/group; usermod -aG input pad; for u in kid anna guest must pad; do echo \$u:secret-of-\$u; done | chpasswd; chage -d 0 must; echo 'dear diary' >/var/home/kid/diary; chown kid: /var/home/kid/diary; chmod 600 /var/home/kid/diary"
show="for u in kid anna locked guest must pad; do id \$u; done; grep -vE '^(owner|root)' /etc/subuid; grep -E '^(kid|anna|locked|guest|must|pad):' /etc/shadow | sed -E 's/:(\\\$[^:]{8})[^:]*/:\1.../'"
as "$show"
cp -a "$pc/etc" "$new"

old() { rm -rf "$pc/etc"; cp -a "$at/layer/old" "$pc/etc"; rm -f "$pc/var/lib/tgos/"*; }
cat >"$pc/read" <<'END'
#!/bin/bash
echo "as $1: $(setpriv --reuid="$1" --regid="$1" --clear-groups cat /var/home/kid/diary 2>&1)"
END
cat >"$pc/same.py" <<'END'
import glob
here, there = ({line.split(":")[0]: line for line in open(p).read().splitlines()} for p in ("/etc/shadow", glob.glob("/ostree/deploy/default/deploy/b*/etc/shadow")[0]))
print("the lines in /etc/shadow are the same as there:", all(here[who] == there[who] for who in "kid anna locked guest must pad".split()))
END
chmod 755 "$pc/read"; read=/read
version "back in 0.9.0 as up to now: one of the next new accounts gets kid's number, and kid's private files"
old; as "id kid; useradd -M first; useradd -M somebody; id somebody; $read somebody"

cat >"$pc/run.py" <<'END'
import importlib.machinery, importlib.util, json, sys
l = importlib.machinery.SourceFileLoader("fu", "/program"); s = importlib.util.spec_from_loader("fu", l); fu = importlib.util.module_from_spec(s); l.exec_module(fu)
def d(version, letter): return {"version": f"45.20261221-tgos.{version}", "checksum": letter * 64, "serial": 0, "osname": "default", "container-image-reference-digest": "sha256:" + letter * 64}
new, old = d("0.9.1", "b"), d("0.9.0", "a") | {"booted": True}
if sys.argv[1:] == ["cut"]:
    fu.ranges = lambda *a: sys.exit("(the power goes)")
if not fu.last_file().exists():
    fu.write_json(fu.last_file(), {"format": fu.LAST_FORMAT, "digest": fu.digest(new), "version": new["version"]})
print("not here:", fu.take_along([old, new], old))
END
version "back in 0.9.0 with take_along"
old; as "python3 -I /run.py"
as "$show"
as "python3 -I /same.py; ls -l /etc/passwd /etc/shadow /etc/group /etc/gshadow | cut -d' ' -f1,3,4,9-; useradd -M somebody; id somebody; $read somebody"

version "the power goes right behind the first useradd; the next start goes on"
old; as "python3 -I /run.py cut; grep ^kid: /etc/shadow; id kid"
as "python3 -I /run.py; python3 -I /same.py; id kid; ls /var/lib/tgos"

version "another account has the number here, and one of the groups"
old; quiet "groupadd -g 1003 media; useradd -u 1002 -M somebody"
as "python3 -I /run.py; id somebody; id anna"

version "by hand, as the help page says, for a version that does not take accounts along: also when somebody else has the number by now"
old; quiet "useradd -M somebody"
as "useradd -M -d /var/home/kid kid && chown -R kid: /var/home/kid; echo kid:new | chpasswd; id kid; $read kid; $read somebody"
