#!/bin/bash
# plants one fault at a time in a copy of the image's files and runs modules-check.py (static part only, --root)
W=/tmp/rev478-work; S=$W/o; V=7.3.6-ogc4.1.fc45.x86_64; C=/tmp/rev478/image/build/modules-check.py
t(){ rm -rf $W/f; mkdir -p $W/f/usr/lib/modules/$V; cp -a $S/etc $W/f/; cp -a $S/usr/lib/modprobe.d $S/usr/lib/modules-load.d $W/f/usr/lib/; cp $S/usr/lib/modules/$V/modules.{dep,alias,softdep,builtin,weakdep} $W/f/usr/lib/modules/$V/; ( cd $W/f; eval "$2" ); r=$(python3 -I $C --root $W/f 2>&1); echo "[$1] rc=$? $(echo "$r" | sed -n 2,3p | cut -c1-230)"; }
t none true
t "no tls file" 'rm usr/lib/modprobe.d/tgos-closed-tls.conf'
t "bonding line missing" 'sed -i /bonding/d usr/lib/modprobe.d/tgos-closed-tls.conf'
t "empty file in etc hides it" 'touch etc/modprobe.d/tgos-closed-tls.conf'
t "install line for a plain alias loads tls" 'echo "install wireguard /sbin/modprobe --ignore-install wireguard && /sbin/modprobe tls" > etc/modprobe.d/x.conf'
t "softdep in modprobe.d" 'echo "softdep wireguard pre: tls" > etc/modprobe.d/x.conf'
t "alias in modprobe.d to a module that needs tls" 'echo "alias net-pf-21 mlx5_core" > etc/modprobe.d/x.conf'
t "alias in modules.alias to mlx5_core" "echo 'alias rtnl-link-foo mlx5_core' >> usr/lib/modules/$V/modules.alias"
t "modules-load names bonding" 'echo bonding > etc/modules-load.d/x.conf'
t "modules-load names an alias" 'echo rtnl-link-bond > etc/modules-load.d/x.conf'
t "modules-load mlx5_core" 'echo mlx5-core > usr/lib/modules-load.d/x.conf'
t "builtin tls" "echo kernel/net/tls/tls.ko >> usr/lib/modules/$V/modules.builtin"
t "module gone" "sed -i /kafs/d usr/lib/modules/$V/modules.dep"
t "blacklist with trailing text" 'printf "blacklist bonding x\nblacklist tls\n" > usr/lib/modprobe.d/tgos-closed-tls.conf'
t "conf not named .conf" 'mv usr/lib/modprobe.d/tgos-closed-tls.conf usr/lib/modprobe.d/tgos-closed-tls'
t "hidden .conf file" 'mv usr/lib/modprobe.d/tgos-closed-tls.conf usr/lib/modprobe.d/.tgos.conf'
t "uppercase/tab" 'printf "\tblacklist\tbonding\nblacklist tls" > usr/lib/modprobe.d/tgos-closed-tls.conf'
