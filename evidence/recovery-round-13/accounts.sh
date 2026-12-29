#!/bin/bash
# Accounts that come along to the version before (KI-601, E-990): take_along of tgos-failed-updates with the base's own useradd, usermod, chpasswd, chage and groupadd. As root, in the
# repository: accounts.sh BASE, the base's files unpacked (tools/unpack-base.py). One folder stands for the PC; each version has its own /etc, and both share /var. rename-stops.so ends a
# program right before it writes /etc/shadow, as a power cut can. The last part has the base's own ostree load three builds of one version onto a small disk.
set -eu
at=$(mktemp -d); mkdir "$at"/{layer,pc}
mount -t tmpfs none "$at/layer"; mkdir "$at"/layer/{up,work}
mount -t overlay none -o "lowerdir=$1,upperdir=$at/layer/up,workdir=$at/layer/work" "$at/pc"; mount -t proc none "$at/pc/proc"; mount --bind /dev "$at/pc/dev"
trap 'if mountpoint -q "$at/pc/disk"; then umount "$at/pc/disk"; fi; umount "$at/pc/proc" "$at/pc/dev" "$at/pc" "$at/layer" && rm -r "${at:?}"' EXIT
pc=$at/pc deploy=$at/pc/sysroot/ostree/deploy/default/deploy     # /ostree leads there
rm -rf "${pc:?}/etc/authselect" "${pc:?}/etc/pam.d"; mkdir -p "$deploy" "$pc"/{var/home,var/lib/tgos,var/spool/mail,etc/pam.d,disk}; echo 'password sufficient pam_unix.so yescrypt' >"$pc/etc/pam.d/chpasswd"
rm -f "${pc:?}/etc/nsswitch.conf"; printf 'passwd: files altfiles\ngroup: files altfiles\nshadow: files\n' >"$pc/etc/nsswitch.conf"
printf '#include <signal.h>\n#include <string.h>\n#include <sys/syscall.h>\n#include <unistd.h>\nint rename(const char *a, const char *b) { if (!strcmp(b, "/etc/shadow")) raise(SIGKILL); return syscall(SYS_rename, a, b); }\n' >"$at/stops.c"
gcc -shared -fPIC -o "$pc/usr/lib64/rename-stops.so" "$at/stops.c"
cp image/files/usr/libexec/tgos/tgos-failed-updates "$pc/program"
as() { echo "\$ $1"; chroot "$pc" bash -c "$1" 2>&1 | grep -v "Creating mailbox file" | sed 's/^/  /' || true; }
quiet() { chroot "$pc" bash -c "$1" >/dev/null 2>&1; }
version() { echo; echo "== $1 =="; }

version "0.9.0: one account"
as "useradd -m -u 1000 -G wheel owner; id owner"
new=$deploy/$(printf 'b%.0s' {1..64}).0; mkdir -p "$deploy/$(printf 'a%.0s' {1..64}).0/usr"; sleep 0.1; mkdir -p "$new/usr"; new=$new/etc
cp -a "$pc/etc" "$at/layer/old"

version "0.9.1: seven more. The one that was first, try, is deleted again, so the numbers for containers have a gap. This version has zsh, a package that was added"
quiet "cp /usr/bin/bash /usr/bin/zsh; echo /usr/bin/zsh >>/etc/shells"
as "useradd -m try; useradd -m -c 'The Kid, 2nd' -G wheel kid; userdel -r try; useradd -m anna; useradd -m -N -g 100 locked; useradd -m -e 2020-01-01 guest; useradd -m must; useradd -m pad; useradd -m -s /usr/bin/zsh mum"
quiet "grep -E '^(input|users):' /usr/lib/group >>/etc/group; usermod -aG input,users pad; for u in kid anna guest must pad mum; do echo \$u:secret-of-\$u; done | chpasswd; chage -d 0 must; echo 'dear diary' >/var/home/kid/diary; chown kid: /var/home/kid/diary; chmod 600 /var/home/kid/diary"
show="for u in kid anna locked guest must pad mum; do id \$u; done; grep -vE '^(owner|root)' /etc/subuid; grep -E '^(kid|anna|locked|guest|must|pad|mum):' /etc/shadow | sed -E 's/:(\\\$[^:]{8})[^:]*/:\1.../'"
as "$show"
cp -a "$pc/etc" "$new"; rm "${pc:?}/usr/bin/zsh"

old() { rm -rf "${pc:?}/etc"; cp -a "$at/layer/old" "$pc/etc"; rm -f "${pc:?}/var/lib/tgos/"*; }
cat >"$pc/read" <<'END'
#!/bin/bash
echo "as $1: $(setpriv --reuid="$1" --regid="$1" --clear-groups cat /var/home/kid/diary 2>&1)"
END
cat >"$pc/same.py" <<'END'
import glob
here, there = ({line.split(":")[0]: line for line in open(p).read().splitlines()} for p in ("/etc/shadow", glob.glob("/ostree/deploy/default/deploy/b*/etc/shadow")[0]))
print("the lines in /etc/shadow are the same as there:", all(here.get(who) == there[who] for who in "kid anna locked guest must pad mum".split()))
END
chmod 755 "$pc/read"; read=/read
version "back in 0.9.0 as up to now: one of the next new accounts gets kid's number, and kid's private files"
old; as "id kid; useradd -M first; useradd -M somebody; id somebody; $read somebody"

cat >"$pc/run.py" <<'END'
"""run.py [WORD [NAME]]: a start of 0.9.0, which starts by itself now. picked: it was picked in the boot menu. newer: a start of 0.9.1. one-number: both are builds of 0.9.0. cut: the power goes after the
first useradd. inside: it goes in the middle of NAME's. watch: what /etc/shadow says of NAME after each program."""
import importlib.machinery, importlib.util, os, subprocess, sys
from pathlib import Path
l = importlib.machinery.SourceFileLoader("fu", "/program"); s = importlib.util.spec_from_loader("fu", l); fu = importlib.util.module_from_spec(s); l.exec_module(fu)
word, who = [*sys.argv[1:], "", ""][:2]
def d(version, letter): return {"version": f"45.20261221-tgos.{version}", "checksum": letter * 64, "serial": 0, "osname": "default", "container-image-reference-digest": "sha256:" + letter * 64}
new, old = d("0.9.0" if word == "one-number" else "0.9.1", "b"), d("0.9.0", "a")
real = subprocess.run
def run(cmd, **kw):
    if cmd[0] == "useradd" and word == "inside" and cmd[-1] == who:
        real(cmd, env=os.environ | {"LD_PRELOAD": "/usr/lib64/rename-stops.so"}, capture_output=True)
        sys.exit("(the power goes)")
    done = real(cmd, **kw)
    if word == "watch":
        line = next((x.split(":") for x in Path("/etc/shadow").read_text().splitlines() if x.startswith(who + ":")), None)
        if line and who in (cmd[-1], kw.get("input", "").split(":")[0]):
            print(f"after {cmd[0]}: {'locked' if line[1].startswith('!') else 'a password'}, end date {line[7] or 'none'}")
    return done
subprocess.run = run
if word == "cut":
    fu.ranges = lambda *a: sys.exit("(the power goes)")
if not fu.last_file().exists():
    fu.write_json(fu.last_file(), {"format": fu.LAST_FORMAT, "digest": fu.digest(new), "version": new["version"]})
runs = new if word == "newer" else old
runs["booted"] = True
if word == "newer":
    fu.ETC = fu.etc_of(new)
lost = fu.take_along([new, old] if word in ("newer", "picked") else [old, new], runs)
if word not in ("newer", "picked"):
    print("not here:", lost)
END
version "back in 0.9.0 with take_along"
old; as "python3 -I /run.py"
as "$show"
as "python3 -I /same.py; ls -l /etc/passwd /etc/shadow /etc/group /etc/gshadow | cut -d' ' -f1,3,4,9-; useradd -M somebody; id somebody; $read somebody"
as "getent passwd mum | cut -d: -f7; setpriv --reuid=mum --regid=mum --clear-groups \$(getent passwd mum | cut -d: -f7) -c 'echo the shell starts'"

version "the power goes right behind the first useradd; the next start goes on"
old; as "python3 -I /run.py cut; grep ^kid: /etc/shadow; id kid"
as "python3 -I /run.py; python3 -I /same.py; id kid; ls /var/lib/tgos"

for who in kid guest; do
  version "the power goes in the middle of $who's useradd; the next start goes on$([[ $who != guest ]] || echo ". guest ran out in 2020, on day 18262")"
  old; as "python3 -I /run.py inside $who | grep -v ' was made in version'; grep ^$who: /etc/passwd; grep -c ^$who: /etc/shadow"
  as "python3 -I /run.py watch $who | grep -v ' was made in version'; python3 -I /same.py; id $who; ls /var/lib/tgos"
done

version "0.9.0 was picked in the boot menu. It had the account kid too, and kid is deleted there. Then 0.9.0 is kept: kid stays deleted"
old; quiet "useradd -M -u 1002 -d /var/home/kid kid"
as "python3 -I /run.py picked; userdel kid; python3 -I /run.py picked; python3 -I /run.py | grep -v ' was made in version'; id kid; id anna"

version "the same, but 0.9.1 ran once more before 0.9.0 was picked again and kept: kid is still in use there, and comes along"
old; quiet "useradd -M -u 1002 -d /var/home/kid kid"
as "python3 -I /run.py picked; userdel kid; python3 -I /run.py newer; ls /var/lib/tgos; python3 -I /run.py picked; python3 -I /run.py | grep -v ' was made in version'; python3 -I /same.py; id kid"

version "two builds of one version: the one that came onto this PC later is the newer one"
old; as "python3 -I /run.py one-number | grep -v ' was made in version'; python3 -I /same.py"

version "somebody was renamed in 0.9.1"
old; sed -i 's/^owner:/player:/' "$new"/{passwd,shadow}
as "python3 -I /run.py | grep -v ' was made in version'; id owner; id player"; sed -i 's/^player:/owner:/' "$new"/{passwd,shadow}

version "the only account was renamed in 0.9.1 together with its folder (usermod -l player -d /var/home/player -m owner)"
old; sed -i 's|^owner:\(.*\)/var/home/owner|player:\1/var/home/player|' "$new/passwd"; sed -i 's/^owner:/player:/' "$new/shadow"; quiet "mv /var/home/owner /var/home/player"
as "python3 -I /run.py | grep -v ' was made in version'; getent passwd owner; ls -ld \$(getent passwd owner | cut -d: -f6) | cut -d' ' -f1,3,4,9-"
quiet "mv /var/home/player /var/home/owner"; sed -i 's|^player:\(.*\)/var/home/player|owner:\1/var/home/owner|' "$new/passwd"; sed -i 's/^player:/owner:/' "$new/shadow"

version "the power goes in the middle of kid's useradd, 0.9.1 starts once and takes the note away, and then 0.9.0 is kept"
old; as "python3 -I /run.py inside kid | grep -v ' was made in version'; python3 -I /run.py newer; ls /var/lib/tgos; python3 -I /run.py | grep -v ' was made in version'; python3 -I /same.py; id kid"

version "another account has the number here, and one of the groups"
old; quiet "groupadd -g 1003 media; useradd -u 1002 -M somebody"
as "python3 -I /run.py; id somebody; id anna"

version "kid was deleted in 0.9.1 and made again, with another number: the older account of that name can't open the folder, and that is told. Then the help page's second step"
old; quiet "useradd -M -u 1040 -d /var/home/kid kid"
as "python3 -I /run.py | grep -v ' was made in version'; id kid; $read kid; chown -R kid: /var/home/kid; $read kid; chown -R 1002:1002 /var/home/kid"

version "by hand, as the help page says, for a version that does not take accounts along: also when somebody else has the number by now"
old; quiet "useradd -M somebody"
as "useradd -M -d /var/home/kid kid && chown -R kid: /var/home/kid; echo kid:new | chpasswd; id kid; $read kid; $read somebody"

version "ostree loads three builds of one date, the menu is turned around, and one is pinned: the order in which they came"
truncate -s 300M "$at/layer/disk"; mkfs.ext4 -qF "$at/layer/disk"; mount -o loop "$at/layer/disk" "$pc/disk"
tree=$pc/tmp/tree; mkdir -p "$tree"/{usr/{bin,etc,lib/modules/6.0.0},sysroot,var,boot,proc,dev,sys,run,tmp}; echo kernel >"$tree/usr/lib/modules/6.0.0/vmlinuz"; echo initrd >"$tree/usr/lib/modules/6.0.0/initramfs.img"
ln -s sysroot/ostree "$tree/ostree"; printf 'NAME=TGOS\nID=fedora\nVERSION_ID=45\n' >"$tree/usr/lib/os-release"; echo 'root:x:0:0::/root:/bin/bash' >"$tree/usr/etc/passwd"
quiet "ostree admin init-fs --epoch=1 /disk; ostree admin --sysroot=/disk os-init default; ostree config --repo=/disk/ostree/repo set sysroot.bootloader none
  for n in 1 2 3; do echo \$n >/tmp/tree/usr/bin/build; ostree commit --repo=/disk/ostree/repo -b tgos --owner-uid=0 --owner-gid=0 --bootable --timestamp='2026-12-21 00:00:00 +0000' /tmp/tree
    ostree admin --sysroot=/disk deploy --os=default --retain tgos; done; ostree admin --sysroot=/disk set-default 2; ostree admin --sysroot=/disk pin 1; ostree admin --sysroot=/disk cleanup"
cat >"$pc/order.py" <<'END'
import importlib.machinery, importlib.util
from functools import cmp_to_key
from pathlib import Path
l = importlib.machinery.SourceFileLoader("fu", "/program"); s = importlib.util.spec_from_loader("fu", l); fu = importlib.util.module_from_spec(s); l.exec_module(fu)
fu.DEPLOY = Path("/disk/ostree/deploy")
builds = [{"version": "45.20261221-tgos.0.9.0", "checksum": p.name[:64], "serial": int(p.name[65:]), "osname": "default"} for p in fu.DEPLOY.glob("default/deploy/*.[0-9]")]
name = lambda x: (fu.etc_of(x).parent / "usr/bin/build").read_text().strip()
print("from the oldest to the newest:", *map(name, sorted(sorted(builds, key=name, reverse=True), key=cmp_to_key(lambda a, b: fu.newer(a, b) - fu.newer(b, a)))))
END
as "ostree --repo=/disk/ostree/repo log tgos | grep ^Date | sort | uniq -c; python3 -I /order.py"
