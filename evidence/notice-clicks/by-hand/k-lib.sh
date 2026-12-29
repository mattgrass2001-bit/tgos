. /run/kit/r-lib.sh
plug() { python3 -W ignore /run/kit/usbnote.py & sleep ${GAP:-1.2}; pkill -USR1 -f udisks.py; }
pull() { pkill -USR2 -f udisks.py; }
told() { python3 /run/kit/reader.py | grep "^notification" | cut -d'|' -f2-4 | paste -sd'~' | sed "s/^/   on the screen: /"; }
all() { windows | cut -d'|' -f1,2,3,4,5 | grep plasmashell | sed 's/^/   shell: /'; }
mounts() { tail -n +${1:-1} /run/out/udisks.log | grep -a "Mount\|mounted\|in$\|out$" | sed 's/^/   udisks: /'; }
mkdir -p ~/HOLIDAY
