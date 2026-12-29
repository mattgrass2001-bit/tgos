. /run/kit/k-lib.sh
(cd /tmp && dolphin --new-window ~ >/dev/null 2>&1 &) ; sleep 3; python3 /run/kit/w.py "Over:1000:700" >/dev/null 2>&1 & sleep 1.5; front framecase Over; state "Files is open behind another window"
plug; sleep 2; press 5; state "after the press"; picture /run/out/k3
