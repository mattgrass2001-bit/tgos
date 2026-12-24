# a cgroup of its own, then every namespace of its own
C=/sys/fs/cgroup/unified/rep-lab; mkdir -p $C
echo $$ > $C/cgroup.procs
exec timeout -k 5 ${LIMIT:-60} unshare -m -p -f -C -u -i -n --kill-child bash $LAB/b/boot.sh
